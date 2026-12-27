"""Shared trial limits, JSONL transport, and tool-use evidence."""
import json
import os
import queue
import re
import shlex
import signal
import subprocess
import threading
import time
from pathlib import Path


def empty():
    return dict(wall_seconds=0, turns=0, provider_turns=0, tool_calls=0, input_tokens=0, output_tokens=0,
                cached_tokens=0, cache_write_tokens=0, cost_usd=None, skill_advertised=False,
                skill_loaded_or_read=False, rails_called=False, final_text="", rate_limits=None)


def commands(script):
    """Separate shell commands, preserving quoted text (including Codex's bash -lc wrapper)."""
    lexer = shlex.shlex(script, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    words = []
    try:
        for token in lexer:
            if token == "\n" or re.fullmatch(r"[;&|()\n]+", token):
                if words:
                    yield words
                words = []
            else:
                words.append(token)
    except ValueError:
        return
    if words:
        yield words


def evidence(row, skill, name, args, rail=None):
    skills = set(skill) if isinstance(skill, (list, tuple, set)) else ({skill} if skill else set())

    def skill_path(word):
        return any(word.endswith("/skills/" + s + "/SKILL.md") for s in skills)

    if name == "Skill" and args.get("skill") in skills:
        row["skill_loaded_or_read"] = True
    if name == "Read" and skill_path(args.get("file_path", "")):
        row["skill_loaded_or_read"] = True
    if name != "Bash":
        return
    # Keep the original Stage 1 defaults for standalone parser users.
    names = {Path(rail).name} if rail else {"rails", "ffmpeg-skill"}
    for words in commands(args.get("command", "")):
        while words and (words[0] in ("env", "command", "exec", "time", "then", "else", "if", "elif", "do", "!") or re.match(r"^\w+=", words[0])):
            words.pop(0)
        if not words:
            continue
        exe = Path(words[0]).name
        if exe in ("bash", "sh", "zsh") and len(words) >= 3 and words[1] in ("-lc", "-c"):
            evidence(row, skill, "Bash", {"command": words[2]}, rail)
        if exe in names:
            row["rails_called"] = True
        if exe in ("python", "python3"):
            # Only the script operand counts, never a path in argv or -c code.
            for word in words[1:]:
                if word.startswith(("-c", "-m")):
                    break
                if not word.startswith("-"):
                    if Path(word).name in names:
                        row["rails_called"] = True
                    break
        if exe in ("cat", "head", "tail", "sed", "awk", "grep", "rg", "less", "more", "nl", "bat"):
            if any(skill_path(w) for w in words[1:]):
                row["skill_loaded_or_read"] = True
        elif exe in ("python", "python3") and skills:
            if any(("/skills/" + s + "/SKILL.md") in w for s in skills for w in words[1:]):
                row["skill_loaded_or_read"] = True


def kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    proc.wait()


def lines(proc):
    q = queue.Queue()

    def read():
        try:
            for line in proc.stdout:
                q.put(line)
        finally:
            q.put(None)

    threading.Thread(target=read, daemon=True).start()
    return q


def play(cmd, env, cfg, trial, parser):
    started = time.monotonic()
    deadline = started + cfg["timeout_seconds"]
    control = trial / "control"
    reason = None
    # A shell conditional mentioning an absent tool cannot be a rail invocation.
    rail = cfg.get("rails", {})
    parser.rail = rail.get("executable") or rail.get("bin_name")
    folder = "bin" if rail.get("kind") == "bin_copy" else "work"
    installed = bool(parser.rail and (trial / folder / parser.rail).is_file())
    with (control / "stream.jsonl").open("w") as out, (control / "stderr.txt").open("w") as err:
        proc = subprocess.Popen(cmd, cwd=trial / "work", env=env, stdin=subprocess.DEVNULL,
                                stderr=err, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                                errors="replace", start_new_session=True)
        try:
            q = lines(proc)
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise queue.Empty
                line = q.get(timeout=left)
                if line is None:
                    code = proc.wait(timeout=max(0, deadline - time.monotonic()))
                    if code or not parser.complete:
                        reason = parser.failure or f"incomplete session (exit {code})"
                    break
                out.write(line)
                out.flush()
                parser.feed(json.loads(line))
                if parser.failure:
                    reason = parser.failure
                    break
                if parser.row["tool_calls"] > cfg["max_tool_calls"]:
                    reason = "tool budget exceeded"
                    break
        except (queue.Empty, subprocess.TimeoutExpired):
            reason = "timeout"
        except (ValueError, KeyError, TypeError) as exc:
            reason = "invalid stream: " + str(exc)[:200]
        finally:
            kill_group(proc)
            proc.stdout.close()
    parser.row["rails_called"] &= installed
    return dict(parser.row, ended=reason or "done", wall_seconds=round(time.monotonic() - started, 3))
