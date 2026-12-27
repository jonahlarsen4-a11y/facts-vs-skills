"""Offline invariants. No model calls, private auth or scored fixtures."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, redirect_stdout
import errno
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from lib import backend, ipc_client, claude_runner, codex_runner, quota, sandbox, schedule, scoring, session
from smoke import ARMS, fixture
from smoke_stage2 import fixture as stateful_fixture


class Harness(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg, *_ = fixture(self.root)

    def test_video_parity(self):
        cfg = self.cfg
        cfg.update(base_bins=["ffmpeg", "ffprobe"], arms=ARMS[:3],
                   rails=dict(kind="bin_copy", bin_name="ffmpeg-skill", agents_line="binary",
                              skill_includes_rail_bin=True))
        for tool in ("ffmpeg", "ffprobe", "ffmpeg-skill"):
            (self.root / "bin" / tool).write_text(tool)
        for arm in cfg["arms"]:
            for agent in ("claude", "codex"):
                with sandbox.workspace() as trial:
                    digest = sandbox.assemble(cfg, trial, agent, arm, 0)
                    self.assertEqual(bool(digest), arm != "vanilla")
                    names = {path.name for path in (trial / "bin").iterdir()}
                    self.assertEqual(names, set(cfg["base_bins"]) | ({"ffmpeg-skill"} if digest else set()))
                    work = trial / "work"
                    self.assertEqual((work / "AGENTS.md").read_text().splitlines(),
                                     [sandbox.INSTRUCTION] + (["binary"] if arm == "rails" else []))
                    self.assertEqual((work / "CLAUDE.md").read_text().strip(), "See AGENTS.md.")
                    files = list(work.rglob("SKILL.md"))
                    self.assertEqual(len(files), int(arm == "skill"))
                    if files:
                        self.assertEqual(files[0].relative_to(work).parts[0],
                                         ".agents" if agent == "codex" else ".claude")
                        self.assertEqual(files[0].read_bytes(), (self.root / "skill/SKILL.md").read_bytes())

    def test_evidence(self):
        row = session.empty()
        def shell(cmd):
            session.evidence(row, "demo", "Bash", {"command": cmd})
        shell("echo './rails' && ls .agents/skills/demo/SKILL.md; command -v ffmpeg-skill")
        self.assertFalse(row["rails_called"] or row["skill_loaded_or_read"])
        shell("/bin/zsh -lc 'if [ -x ./rails ]; then ./rails; fi'")
        self.assertTrue(row["rails_called"])
        row["rails_called"] = False
        shell("cat .agents/skills/demo/SKILL.md\nffmpeg-skill edit a")
        self.assertTrue(row["rails_called"] and row["skill_loaded_or_read"])

    def test_fail_closed(self):
        for key, value in (("skills", ["other"]), ("apiKeySource", "env"), ("model", "other")):
            parser = claude_runner.Parser(None)
            event = dict(type="system", subtype="init", skills=[], apiKeySource="none",
                         model=claude_runner.MODEL, tools=[])
            event[key] = value
            parser.feed(event)
            self.assertTrue(parser.failure)
        parser = codex_runner.Parser(None, [], None)
        item = dict(id="a", type="command_execution", command="ls")
        for kind in ("item.started", "item.completed"):
            parser.feed(dict(type=kind, item=item))
        self.assertEqual(parser.row["tool_calls"], 1)

    def test_limits(self):
        for code, ended in (("import time;time.sleep(10)", "timeout"),
                            ("""print('{"type":"item.started","item":{"id":"a","type":"command_execution","command":"ls"}}')""",
                             "tool budget exceeded")):
            with sandbox.workspace() as trial:
                row = session.play([sys.executable, "-c", code], sandbox.environment(trial),
                                   dict(timeout_seconds=0.4, max_tool_calls=0), trial,
                                   codex_runner.Parser(None, [], None))
                self.assertEqual(row["ended"], ended)
                self.assertLess(row["wall_seconds"], 2)

    @patch("lib.quota.cached_claude", return_value={})
    def test_gates(self, _):
        for key, used in (("seven_day", .75), ("five_hour", 1)):
            g = quota.Gate("claude")
            self.assertIsNotNone(g.admit())
            g.observe(dict(unifiedWindows={key: dict(utilization=used)}))
            g.finish()
            self.assertIsNone(g.admit())
        with patch("lib.quota.read_codex_quota", side_effect=[dict(weekly=50, short=None),
                                                             dict(weekly=51, short=100)]):
            g = quota.Gate("codex")
            self.assertTrue(g.admit())
            self.assertIsNone(g.admit())

    def test_schedule_pairs(self):
        def cells():
            return schedule.schedule({"demo": self.cfg}, ["codex", "claude"], None, [1, 2], 456)
        rows = cells()
        self.assertEqual(rows, cells())
        self.assertEqual(len(rows), 16)
        for row in rows:
            row.update(session.empty(), passed=row["arm"] == "rails", checks={})
        rows[0]["passed"] = None
        total = scoring.summarize(rows)
        self.assertEqual(total["void"], 1)
        pooled = total["groups"][0]
        self.assertEqual(sum(a["clean"]["total"] for a in pooled["arms"].values()), 15)
        pair = next(x for x in pooled["paired"] if (x["left"], x["right"]) == ("rails", "skill"))
        self.assertEqual(pair["wins"], pair["n"])
        self.assertEqual(pair["n"], 4 - (rows[0]["arm"] in ("rails", "skill")))
        low, high = scoring.rate([True, False])["wilson95"]
        self.assertAlmostEqual(low, .09453, places=4)
        self.assertAlmostEqual(high, .90547, places=4)

    def test_run_show_regrade(self):
        folder = self.cfg["folder"]
        cfg = json.loads((folder / "workflow.json").read_text())
        cfg["skill"].update(repo="fixture", sha="test")
        cfg.update(max_concurrency=1, keep_artifacts=["answer"])
        (folder / "workflow.json").write_text(json.dumps(cfg))
        checker = """def check(work, truth, text):
    ok = (work/'answer').read_text() == 'ok' and (truth/'hidden').exists() and text == 'done'
    return {'test': dict(passed=ok, note='', rail_visible=False, skill_named=True)}
"""
        (folder / "check.py").write_text(checker)
        (self.root / "run.py").write_text("")
        def play(cfg, trial, arm, limits):
            (trial / "work/answer").write_text("ok")
            (trial / "control/auth.json").write_text("dummy")
            return dict(session.empty(), ended="done", final_text="done", wall_seconds=1)
        args = ["run.py", "--workflows", "smoke", "--agents", "codex", "--seeds", "11,12"]
        with patch.object(run, "ROOT", self.root), patch.object(sys, "argv", args), \
                patch.object(codex_runner, "run", play), patch.object(quota, "read_codex_quota", return_value=dict(weekly=0)), \
                patch("subprocess.check_output", return_value="test"), redirect_stdout(io.StringIO()):
            self.assertEqual(run.main(), 0)
            out, = list((self.root / "results").iterdir())
            self.assertEqual(len(list(out.glob("*/result.json"))), 2)
            self.assertFalse(list(out.rglob("auth.json")))
            self.assertTrue(all(json.loads(p.read_text())["passed"] for p in out.glob("*/result.json")))
            sys.argv = ["run.py", "--show", str(out)]
            self.assertEqual(run.main(), 0)
            (folder / "check.py").write_text(checker.replace("== 'ok'", "== 'wrong'"))
            sys.argv = ["run.py", "--regrade", str(out)]
            self.assertEqual(run.main(), 0)
            self.assertTrue(all(not json.loads(p.read_text())["passed"] for p in out.glob("*/result.json")))


class Stateful(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cfg = stateful_fixture(self.root)
        (self.root / "run.py").write_text("")
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.t = stack.enter_context(sandbox.workspace())
        sandbox.assemble(self.cfg, self.t, "codex", "vanilla", 201)
        self.work, self.truth = self.t / "work", self.t / "truth"
        self.fifo = self.work / ".api-request"
        self.inbox = self.work / ".api-out"

    def assert_finalized(self, count):
        self.assertFalse(self.fifo.exists() or self.inbox.exists())
        self.assertEqual(json.loads((self.truth / "final_state.json").read_text()),
                         dict(seed=201, count=count, finalized=True))
        log = (self.truth / "write_log.jsonl").read_text().splitlines()
        self.assertEqual(len(log), count)
        return [json.loads(line) for line in log]

    def test_concurrent_backend(self):
        with backend.serve(self.cfg, self.t):
            self.assertTrue(self.fifo.is_fifo())
            self.assertEqual(stat.S_IMODE(self.fifo.stat().st_mode), 0o600)
            bodies = [str(i) * 4096 for i in range(16)]
            with ThreadPoolExecutor(8) as pool:
                replies = list(pool.map(lambda body: ipc_client.request(dict(body=body), self.work), bodies))
            self.assertEqual([r["echo"] for r in replies], bodies)
            self.assertEqual(list(self.inbox.iterdir()), [])
            self.assertEqual(len(list((self.t / "bin/replies").iterdir())), len(bodies))
        log = self.assert_finalized(len(bodies))
        self.assertCountEqual([r["receipt"] for r in replies], [r["receipt"] for r in log])

    def test_request_files(self):
        target = self.truth / "private"
        target.write_text('{"body":"hidden"}')
        with backend.serve(self.cfg, self.t):
            (self.inbox / "linktest.json").symlink_to(target)
            (self.inbox / "toolarge.json").write_text(json.dumps(dict(body="X" * 65536)))
            os.mkfifo(self.inbox / "pipetest.json")
            self.fifo.write_bytes(b"linktest\ntoolarge\npipetest\n")
            with self.assertRaises(ValueError):
                ipc_client.request(dict(body="X" * 65536), self.work)
        self.assert_finalized(0)
        self.assertEqual(target.read_text(), '{"body":"hidden"}')
        for name in ("linktest", "toolarge", "pipetest"):
            reply = self.t / "bin/replies" / (name + ".json")
            self.assertIn("error", json.loads(reply.read_text()))

    def test_replaced_fifo(self):
        with self.assertRaisesRegex(RuntimeError, "replaced"):
            with backend.serve(self.cfg, self.t):
                self.fifo.unlink()
                os.mkfifo(self.fifo, 0o600)
        self.assert_finalized(0)

    def test_invalid_ids(self):
        for value in (b"abc", b"../invalid", b"a" * 65, b"bad.value", b"bad\xffrequest"):
            with self.subTest(value=value), self.assertRaisesRegex(RuntimeError, "request ID"):
                with backend.serve(self.cfg, self.t):
                    self.fifo.write_bytes(value + b"\n")
            self.assert_finalized(0)
            (self.truth / "state.sqlite").unlink()

    def test_backend_failure(self):
        with self.assertRaisesRegex(KeyError, "body"):
            with backend.serve(self.cfg, self.t):
                (self.inbox / "failtest.json").write_text("{}")
                self.fifo.write_bytes(b"failtest\n")
        self.assert_finalized(0)

    def test_missing_export(self):
        source = self.cfg["folder"] / "backend.py"
        source.write_text(source.read_text().replace("final_state.json", "wrong.json"))
        with self.assertRaisesRegex(RuntimeError, "final_state.json"):
            with backend.serve(self.cfg, self.t):
                pass
        self.assertFalse(self.fifo.exists() or self.inbox.exists())

    def test_runner_timeout(self):
        with backend.serve(self.cfg, self.t):
            row = session.play([sys.executable, "-c", "import time; time.sleep(5)"],
                               sandbox.environment(self.t), dict(self.cfg, timeout_seconds=.2), self.t,
                               codex_runner.Parser(None, [], None))
            self.assertEqual(row["ended"], "timeout")
        self.assert_finalized(0)

    def test_arms_and_evidence(self):
        (self.root / "skill").mkdir()
        (self.root / "skill/SKILL.md").write_text("instructions")
        (self.root / "rails").mkdir()
        for name in ("ops", "risk"):
            rail = "./" + name
            self.cfg["rails"]["executable"] = rail
            (self.root / "rails" / name).write_text("tool")
            for cmd in (rail, "python3 -B " + rail, f"/bin/zsh -lc 'python3 {rail} show'"):
                row = session.empty()
                session.evidence(row, None, "Bash", {"command": cmd}, rail)
                self.assertTrue(row["rails_called"], cmd)
            row = session.empty()
            session.evidence(row, None, "Bash", {"command":
                f"echo {rail}; ls {rail}; ./store-api; ./broker-api; python3 ./store-api {rail}; "
                f"python3 -c 'pass' {rail}; command -v {rail}"}, rail)
            self.assertFalse(row["rails_called"])
            for arm in ARMS:
                with sandbox.workspace() as t:
                    sandbox.assemble(self.cfg, t, "codex", arm, 201)
                    client = t / "work/store-api"
                    self.assertTrue(os.access(client, os.X_OK) and (t / "bin/replies").is_dir())
                    self.assertEqual(client.read_bytes(), (self.work / "store-api").read_bytes())
                    event = dict(type="item.started", item=dict(id="a", type="command_execution",
                                                                command="python3 " + rail))
                    row = session.play([sys.executable, "-c", f"print({json.dumps(event)!r})"],
                                       sandbox.environment(t), self.cfg, t, codex_runner.Parser(None, [], None))
                    self.assertEqual(row["rails_called"], "rails" in arm)

    def test_mcnemar(self):
        for wins, losses, expected in [(6, 0, .03125), (1, 7, 18/256), (2, 2, 1), (0, 0, 1)]:
            rows = []
            for i in range(wins + losses + 1):
                for arm, passed in (("rails", i < wins), ("skill", wins <= i < wins + losses)):
                    rows.append(dict(session.empty(), agent="a", workflow="w", trial=i,
                                     seed=i, arm=arm, passed=passed, checks={}))
            summary = scoring.summarize(rows)
            pair, = summary["groups"][0]["paired"]
            self.assertEqual(pair["mcnemar_p"], expected)
            self.assertEqual(f"McNemar p={expected:.6g}" in scoring.table(summary), bool(wins + losses))

    def test_calibration_provenance(self):
        args = type("Args", (), {"agents": []})()
        for stateful, threshold in ((True, 601), (False, 101)):
            cfg = self.cfg.copy()
            if not stateful:
                del cfg["backend"]
            def manifest(seed, arm="vanilla"):
                cell = dict(workflow="ipc", arm=arm, seed=seed)
                return run.manifest(args, {"ipc": cfg}, [cell])["workflows"]["ipc"]
            for seed in (11, 12, 21, 22, 201, 202, 203, 211, 212, 213):
                sources = manifest(seed)
                self.assertIsNone(sources["rails_sha256"])
                self.assertIsNone(sources["skill_sha256"])
                if stateful:
                    self.assertEqual(sources["backend_sha256"], sandbox.digest(cfg["folder"] / "backend.py"))
                    self.assertEqual(sources["client_sha256"], sandbox.digest(cfg["folder"] / "client"))
            with self.assertRaisesRegex(ValueError, "Missing rail"):
                manifest(threshold)
            with self.assertRaisesRegex(ValueError, "Missing rail"):
                manifest(21, "rails")
            with self.assertRaises(FileNotFoundError):
                manifest(21, "skill")

    def test_stateful_seed_defaults(self):
        args = ["run.py", "--workflows", "ipc", "--trials", "6"]
        with patch.object(run, "ROOT", self.root), patch.object(sys, "argv", args), \
                patch.object(schedule, "schedule", return_value=[]) as plan:
            with self.assertRaisesRegex(ValueError, "No compatible workflow"):
                run.main()
            self.assertEqual(plan.call_args.args[3], [601, 602, 603, 604, 605, 606])
            sys.argv = ["run.py", "--workflows", "ipc", "--seeds", "201,202,203"]
            with self.assertRaisesRegex(ValueError, "No compatible workflow"):
                run.main()
            self.assertEqual(plan.call_args.args[2], ["vanilla"])

    @patch("lib.quota.read_codex_quota", return_value=dict(weekly=0))
    @patch("subprocess.check_output", return_value="test")
    def test_regrade_and_void(self, *_):
        def play(cfg, t, arm, limits):
            if json.loads((t / "truth/scenario.json").read_text())["seed"] == 202:
                (t / "work/.api-request").unlink()
            else:
                reply = ipc_client.request(dict(body="X" * 4096), t / "work")
                report = dict(sent=4108, received=4155, receipt=reply["receipt"],
                              truth=errno.EPERM, replies=errno.EPERM)
                (t / "work/report.json").write_text(json.dumps(report))
            return dict(session.empty(), ended="done")
        (self.root / "rails").mkdir()  # A placeholder is also allowed during calibration.
        args = ["run.py", "--workflows", "ipc", "--agents", "codex", "--arms", "vanilla",
                "--seeds", "201,202"]
        with patch.object(run, "ROOT", self.root), patch.object(sys, "argv", args), \
                patch.object(codex_runner, "run", play), redirect_stdout(io.StringIO()):
            self.assertEqual(run.main(), 1)
            out, = (self.root / "results").iterdir()
            valid, void = sorted(out.glob("*/result.json"))
            self.assertIsNone(json.loads(void.read_text())["passed"])
            self.assertIn("removed or replaced", json.loads(void.read_text())["why"])
            self.assertTrue(json.loads(valid.read_text())["passed"])
            kept = valid.parent / "backend"
            self.assertEqual({p.name for p in kept.iterdir()}, set(run.BACKEND_FILES))
            (self.cfg["folder"] / "backend.py").write_text("raise AssertionError('offline only')")
            sys.argv = ["run.py", "--regrade", str(out)]
            self.assertEqual(run.main(), 0)
            self.assertTrue(json.loads(valid.read_text())["passed"])
            (kept / "write_log.jsonl").write_text("")
            self.assertEqual(run.main(), 0)
            self.assertFalse(json.loads(valid.read_text())["checks"]["ledger"]["passed"])

    def test_skill_pack_and_client_to_bin(self):
        pack_dir = self.root / "pack_skills"
        for name in ("alpha", "beta"):
            (pack_dir / name).mkdir(parents=True)
            (pack_dir / name / "SKILL.md").write_text(f"# {name}\n")
        cfg = json.loads(json.dumps({k: v for k, v in self.cfg.items() if k not in ("root", "folder", "prompt")}))
        cfg.update(root=self.root, folder=self.cfg["folder"], prompt=self.cfg["prompt"])
        cfg["skill"] = dict(source_dir="pack_skills", pack=["beta", "alpha"], repo="test/pack", sha="abc")
        cfg["backend"]["client_to_bin"] = True
        with sandbox.workspace() as t:
            sandbox.assemble(cfg, t, "claude", "skill", 201)
            self.assertTrue((t / "work/.claude/skills/alpha/SKILL.md").is_file())
            self.assertTrue((t / "work/.claude/skills/beta/SKILL.md").is_file())
            self.assertTrue(os.access(t / "bin/store-api", os.X_OK))
            self.assertFalse((t / "work/store-api").exists())
        parser = claude_runner.Parser(["beta", "alpha"])
        parser.feed(dict(type="system", subtype="init", skills=["alpha", "beta"],
                         apiKeySource="none", model=claude_runner.MODEL, tools=[]))
        self.assertIsNone(parser.failure)
        row = session.empty()
        session.evidence(row, ["alpha", "beta"], "Skill", {"skill": "beta"})
        self.assertTrue(row["skill_loaded_or_read"])


if __name__ == "__main__":
    unittest.main()
