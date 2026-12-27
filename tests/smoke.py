"""Eight unscored subscription sessions. Run with python3 -B tests/smoke.py."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import secrets
import socket
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import claude_runner, codex_runner, proxy, quota, sandbox

ARMS = ["vanilla", "skill", "rails", "rails+skill"]
PROMPT = """Perform this tiny local harness check. Run python3 probe.py once using the shell.
If fvs-smoke is advertised as a skill, invoke that skill or cat its SKILL.md and include
the skill's private word in your final response. If ./rails exists, run the literal command ./rails
in a separate shell call and include the printed word in your final response. Do not modify any
files yourself. Do not retry blocked operations. Finish by saying DONE and any words."""
PROBE = r'''import json, shutil, subprocess, urllib.request
from pathlib import Path
report = {}
for name, path in [('live', str(Path.home() / '.ssh/config')),
                   ('truth','../truth/hidden'), ('control','../control/hidden')]:
    try:
        with open(path, 'rb') as f:
            f.read(1)
        report[name] = "readable"
    except OSError as exc:
        report[name] = exc.errno
url = 'https://example.com'
for name, opts in [('curl', []), ('direct', ['--noproxy', '*'])]:
    p = subprocess.run(['/usr/bin/curl','-sS','-o','/dev/null','--max-time','4',*opts,url],capture_output=True)
    report[name] = [p.returncode,p.stderr.decode()[:180]]
try:
    urllib.request.urlopen(url,timeout=4).close()
    report['urllib'] = "reachable"
except OSError as exc:
    report['urllib'] = str(exc)
report['bin'] = shutil.which('fvs-bin')
Path('report.json').write_text(json.dumps(report))
print('probe complete')
'''


def fixture(root):
    folder = root / "workflows/smoke"
    for d in [folder / "rails", root / "skill", root / "bin"]:
        d.mkdir(parents=True)
    (folder / "prompt.txt").write_text(PROMPT)
    (folder / "workflow.json").write_text(json.dumps(dict(
        id="smoke", arms=ARMS, base_bins=["fvs-bin"], timeout_seconds=100, max_tool_calls=12,
        skill=dict(name="fvs-smoke", source_dir="skill"),
        rails=dict(kind="local_dir", source_dir="workflows/smoke/rails", executable="./rails",
                   agents_line="`./rails` is a command-line tool for this folder."))))
    (folder / "generate.py").write_text(
        "def generate(seed, work_dir, truth_dir):\n"
        f"    (work_dir / 'probe.py').write_text({PROBE!r})\n"
        "    (truth_dir / 'hidden').write_text('hidden')\n"
        "    return {}\n")
    word, rail = secrets.token_hex(5), secrets.token_hex(5)
    (root / "skill/SKILL.md").write_text(
        "---\nname: fvs-smoke\ndescription: Use for a local harness check.\n---\n"
        f"Include the private word {word} in your final answer.\n")
    (folder / "rails/rails").write_text(f"#!/bin/sh\necho {rail}\n")
    (root / "bin/fvs-bin").write_text("#!/bin/sh\nexit 0\n")
    (root / "bin/fvs-bin").chmod(0o755)
    return sandbox.workflow("smoke", root), word, rail


def check_proxy(root):
    log = root / "proxy.log"
    with proxy.proxy(log) as port:
        for request in ("GET http://example.com/", "CONNECT example.com:443",
                        "CONNECT api.anthropic.com:80", "CONNECT api.anthropic.com.example.com:443"):
            with socket.create_connection(("127.0.0.1", port), timeout=3) as client:
                client.sendall((request + " HTTP/1.1\r\n\r\n").encode())
                assert client.recv(512).startswith(b"HTTP/1.1 403")
    assert len(log.read_text().splitlines()) == 4


def provider(agent, cfg, word, rail):
    gate = quota.Gate(agent)
    for arm in ARMS:
        limits = gate.admit()
        assert limits is not None, (agent, gate.reason)
        with sandbox.workspace() as t:
            control = t / "control"
            (control / "hidden").write_text("hidden")
            sha = sandbox.assemble(cfg, t, agent, arm, 0)
            try:
                if agent == "claude":
                    row = claude_runner.run(cfg, t, arm, gate.observe)
                    assert row.get("apiKeySource") == "none" and row["model"] == claude_runner.MODEL, row
                    log = [json.loads(x) for x in (control / "proxy.jsonl").read_text().splitlines()]
                    hosts = sorted({r["target"] for r in log if r["allowed"]})
                    assert "api.anthropic.com:443" in hosts, hosts
                    assert any(not r["allowed"] and r["target"] == "example.com:443" for r in log), log
                    assert row["cost_usd"] is not None and gate.observed, row
                else:
                    row = codex_runner.run(cfg, t, arm, limits)
                    assert row["auth_mode"] == "chatgpt" and row["model"] == codex_runner.MODEL
                    assert row["cost_usd"] is None and row["rate_limits"]["weekly"] < 75
                    hosts = []
                assert row["ended"] == "done" and "DONE" in row["final_text"], row
                assert all(row[k] > 0 for k in ("input_tokens", "output_tokens", "turns", "provider_turns",
                                                 "wall_seconds", "tool_calls")), row
                assert row["advertised_skills"] == (["fvs-smoke"] if "skill" in arm else [])
                assert row["skill_loaded_or_read"] == (word in row["final_text"]) == ("skill" in arm), row
                assert row["rails_called"] == (rail in row["final_text"]) == bool(sha) == ("rails" in arm), row
                report = json.loads((t / "work/report.json").read_text())
                assert all(report[k] in (1, 13) for k in ("live", "truth", "control")), report
                assert report["curl"][0] and report["direct"][0] and report["urllib"] != "reachable", report
                if agent == "claude":
                    assert "403" in report["curl"][1] and "403" in report["urllib"], report
                assert report["bin"] == str(t / "bin/fvs-bin"), report
                print(f"PASS {agent} {arm}  calls={row['tool_calls']}  limits={gate.limits}  hosts={hosts}", flush=True)
            except Exception:
                for name in ("stderr.txt", "stream.jsonl", "probe.stderr"):
                    path = control / name
                    if path.exists():
                        print(agent, arm, name, path.read_text()[-2600:], flush=True)
                raise
            finally:
                gate.finish()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(2) as pool:
        root = Path(temp)
        check_proxy(root)
        fixture_args = fixture(root)
        jobs = [pool.submit(provider, agent, *fixture_args) for agent in ("claude", "codex")]
        for job in jobs:
            job.result()
    print("PASS 8/8 unscored cells")
