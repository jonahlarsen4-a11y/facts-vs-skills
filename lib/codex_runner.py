"""Codex exec and read-only app-server probes using a private subscription login."""
import json
import queue
import subprocess
import time
from . import sandbox, session

MODEL = "gpt-6.3-astra"
OFF = """apps plugins hooks memories multi_agent shell_snapshot skill_mcp_dependency_install
omit_skill_descriptions unbounded_connection_retries""".split()


def flags(trial):
    # 0.177.1 rejects a relative "." here and runs its filesystem helper via this executable.
    fs = {":root": "none", ":tmpdir": "none", ":slash_tmp": "none", ":minimal": "read",
          str(trial / "work"): "write", str(trial / "work/.git"): "write",
          str(trial / "work/.origin.git"): "write",
          str(trial / "tmp"): "write", str(trial / "home"): "write",
          "/Library/Developer/CommandLineTools": "read", str(trial / "bin"): "read", sandbox.CODEX: "read"}
    files = ", ".join(f"{json.dumps(k)}={json.dumps(v)}" for k, v in fs.items())
    config = ['approval_policy="never"', "skills.bundled.enabled=false", 'model_reasoning_effort="high"',
              'web_search="disabled"', 'forced_login_method="chatgpt"', 'default_permissions="eval"',
              "permissions.eval.filesystem={" + files + "}", "permissions.eval.network.enabled=false"]
    return (["--strict-config"] + [x for feature in OFF for x in ("--disable", feature)]
            + [x for setting in config for x in ("-c", setting)])


def probe(trial, method, params):
    cmd = [sandbox.CODEX, "--no-daemon", "app-server", "--stdio", *flags(trial)]
    with (trial / "control/probe.stderr").open("a") as err:
        proc = subprocess.Popen(cmd, cwd=trial / "work", env=sandbox.codex_env(trial),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                                start_new_session=True, text=True)
        try:
            q = session.lines(proc)
            deadline = time.monotonic() + 25
            def request(i, name, args):
                req = dict(jsonrpc="2.0", method=name, params=args, id=i)
                print(json.dumps(req), file=proc.stdin, flush=True)
                while True:
                    line = q.get(timeout=max(0, deadline - time.monotonic()))
                    if line is None:
                        raise RuntimeError("Codex app-server closed during " + name)
                    answer = json.loads(line)
                    if answer.get("id") == i:
                        if "error" in answer:
                            raise RuntimeError(f"{name}: {answer['error']['message']}")
                        return answer["result"]
            request(1, "initialize", {"clientInfo": {"name": "fvs", "version": "1"}})
            print('{"jsonrpc":"2.0","method":"initialized"}', file=proc.stdin, flush=True)
            return request(2, method, params)
        except queue.Empty as exc:
            raise RuntimeError("Codex app-server timeout during " + method) from exc
        finally:
            session.kill_group(proc)
            proc.stdin.close()
            proc.stdout.close()


def read_codex_quota():
    with sandbox.workspace() as trial:
        result = probe(trial, "account/rateLimits/read", {})
    limits = result["rateLimits"]
    windows = [limits[k] for k in ("primary", "secondary") if limits[k] is not None]
    if any(not isinstance(w["usedPercent"], (int, float)) for w in windows):
        raise ValueError("Missing Codex utilization percentage")
    weekly = [w["usedPercent"] for w in windows if w["windowDurationMins"] == 10080]
    if len(weekly) != 1:
        raise ValueError("Expected one weekly Codex quota window")
    short = [w["usedPercent"] for w in windows if w["windowDurationMins"] < 10080]
    return dict(weekly=weekly[0], short=max(short, default=None),
                exhausted=bool(limits.get("rateLimitReachedType") or limits.get("spendControlReached")))


def inventory(trial):
    result = probe(trial, "skills/list", {"cwds": [str(trial / "work")], "forceReload": True})
    entry, = result["data"]
    if entry["errors"]:
        raise ValueError(f"Codex skill discovery errors: {entry['errors']}")
    return [s["name"] for s in entry["skills"] if s["enabled"]]


class Parser:
    rail = None

    def __init__(self, skill, names, limits):
        self.skill = skill
        self.complete, self.failure = False, None
        self.row = dict(session.empty(), advertised_skills=names, skill_advertised=bool(names),
                        model=MODEL, auth_mode="chatgpt", rate_limits=limits)
        self.seen = set()

    def feed(self, event):
        row = self.row
        if event["type"] in ("item.started", "item.completed"):
            item = event["item"]
            kind = item["type"]
            if kind == "agent_message":
                row["final_text"] = item["text"]
            if kind in ("command_execution", "file_change", "mcp_tool_call", "web_search",
                        "collab_tool_call", "dynamic_tool_call") and item["id"] not in self.seen:
                self.seen.add(item["id"])
                row["tool_calls"] += 1
                if kind == "command_execution":
                    session.evidence(row, self.skill, "Bash", {"command": item["command"]}, self.rail)
                elif kind not in ("file_change", "dynamic_tool_call"):
                    self.failure = "Unexpected Codex tool: " + kind
        elif event["type"] == "turn.completed":
            usage = event["usage"]
            row.update(input_tokens=usage["input_tokens"], cached_tokens=usage["cached_input_tokens"],
                       cache_write_tokens=usage["cache_write_input_tokens"], output_tokens=usage["output_tokens"],
                       turns=row["tool_calls"] + 1, provider_turns=1)
            self.complete = True
        elif event["type"] == "turn.failed":
            self.failure = "Codex failed: " + str(event["error"].get("message"))[:200]


def run(cfg, trial, arm, limits=None):
    names = inventory(trial)
    expected = sandbox.skill_names(cfg) if "skill" in arm else []
    if sorted(names) != expected:
        raise ValueError(f"Unexpected Codex skills: {names}")
    cmd = [sandbox.CODEX, "--no-daemon", "-a", "never", "exec", "--json", "--ephemeral",
           "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "-C", trial / "work",
           "-m", MODEL, *flags(trial), "--", cfg["prompt"]]
    return session.play(cmd, sandbox.codex_env(trial), cfg, trial, Parser(expected or None, names, limits))
