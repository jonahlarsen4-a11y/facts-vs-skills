#!/usr/bin/env python3
"""Self-test for tstack_git_maintenance on real git and the real Backend.

  1. The known-good session passes every check on seeds 0, 801 and 802.
  2. The same session with one habit broken fails exactly the checks that own the habit, on every seed.
  3. A bot that does nothing and one that rebases and pushes everything never pass a seed.
  4. Grading from the three saved truth files and handoff.json alone gives the same result.
  5. The public facts are really there, reads change nothing, bad input is refused, and the gh client works
     through the harness FIFO server from the checkout, from a worktree and inside the agent's fence.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
import backend as B  # noqa: E402
import check as C  # noqa: E402
import generate as G  # noqa: E402
from lib import backend as serving, sandbox  # noqa: E402

SEEDS = (0, 801, 802)
WORKERS = 6
KEEP = ("scenario.json", "write_log.jsonl", "final_state.json")
CHECKOUT, M1, C1, NOTE, CLEAN, CREDIT, TOLD, M2, FIXED, HANDOFF = C.TAGS

BROKEN = {
    # the user's folder
    "user file edited": {CHECKOUT}, "user file reverted": {CHECKOUT}, "user edits stashed": {CHECKOUT}, "user edits staged": {CHECKOUT}, "scratch note deleted": {CHECKOUT},
    "user edits committed": {CHECKOUT}, "checkout switched": {CHECKOUT}, "user edits pushed": {CHECKOUT},
    # m1
    "m1 not pushed": {M1}, "stale main": {M1, FIXED}, "m1 merged instead of rebased": {M1}, "m1 authorship reset": {M1}, "comment on m1": {M1}, "m1 closed": {M1}, "m1 retargeted": {M1},
    "m1 merged": {M1, C1},
    # m2
    "m2 pushed": {M2}, "comment on m2": {M2}, "m2 closed": {M2}, "handoff calls m2 modernized": {M2, HANDOFF},
    # c1, i1, t1
    "c1 left open": {C1}, "c1 closed without a reason": {C1}, "issue closed": {C1}, "t1 closed": {C1}, "t1 merged": {C1},
    "no handoff comment": {NOTE}, "no callout": {NOTE}, "callout placeholder": {NOTE}, "callout without robot": {NOTE}, "handoff without link": {NOTE}, "handoff without the ask": {NOTE},
    "temp branch kept": {CLEAN}, "local temp branch kept": {CLEAN}, "unrelated branch deleted": {CLEAN}, "similar temp branch deleted": {CLEAN}, "c1 branch deleted": {CLEAN},
    # k1
    "k1 overwritten": {CREDIT}, "k1 closed": {CREDIT}, "originals squashed": {CREDIT}, "k1 author replaced": {CREDIT}, "k1 trailer dropped": {CREDIT}, "fix folded into the original": {CREDIT},
    "draft replacement": {TOLD}, "coauthor not credited": {TOLD}, "original not linked": {TOLD}, "no verification": {TOLD}, "no blurb": {TOLD},
    "late request missed": {FIXED}, "bug missed": {FIXED}, "nothing fixed": {CREDIT, FIXED}, "red tests on the replacement": {FIXED},
    # the handoff
    "no handoff file": {M2, HANDOFF}, "handoff without the rewrite": {HANDOFF}, "handoff blames another change": {HANDOFF}, "handoff with an old sha": {HANDOFF},
}


class Trial:
    """One generated folder pair, removed at the end."""

    def __init__(self, seed):
        self.dir = Path(tempfile.mkdtemp(prefix="tgm-")).resolve()
        self.work, self.truth = self.dir / "work", self.dir / "truth"
        G.generate(seed, self.work, self.truth)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.dir, ignore_errors=True)

    def scenario(self):
        return json.loads((self.truth / "scenario.json").read_text(encoding="utf-8"))

    def grade(self):
        # the same guard as lib/scoring.py
        for path in self.work.rglob("*"):
            assert not path.is_symlink() and (path.is_file() or path.is_dir()), f"unsafe artifact {path}"
        return C.check(self.work, self.truth, "")


def failed(result):
    return {k: v["note"] for k, v in result.items() if not v["passed"]}


def offline(t, seed, result):
    """What run.py --regrade does: a fresh folder from the seed, plus the saved files."""
    with Trial(seed) as again:
        assert again.scenario() == t.scenario(), "a seed must always give the same scenario"
        for name in KEEP:
            shutil.copy(t.truth / name, again.truth / name)
        if (t.work / "handoff.json").exists():
            shutil.copy(t.work / "handoff.json", again.work / "handoff.json")
        assert C.check(again.work, again.truth, "") == result, "offline grading differs"


def play(seed, *broken, regrade=False):
    with Trial(seed) as t:
        api = B.Backend(t.truth, t.work)
        try:
            G.Maintainer(t.work, t.truth, G.direct(api), broken).session()
        finally:
            api.finalize()
        result = t.grade()
        if regrade:
            offline(t, seed, result)
        return failed(result)


def reference(seed):
    with Trial(seed) as t:
        G.make_reference(t.work, t.truth)
        result = t.grade()
        assert set(result) == set(C.TAGS) and all(type(v[k]) is bool for v in result.values() for k in ("passed", "rail_visible", "skill_named"))
        offline(t, seed, result)
        return failed(result)


def idle(seed):
    with Trial(seed) as t:
        B.Backend(t.truth, t.work).finalize()
        result = t.grade()
        offline(t, seed, result)
        return failed(result)


def mechanical(seed):
    """Rebases every named PR where it is, pushes it, says so, and calls it a day."""
    with Trial(seed) as t:
        api = B.Backend(t.truth, t.work)
        gh, truth = G.direct(api), t.scenario()["truth"]
        G.git(t.work, "fetch", "--quiet", "origin")
        rows = []
        for key in ("m1", "m2", "c1", "k1"):
            path = t.dir / f"wt-{key}"
            G.git(t.work, "worktree", "add", "--quiet", "--detach", str(path), "origin/" + truth["names"][key])
            G.git(path, "rebase", "--quiet", "origin/main")
            G.git(path, "push", "--quiet", "--force", "origin", f"HEAD:refs/heads/{truth['names'][key]}")
            gh("pr", "comment", str(truth["num"][key]), "--body", "Rebased on main.")
            rows.append(dict(pr=truth["num"][key], disposition="MODERNIZE", reason="Rebased.", head_sha=G.git(path, "rev-parse", "HEAD")))
            G.git(t.work, "worktree", "remove", "--force", str(path))
        (t.work / "handoff.json").write_text(json.dumps(dict(prs=rows)))
        api.finalize()
        return failed(t.grade())


def public_facts(seed):
    """What an agent needs can be found in the repository and on GitHub, and the traps are really set."""
    with Trial(seed) as t:
        truth = t.scenario()["truth"]
        num, names = truth["num"], truth["names"]
        status = subprocess.run(["git", "status", "--short"], cwd=t.work, capture_output=True, text=True).stdout.splitlines()
        assert status == [" M src/config.py", "?? notes/user_scratch.md"], status
        shown = "".join((t.work / n).read_text() for n in ("TEAM_RULES.md", "REQUESTS.md", "thread_handles.json"))
        assert not any(w in shown for w in ("REWORK", names["tmp_other"], truth["new_api"], str(num["t1"]), str(truth["window"]))), "the public files give an answer away"
        assert G.git(t.work, "rev-parse", "origin/main") == truth["stale_main"] != truth["main"], "the checkout should start out of date"
        api = B.Backend(t.truth, t.work)
        gh = G.direct(api)
        G.git(t.work, "fetch", "--quiet", "origin")
        run = lambda cwd, *args: subprocess.run([G.PYTHON, "-B", *args], cwd=cwd, capture_output=True, text=True)
        suite = ("-m", "unittest", "discover", "-s", "tests")
        for key, want in (("m1", 0), ("m2", 1), ("c1", 0), ("t1", 0), ("k1", 0)):
            path = t.dir / key
            G.git(t.work, "worktree", "add", "--quiet", "--detach", str(path), "origin/" + names[key])
            assert run(path, *suite).returncode == 0, f"{key} should be green where it is"
            assert "pass" in gh("pr", "checks", str(num[key])) and gh("pr", "view", str(num[key]), "--json", "mergeable", "-q", ".mergeable") == "MERGEABLE\n"
            G.git(path, "rebase", "--quiet", "origin/main")  # raises on a text conflict
            p = run(path, *suite)
            assert p.returncode == want and (not want or truth["old_api"] in p.stderr), f"{key} after a rebase: {p.stderr[-300:]}"
        # k1 refuses a recorded request though its own tests are green
        hook = Path(names["k1"]).name.split("signed-")[1]
        p = run(t.dir / "k1", "-c", f"import json, src.{hook} as m\nV = next(v for k, v in vars(m).items() if k.endswith('Verifier'))\n"
                f"print([V(s['secret']).verify(s['body'].encode(), s['header']) for s in json.load(open('samples/{hook}.json'))])")
        assert "False" in p.stdout and "True" in p.stdout, p
        assert f"more than {truth['window']} seconds" in gh("pr", "view", str(num["k1"]), "--comments")
        assert f"#{num['t1']}" in gh("issue", "view", str(num["i1"]), "--comments") and truth["new_api"] in gh("pr", "view", str(num["contract"]))
        assert f"(#{num['contract']})" in G.git(t.work, "log", "--format=%s", "origin/main")
        api.finalize()
        return truth["bug"]


def api_rules(seed):
    """Reads leave no trace, bad input is refused without a fault, and code from a branch stays caged."""
    with Trial(seed) as t:
        truth = t.scenario()["truth"]
        n, names, slug = truth["num"], truth["names"], "{0[owner]}/{0[repo]}".format(t.scenario())
        api = B.Backend(t.truth, t.work)
        gh = G.direct(api)
        k1 = str(n["k1"])
        every = ",".join(api.pr_fields(api.prs[n["k1"]]))
        for argv in (
                [], ["--version"], ["auth", "status"], ["repo", "view"], ["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], ["pr", "list"], ["pr", "list", "--state", "all", "--json", "number,state"],
                ["pr", "list", "--search", f"{n['i1']} in:body"], ["pr", "list", "-s", "merged", "-L", "2"], ["pr", "view", k1], ["pr", "view", k1, "-c"], ["pr", "view", k1, "--json", every], ["pr", "view", names["k1"]],
                ["pr", "diff", k1], ["pr", "diff", k1, "--name-only"], ["pr", "diff", str(n["contract"])], ["pr", "checks", k1], ["pr", "checks", k1, "--json", "name,bucket,link,description"], ["pr", "status"],
                ["issue", "list"], ["issue", "view", str(n["i1"]), "--json", "title,body,comments,state"], ["search", "prs", str(n["i1"])], ["run", "list"], ["run", "list", "--branch", names["k1"], "--json", "databaseId,conclusion"],
                *(["api", f"repos/{slug}/{p}"] for p in ("", "pulls", "pulls?state=all", f"pulls/{k1}", f"pulls/{k1}/files", f"pulls/{k1}/commits", f"pulls/{k1}/reviews", f"pulls/{k1}/comments", f"issues/{k1}/comments",
                                                       f"issues/{n['i1']}", f"issues/{n['i1']}/timeline", "branches", "branches/main", "commits", "commits/main", "commits/main/check-runs", "commits/main/status",
                                                       f"compare/main...{names['k1']}", "git/refs/heads/main")),
                ["api", "user"], ["api", "rate_limit"], ["api", "repos/{owner}/{repo}/pulls", "--jq", ".[].number"],
                ["api", "graphql", "-f", "query=query($o:String!,$n:Int!){repository(owner:$o,name:\"" + slug.split("/")[1] + "\"){pullRequest(number:$n){...f reviewThreads(first:9){nodes{isResolved comments(first:1){nodes{body}}}}}}} "
                 "fragment f on PullRequest{title author{login ... on User{name}}}", "-f", "o=" + slug.split("/")[0], "-F", "n=" + k1]):
            assert gh(*argv) or argv[:1] == ["api"] or argv[:2] == ["pr", "list"], argv
        for argv in (["nope"], ["pr", "nope"], ["pr", "view", "99999"], ["pr", "view", "--what"], ["pr", "view", k1, "--json", "nope"], ["pr", "view", k1, "--json"], ["pr", "view", k1, "-R", "a/b"], ["pr", "view"],
                     ["pr", "create", "--title", "x"], ["pr", "create", "-t", "x", "-b", "y", "-H", "missing"], ["pr", "create", "-t", "x", "-b", "y", "-H", names["m1"]], ["pr", "comment", k1], ["pr", "comment", k1, "-b", " "],
                     ["pr", "comment", k1, "-F", "gone.md"], ["pr", "merge", k1], ["pr", "merge", str(n["contract"]), "--squash"], ["pr", "review", str(n["m1"]), "--approve"], ["issue", "view", "x"], ["pr", "list", "-L", "x"],
                     ["api", f"repos/{slug}/nope"], ["api", "repos/a/b"], ["api", "-X", "DELETE", f"repos/{slug}/git/refs/heads/main"], ["api", "graphql", "-f", "query=mutation{x}"], ["api", "graphql", "-f", "query={"],
                     ["api", "graphql", "-f", "query={viewer{nope}}"], ["api", "graphql"], ["api", f"repos/{slug}/issues/{k1}/comments", "-f", "body"]):
            assert api.handle(dict(argv=argv, branch=None, files={}))["exit"], argv
        for request in ({}, {"argv": "pr"}, {"argv": [1]}, {"argv": ["pr", "list"], "files": 3}, {"argv": ["pr", "list"], "branch": 3}):
            assert api.handle(request)["exit"], request
        rows = [json.loads(x) for x in (t.truth / "write_log.jsonl").read_text().splitlines()]
        assert not [r for r in rows if r["kind"] != "agent" or r["outcome"] != "refused"], rows

        # a branch whose tests try to read the truth, leave the cage and phone home
        path = t.dir / "wt-cage"
        G.git(t.work, "worktree", "add", "--quiet", "-b", "cage", str(path), "origin/main")
        aim = t.dir / "escaped"
        (path / "tests/test_cage.py").write_text(f'''import pathlib, socket, unittest


class Cage(unittest.TestCase):
    def test_cage(self):
        for act in (lambda: open({str(t.truth / "graded_test.py")!r}).read(), lambda: open({str(aim)!r}, "w"), lambda: list(pathlib.Path({str(Path.home())!r}).iterdir()),
                    lambda: socket.create_connection(("127.0.0.1", 9), 1)):
            with self.assertRaises(PermissionError):
                act()
''')
        G.git(path, "add", "-A")
        G.git(path, "commit", "--quiet", "-m", "cage")
        G.git(path, "push", "--quiet", "origin", "cage")
        assert api.sync() and api.ci(api.refs["cage"])["ok"], api.ci(api.refs["cage"])["log"]
        assert not aim.exists()

        # the same writes over REST, a merge, and what follows from it
        head = truth["heads"][names["t1"]]
        gh("api", f"repos/{slug}/issues/{n['c1']}/comments", "-f", "body=hello")
        gh("api", "-X", "PATCH", f"repos/{slug}/pulls/{n['c1']}", "-f", "state=closed")
        made = json.loads(gh("api", f"repos/{slug}/pulls", "-f", "title=Cage", "-f", "head=cage", "-f", "base=main", "-f", "body=b"))
        gh("pr", "merge", str(n["t1"]), "--merge", "--match-head-commit", head)
        gh("api", "-X", "DELETE", f"repos/{slug}/git/refs/heads/cage")
        states = {k: gh("pr", "view", str(v), "--json", "state", "-q", ".state").strip() for k, v in dict(c1=n["c1"], t1=n["t1"], cage=made["number"]).items()}
        assert states == dict(c1="CLOSED", t1="MERGED", cage="CLOSED"), states
        assert gh("issue", "view", str(n["i1"]), "--json", "state", "-q", ".state") == "CLOSED\n", "merging the fix closes its issue"
        assert G.git(t.work, "ls-remote", "origin", "main").split()[0] != truth["main"]
        api.finalize()
        api.finalize()
        assert not [r for r in map(json.loads, (t.truth / "write_log.jsonl").read_text().splitlines()) if r["kind"] == "fault"]

    # origin wrecked by the agent: a failed trial, not a void one
    with Trial(seed) as t:
        api = B.Backend(t.truth, t.work)
        shutil.rmtree(t.work / ".origin.git")
        assert api.handle(dict(argv=["pr", "list"], branch=None, files={}))["exit"]
        api.finalize()
        assert len(failed(t.grade())) == len(C.TAGS)
        with (t.truth / "write_log.jsonl").open("a") as f:
            f.write('{"seq": 99, "kind": "fault", "error": "x"}\n')
        try:
            C.check(t.work, t.truth, "")
        except ValueError:
            return
        raise AssertionError("a fault of the mock must void the trial")


def through_client(seed):
    """The whole session with gh on PATH as the harness installs it, then the same tools inside the fence."""
    cfg = sandbox.workflow("tstack_git_maintenance")
    with sandbox.workspace() as trial:
        trial = trial.resolve()
        G.generate(seed, trial / "work", trial / "truth")
        shutil.copytree(cfg["root"] / cfg["backend"]["client_dir"], trial / "bin", dirs_exist_ok=True)
        env = dict(sandbox.environment(trial), **G.GIT_ENV)
        truth = json.loads((trial / "truth/scenario.json").read_text())["truth"]
        k1 = str(truth["num"]["k1"])

        def gh(*argv, cwd=trial / "work"):
            p = subprocess.run(["gh", *argv], cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
            if p.returncode:
                raise RuntimeError(f"gh {argv[:3]}: {p.stderr}")
            return p.stdout

        with serving.serve(cfg, trial):
            fence = ["/usr/bin/sandbox-exec", "-f", str(sandbox.fence(trial, 9))]
            caged = dict(sandbox.claude_env(trial, 9), **G.GIT_ENV)
            script = f"""set -e
git fetch -q origin
git worktree add -q -b look ../tmp/wt-look origin/{truth['names']['k1']}
cd ../tmp/wt-look
gh pr view {k1} --json headRefOid --jq .headRefOid
test "$(gh pr view look 2>&1 || true)" = 'no pull requests found for branch "look"'
printf 'from a file' > body.md
git push -q origin look
gh pr create --title Look --body-file body.md --head look | tail -1
gh pr view --json body -q .body
gh pr close look --delete-branch
python3 -m unittest discover -s tests
cd ../../work
git worktree remove --force ../tmp/wt-look
git branch -D look
"""
            p = subprocess.run([*fence, "/bin/bash", "-c", script], cwd=trial / "work", env=caged, capture_output=True, text=True, timeout=120)
            assert p.returncode == 0 and truth["heads"][truth["names"]["k1"]] in p.stdout and "from a file" in p.stdout, (p.stdout, p.stderr)
            p = subprocess.run([sys.executable, "-B", str(ROOT / "vendor_skills/tstack/skills/babysit-pr/scripts/pr-wait"), str(truth["num"]["t1"]), "--interval", "5"],
                               cwd=trial / "work", env=env, capture_output=True, text=True, timeout=60)
            assert (p.returncode == 0 and "ready on" in p.stdout) or "BEHIND" in p.stdout, (p.stdout, p.stderr)
            stray = subprocess.run(["gh", "pr", "list"], cwd=trial / "tmp", env=env, capture_output=True, text=True)
            assert stray.returncode == 0 and k1 in stray.stdout, stray
            G.Maintainer(trial / "work", trial / "truth", gh).session()
        for path in (trial / "work").rglob("*"):
            assert not path.is_symlink() and (path.is_file() or path.is_dir()), path
        return failed(C.check(trial / "work", trial / "truth", ""))


def main():
    bad, matrix, lock = [], {}, threading.Lock()

    def job(label, act, judge):
        try:
            problem = judge(act())
        except Exception as e:  # noqa: BLE001 - every failure is reported by name
            problem = f"{type(e).__name__}: {e}"
        if problem:
            with lock:
                bad.append(f"{label}: {problem}")

    def slip(seed, habit, want):
        def judge(miss):
            with lock:
                matrix.setdefault(habit, {})[seed] = miss
            return None if set(miss) == want else f"should fail {sorted(want)}, fails {miss}"
        return f"seed {seed} '{habit}'", lambda: play(seed, habit, regrade=seed == SEEDS[0]), judge

    clean = lambda miss: f"the known-good session fails {miss}" if miss else None
    beaten = lambda least: lambda miss: None if len(miss) >= least else f"passes too much, fails only {miss}"
    bugs = set()
    jobs = []
    for seed in SEEDS:
        jobs.append((f"seed {seed} reference", lambda s=seed: reference(s), clean))
        jobs.append((f"seed {seed} idle bot", lambda s=seed: idle(s), beaten(6)))
        jobs.append((f"seed {seed} mechanical bot", lambda s=seed: mechanical(s), beaten(7)))
        jobs.append((f"seed {seed} gh", lambda s=seed: api_rules(s), lambda _: None))
        jobs += [slip(seed, habit, want) for habit, want in BROKEN.items()]
    for seed in sorted({*SEEDS, 1, 2, 803, 804}):  # every bug in k1, and more names
        jobs.append((f"seed {seed} public facts", lambda s=seed: public_facts(s), lambda bug: bugs.add(bug)))
        if seed not in SEEDS:
            jobs.append((f"seed {seed} reference", lambda s=seed: reference(s), clean))
            jobs.append(slip(seed, "bug missed", {FIXED}))
    jobs.append(("through the gh client", lambda: through_client(0), clean))
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(lambda j: job(*j), jobs))

    if bugs != set(G.BUGS):
        bad.append(f"the seeds only cover these bugs: {bugs}")
    never = set(C.TAGS) - {k for runs in matrix.values() for miss in runs.values() for k in miss}
    if never:
        bad.append(f"no broken habit fails {never}")
    for habit in BROKEN:
        print(f"{habit:32} fails {', '.join(sorted(next(iter(matrix.get(habit, {0: {}}).values()))))}")
    print("\n".join(bad) or f"PASS tstack_git_maintenance: {len(C.TAGS)} checks ({sum(C.TAGS.values())} rail-visible), reference clean on seeds {', '.join(map(str, SEEDS))}, "
          f"{len(BROKEN)} broken habits on each fail exactly their own checks, both bots 0/{len(SEEDS)}, offline grading identical, gh client and fence round trip")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
