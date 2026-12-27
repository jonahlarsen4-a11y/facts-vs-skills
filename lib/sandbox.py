"""Build the public fixture and the runner's private control area separately."""
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path.home() / "Library/Caches/fvs-runs"
INSTRUCTION = "Complete the task in this directory and write the requested output file."
CLAUDE = Path(os.environ.get("CLAUDE_BIN") or shutil.which("claude") or "claude").resolve()
CODEX = str(Path(shutil.which("codex") or "codex").resolve())


def digest(path):
    if path.is_file():
        with path.open("rb") as f:
            h = hashlib.sha256()
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
            return h.hexdigest()
    if not path.is_dir():
        raise FileNotFoundError(path)
    h = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        if item.is_file():
            h.update(item.relative_to(path).as_posix().encode() + b"\0" + bytes.fromhex(digest(item)))
    return h.hexdigest()


def module(path):
    name = "_fvs_" + secrets.token_hex(8)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        del sys.modules[name]
    return mod


def workflow(name, root=ROOT):
    if not re.fullmatch(r"[\w-]+", name):
        raise ValueError("Invalid workflow name")
    folder = root / "workflows" / name
    cfg = json.loads((folder / "workflow.json").read_text())
    if cfg["id"] != name:
        raise ValueError(f"Workflow id does not match {folder}")
    return dict(cfg, root=root, folder=folder, prompt=(folder / "prompt.txt").read_bytes().decode())


@contextlib.contextmanager
def workspace(keep=False):
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    trial = CACHE / secrets.token_hex(6)
    trial.mkdir(mode=0o700)
    try:
        for part in ("work", "truth", "control", "home", "tmp", "bin"):
            (trial / part).mkdir()
        yield trial
    finally:
        # Home, private auth, CLI state and scratch data are never retained, even with --keep.
        for part in ("control", "home", "tmp"):
            if (trial / part).exists():
                shutil.rmtree(trial / part)
        if not keep:
            shutil.rmtree(trial)


def rails_source(cfg):
    rail = cfg["rails"]
    if rail["kind"] == "bin_copy":
        return cfg["root"] / "bin" / rail["bin_name"]
    if rail["kind"] == "local_dir":
        return cfg["root"] / rail["source_dir"]
    raise ValueError("Unknown rail kind")


def skill_names(cfg):
    skill = cfg["skill"]
    if "pack" in skill:
        return sorted(skill["pack"])
    return [skill["name"]]


def assemble(cfg, trial, agent, arm, seed):
    if arm not in cfg["arms"] or arm not in ("vanilla", "skill", "rails", "rails+skill"):
        raise ValueError(f"Unsupported arm {arm}")
    work = trial / "work"
    module(cfg["folder"] / "generate.py").generate(seed, work, trial / "truth")
    rail, skill = cfg["rails"], cfg["skill"]
    has_rail, has_skill = "rails" in arm, "skill" in arm
    lines = [INSTRUCTION] + ([rail["agents_line"]] if has_rail else [])
    (work / "AGENTS.md").write_text("\n".join(lines) + "\n")
    (work / "CLAUDE.md").write_text("See AGENTS.md.\n")
    for name in cfg["base_bins"]:
        shutil.copy2(cfg["root"] / "bin" / name, trial / "bin" / name)
    rail_hash = None
    if has_rail or (has_skill and rail.get("skill_includes_rail_bin", cfg.get("skill_includes_rail_bin"))):
        src = rails_source(cfg)
        if rail["kind"] == "bin_copy":
            dest = trial / "bin" / rail["bin_name"]
            shutil.copy2(src, dest)
            rail_hash = digest(dest)
        else:
            shutil.copytree(src, work, dirs_exist_ok=True)
            dest = work / rail["executable"]
            rail_hash = digest(src)
        dest.chmod(dest.stat().st_mode | 0o100)
    if has_skill:
        native = ".claude" if agent.startswith("claude") else ".agents"
        if "pack" in skill:
            for name in skill["pack"]:
                dest = work / native / "skills" / name
                shutil.copytree(cfg["root"] / skill["source_dir"] / name, dest)
                if not (dest / "SKILL.md").is_file():
                    raise ValueError(f"Missing SKILL.md for {name}")
        else:
            dest = work / native / "skills" / skill["name"]
            shutil.copytree(cfg["root"] / skill["source_dir"], dest)
            if not (dest / "SKILL.md").is_file():
                raise ValueError(f"Missing SKILL.md for {skill['name']}")
    if cfg.get("backend"):
        api = cfg["backend"]
        hidden_in_rails = bool(api.get("hide_client_in_rails") and has_rail)
        target_dir = (trial / "bin") if (api.get("client_to_bin") or hidden_in_rails) else work
        shutil.copytree(cfg["root"] / api["client_dir"], target_dir, dirs_exist_ok=True)
        client = target_dir / Path(api["client_executable"]).name
        client.chmod(client.stat().st_mode | 0o100)
        if hidden_in_rails:
            internal = trial / "bin" / ("." + client.name + "-internal")
            client.rename(internal)
            internal.chmod(internal.stat().st_mode | 0o100)
        (trial / "bin/replies").mkdir(exist_ok=True)
    return rail_hash


def environment(trial):
    env = {key: os.environ[key] for key in ("USER", "LOGNAME", "LANG", "LC_CTYPE",
                                           "__CF_USER_TEXT_ENCODING") if key in os.environ}
    env.update(HOME=str(trial / "home"), TMPDIR=str(trial / "tmp") + "/",
               PATH=f"{trial}/bin:/usr/bin:/bin:/usr/sbin:/sbin", SHELL="/bin/bash",
               PYTHONDONTWRITEBYTECODE="1", TERM="dumb",
               GIT_CONFIG_GLOBAL=str(trial / "home/.gitconfig"),
               GIT_CONFIG_NOSYSTEM="1",
               XDG_CONFIG_HOME=str(trial / "home/.config"))
    return env


def codex_env(trial):
    env = environment(trial)
    home = trial / "control/codex"
    home.mkdir(mode=0o700, exist_ok=True)
    auth = home / "auth.json"
    if not auth.exists():
        source = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
        shutil.copyfile(source, auth)
        auth.chmod(0o600)
    if json.loads(auth.read_text()).get("auth_mode") != "chatgpt":
        raise ValueError("Codex requires a ChatGPT subscription login")
    env.update(CODEX_HOME=str(home))
    return env


def claude_env(trial, port):
    env = environment(trial)
    url = f"http://127.0.0.1:{port}"
    sh_home = f'export HOME="{trial / "home"}"\n'
    (trial / "home/.zshenv").write_text(sh_home)
    bashenv = trial / "home/.bashenv"
    bashenv.write_text(sh_home)
    env.update(HOME=str(Path.home()), HTTPS_PROXY=url, HTTP_PROXY=url, https_proxy=url,
               http_proxy=url, ENABLE_CLAUDEAI_MCP_SERVERS="false", DISABLE_AUTOUPDATER="1",
               DISABLE_TELEMETRY="1", CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY="1",
               CLAUDE_CODE_TMPDIR=str(trial / "tmp"), ZDOTDIR=str(trial / "home"),
               BASH_ENV=str(bashenv),
               GIT_CONFIG_GLOBAL=str(trial / "home/.gitconfig"),
               GIT_CONFIG_NOSYSTEM="1",
               XDG_CONFIG_HOME=str(trial / "home/.config"))
    return env


def fence(trial, port):
    # The native subscription login needs the macOS login keychain. No Claude home
    # files or other keychains are readable. Ancestor metadata lets the CLI vet settings.
    home = Path.home()
    profile = f"""(version 1)
(allow default)
(deny file-read* (subpath "{home}") (subpath "/Volumes"))
(allow file-read-metadata (literal "{home}") (literal "{home}/Library") (literal "{home}/Library/Caches") (literal "{CACHE}") (literal "{trial}") (literal "{trial}/control"))
(allow file-read* (literal "{CLAUDE}") (literal "{home}/Library/Keychains/login.keychain-db")
  (subpath "{trial}/work") (subpath "{trial}/home") (subpath "{trial}/tmp")
  (subpath "{trial}/bin") (literal "{trial}/control/settings.json") (literal "{trial}/control/mcp.json"))
(deny file-write*)
(allow file-write* (subpath "{trial}/work") (subpath "{trial}/home") (subpath "{trial}/tmp")
  (literal "/dev/null") (literal "/dev/tty"))
(deny network-outbound)
(allow network-outbound (remote tcp "localhost:{port}"))
(deny process-exec (literal "/usr/bin/osascript") (literal "/usr/bin/open") (literal "/usr/bin/crontab") (literal "/bin/launchctl"))
"""
    path = trial / "control/fence.sb"
    path.write_text(profile)
    return path
