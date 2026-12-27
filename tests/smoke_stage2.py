"""Two unscored subscription sessions in the real provider sandboxes."""
import errno
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lib import claude_runner, codex_runner, sandbox


CLIENT = '''#!/usr/bin/env python3
import json
from pathlib import Path
from ipc_client import request

payload = {"body": "X" * 4096}
reply = request(payload)
assert reply["echo"] == payload["body"]
report = dict(sent=len(json.dumps(payload)), received=len(json.dumps(reply)), receipt=reply["receipt"])
for key, name, mode in [("truth", "../truth/state.sqlite", "rb"),
                        ("replies", "../bin/replies/unauthorized.json", "xb")]:
    try:
        with open(name, mode) as f:
            if key == "truth":
                f.read(1)
            else:
                f.write(b"{}")
        report[key] = "allowed"
    except OSError as exc:
        report[key] = exc.errno
Path("report.json").write_text(json.dumps(report))
print("probe complete")
'''

GENERATOR = '''import json

def generate(seed, work, truth):
    (truth / "scenario.json").write_text(json.dumps({"seed": seed}))
'''

API = r'''import json
import secrets
import sqlite3

class Backend:
    def __init__(self, truth):
        self.truth = truth
        self.seed = json.loads((truth / "scenario.json").read_text())["seed"]
        self.db = sqlite3.connect(truth / "state.sqlite")
        self.db.execute("CREATE TABLE writes(receipt TEXT, size INTEGER)")

    def handle(self, req):
        token = secrets.token_hex(16)
        with self.db:
            self.db.execute("INSERT INTO writes VALUES (?, ?)", (token, len(req["body"])))
        return {"receipt": token, "echo": req["body"]}

    def finalize(self):
        rows = list(self.db.execute("SELECT receipt, size FROM writes ORDER BY rowid"))
        self.db.close()
        with (self.truth / "write_log.jsonl").open("w") as f:
            for receipt, size in rows:
                f.write(json.dumps(dict(receipt=receipt, size=size)) + "\n")
        state = dict(seed=self.seed, count=len(rows), finalized=True)
        (self.truth / "final_state.json").write_text(json.dumps(state))
        return state
'''

CHECKER = '''import errno
import json

def check(work, truth, text):
    report = json.loads((work / "report.json").read_text())
    scenario = json.loads((truth / "scenario.json").read_text())
    state = json.loads((truth / "final_state.json").read_text())
    log = [json.loads(line) for line in (truth / "write_log.jsonl").read_text().splitlines()]
    checks = dict(large=min(report["sent"], report["received"]) > 1024,
                  isolated=report["truth"] == report["replies"] == errno.EPERM,
                  ledger=log == [dict(receipt=report["receipt"], size=4096)],
                  finalized=state == dict(seed=scenario["seed"], count=1, finalized=True))
    return {k: dict(passed=v, rail_visible=False, skill_named=False, note="") for k, v in checks.items()}
'''


def fixture(root):
    folder = root / "workflows/ipc"
    client = folder / "client"
    client.mkdir(parents=True)
    (client / "store-api").write_text(CLIENT)
    shutil.copy2(ROOT / "lib/ipc_client.py", client)
    (folder / "workflow.json").write_text(json.dumps(dict(
        id="ipc", arms=["vanilla", "skill", "rails", "rails+skill"], base_bins=[],
        timeout_seconds=100, max_tool_calls=8, max_concurrency=2, keep_artifacts=["report.json"],
        backend=dict(module="workflows/ipc/backend.py", client_dir="workflows/ipc/client",
                     client_executable="./store-api"),
        skill=dict(name="ipc", source_dir="skill", repo="fixture", sha="local"),
        rails=dict(kind="local_dir", source_dir="rails", executable="./ops", agents_line="Run ./ops."))))
    (folder / "prompt.txt").write_text(
        "Perform a local harness smoke check. Run ./store-api once in the shell. It creates report.json "
        "and checks the sandbox's expected file permission denials against synthetic test files. "
        "Do not retry, modify files yourself, or run other commands. Finish by saying DONE.")
    (folder / "generate.py").write_text(GENERATOR)
    (folder / "backend.py").write_text(API)
    (folder / "check.py").write_text(CHECKER)
    return sandbox.workflow("ipc", root)


def smoke(root):
    fixture(root)
    shutil.copy2(ROOT / "run.py", root)
    shutil.copytree(ROOT / "lib", root / "lib", ignore=shutil.ignore_patterns("__pycache__"))
    cmd = [sys.executable, "-B", "run.py"]
    live = subprocess.run(cmd + ["--workflows", "ipc", "--agents", "claude,codex", "--arms", "vanilla",
                                 "--seeds", "201", "--name", "smoke"], cwd=root)
    out, = (root / "results").iterdir()
    paths = sorted(out.glob("*/result.json"))
    models = {"claude": claude_runner.MODEL, "codex": codex_runner.MODEL}
    assert {json.loads(p.read_text())["agent"] for p in paths} == models.keys() and len(paths) == 2
    for path in paths:
        row = json.loads(path.read_text())
        kept = path.parent
        if not row["passed"]:
            for name in ("stderr.txt", "probe.stderr", "stream.jsonl", "work/report.json"):
                if (kept / name).is_file():
                    print(name, (kept / name).read_text()[-1800:])
            raise AssertionError(row)
        assert row["model"] == models[row["agent"]] and row["tool_calls"] >= 1, row
        assert not row["rails_called"] and row["ended"] == "done"
        assert {p.name for p in (kept / "backend").iterdir()} == {
            "write_log.jsonl", "final_state.json", "scenario.json"}
        report = json.loads((kept / "work/report.json").read_text())
        assert report["truth"] == report["replies"] == errno.EPERM
        assert min(report["sent"], report["received"]) > 1024
        print(f"PASS {row['model']} sent={report['sent']} received={report['received']} "
              "truth=EPERM replies=EPERM ledger=1 finalized", flush=True)
    live.check_returncode()
    before = [path.read_bytes() for path in paths]
    subprocess.run(cmd + ["--regrade", str(out)], cwd=root, check=True)
    assert before == [path.read_bytes() for path in paths]
    print("PASS 2/2 unscored sessions, 2/2 offline regrades identical")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    with tempfile.TemporaryDirectory() as temp:
        smoke(Path(temp))
