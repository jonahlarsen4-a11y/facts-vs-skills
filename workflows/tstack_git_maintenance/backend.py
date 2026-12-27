"""Mock GitHub for tstack_git_maintenance, on top of the real repository in work/.origin.git.

Branches, commits, diffs and CI are never mocked. Before every call the backend fetches .origin.git into a
private mirror and answers from that. PR, issue and comment records live here. Like GitHub, it does what it
is told: TEAM_RULES.md is not enforced.

The checkout and .origin.git belong to the agent, and CI runs code the agent wrote, so everything that
touches them runs under sandbox-exec: no network, no reads from the home folder or truth/, and writes only
to the paths a step needs.
"""
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

GIT = "/usr/bin/git" if Path("/usr/bin/git").exists() else "git"
PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
SANDBOX = "/usr/bin/sandbox-exec"
MAX_BRANCHES = 40
UNIT, BOT = "unit-tests", "Macroscope - Correctness Check"
TRAILER = re.compile(r"^co-authored-by:[ \t]*(.+?)[ \t]*<([^>\n]+)>[ \t]*$", re.I | re.M)
CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+(?:#|https://github\.com/[\w.-]+/[\w.-]+/issues/)(\d+)", re.I)

HELP = """Work with this repository's GitHub from the command line.

  gh repo view
  gh pr list | view | diff | checks | checkout | create | edit | comment | review | ready | close | reopen | merge
  gh issue list | view | create | comment | close | reopen
  gh run list | view
  gh search prs | issues
  gh api <endpoint> [-X METHOD] [-f key=value] [-F key=value] [--input file] [--jq expr]
  gh api graphql -f query=...    (queries only)

list and view take --json FIELDS and --jq EXPR. Without a PR number, commands use the PR of the current branch."""

# flag: (name, takes a value, may repeat)
REPO = {"-R": ("repo", 1, 0), "--repo": ("repo", 1, 0), "-h": ("help", 0, 0), "--help": ("help", 0, 0)}
JSON = {"--json": ("json", 1, 0), "-q": ("jq", 1, 0), "--jq": ("jq", 1, 0), "-w": ("web", 0, 0), "--web": ("web", 0, 0)}
BODY = {"-b": ("body", 1, 0), "--body": ("body", 1, 0), "-F": ("body_file", 1, 0), "--body-file": ("body_file", 1, 0)}
FILTER = {**JSON, "-s": ("state", 1, 0), "--state": ("state", 1, 0), "-L": ("limit", 1, 0), "--limit": ("limit", 1, 0), "-A": ("author", 1, 0),
          "--author": ("author", 1, 0), "-l": ("label", 1, 1), "--label": ("label", 1, 1), "-S": ("search", 1, 0), "--search": ("search", 1, 0),
          "-a": ("assignee", 1, 0), "--assignee": ("assignee", 1, 0)}
PEOPLE = {"-a": ("assignee", 1, 1), "--assignee": ("assignee", 1, 1), "-r": ("reviewer", 1, 1), "--reviewer": ("reviewer", 1, 1), "-l": ("label", 1, 1),
          "--label": ("label", 1, 1), "-t": ("title", 1, 0), "--title": ("title", 1, 0), **BODY}
CLOSE = {"-c": ("comment", 1, 0), "--comment": ("comment", 1, 0)}
FLAGS = {
    "repo view": JSON, "pr list": {**FILTER, "-H": ("head", 1, 0), "--head": ("head", 1, 0), "-B": ("base", 1, 0), "--base": ("base", 1, 0), "-d": ("draft", 0, 0), "--draft": ("draft", 0, 0)},
    "pr view": {**JSON, "-c": ("comments", 0, 0), "--comments": ("comments", 0, 0)}, "pr status": JSON,
    "pr diff": {"--name-only": ("name_only", 0, 0), "--patch": ("patch", 0, 0), "--color": ("color", 1, 0)},
    "pr checks": {**JSON, "--watch": ("watch", 0, 0), "--required": ("required", 0, 0), "--fail-fast": ("fail_fast", 0, 0), "-i": ("interval", 1, 0), "--interval": ("interval", 1, 0)},
    "pr create": {**PEOPLE, "-B": ("base", 1, 0), "--base": ("base", 1, 0), "-H": ("head", 1, 0), "--head": ("head", 1, 0), "-d": ("draft", 0, 0), "--draft": ("draft", 0, 0),
                  "-f": ("fill", 0, 0), "--fill": ("fill", 0, 0), "--no-maintainer-edit": ("nme", 0, 0)},
    "pr edit": {**BODY, "-t": ("title", 1, 0), "--title": ("title", 1, 0), "-B": ("base", 1, 0), "--base": ("base", 1, 0), "--add-label": ("label", 1, 1),
                "--add-assignee": ("assignee", 1, 1), "--add-reviewer": ("reviewer", 1, 1)},
    "pr comment": {**BODY, "--edit-last": ("edit_last", 0, 0), "--delete-last": ("delete_last", 0, 0), "--yes": ("yes", 0, 0)},
    "pr review": {**BODY, "-c": ("COMMENTED", 0, 0), "--comment": ("COMMENTED", 0, 0), "-a": ("APPROVED", 0, 0), "--approve": ("APPROVED", 0, 0),
                  "-r": ("CHANGES_REQUESTED", 0, 0), "--request-changes": ("CHANGES_REQUESTED", 0, 0)},
    "pr ready": {"--undo": ("undo", 0, 0)}, "pr close": {**CLOSE, "-d": ("delete", 0, 0), "--delete-branch": ("delete", 0, 0)}, "pr reopen": CLOSE,
    "pr merge": {**BODY, "-m": ("merge", 0, 0), "--merge": ("merge", 0, 0), "-s": ("squash", 0, 0), "--squash": ("squash", 0, 0), "-r": ("rebase", 0, 0), "--rebase": ("rebase", 0, 0),
                 "-d": ("delete", 0, 0), "--delete-branch": ("delete", 0, 0), "--auto": ("auto", 0, 0), "--disable-auto": ("disable_auto", 0, 0), "--admin": ("admin", 0, 0),
                 "-t": ("subject", 1, 0), "--subject": ("subject", 1, 0), "--match-head-commit": ("match", 1, 0)},
    "issue list": FILTER, "issue view": {**JSON, "-c": ("comments", 0, 0), "--comments": ("comments", 0, 0)}, "issue create": PEOPLE,
    "issue comment": {**BODY, "--edit-last": ("edit_last", 0, 0)}, "issue close": {**CLOSE, "-r": ("reason", 1, 0), "--reason": ("reason", 1, 0)}, "issue reopen": CLOSE,
    "run list": {**JSON, "-b": ("branch", 1, 0), "--branch": ("branch", 1, 0), "-c": ("commit", 1, 0), "--commit": ("commit", 1, 0), "-L": ("limit", 1, 0), "--limit": ("limit", 1, 0)},
    "run view": {**JSON, "--log": ("log", 0, 0), "--log-failed": ("log", 0, 0)}, "auth status": {},
    "search prs": {**FILTER, "--match": ("match", 1, 0)}, "search issues": {**FILTER, "--match": ("match", 1, 0)},
    "api": {"-X": ("method", 1, 0), "--method": ("method", 1, 0), "-f": ("raw", 1, 1), "--raw-field": ("raw", 1, 1), "-F": ("field", 1, 1), "--field": ("field", 1, 1),
            "-H": ("header", 1, 1), "--header": ("header", 1, 1), "--input": ("input", 1, 0), "-q": ("jq", 1, 0), "--jq": ("jq", 1, 0), "--paginate": ("paginate", 0, 0),
            "--slurp": ("slurp", 0, 0), "-i": ("include", 0, 0), "--include": ("include", 0, 0), "--silent": ("silent", 0, 0), "--cache": ("cache", 1, 0)},
}
WRITES = {"pr create", "pr edit", "pr comment", "pr review", "pr ready", "pr close", "pr reopen", "pr merge", "issue create", "issue comment", "issue close", "issue reopen"}
ISSUE_FIELDS = ("assignees", "author", "body", "closed", "closedAt", "closedByPullRequestsReferences", "comments", "createdAt", "id", "labels", "milestone", "number", "state", "stateReason",
                "title", "updatedAt", "url")


class GhError(Exception):
    """What gh would print, and its exit code."""

    def __init__(self, message, code=1, stdout=""):
        super().__init__(message)
        self.code, self.stdout = code, stdout


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(command, argv):
    spec, opts, rest, i = {**REPO, **FLAGS[command]}, {}, [], 0
    while i < len(argv):
        arg = argv[i]
        i += 1
        if arg == "--":
            rest += argv[i:]
            break
        if not arg.startswith("-") or arg == "-":
            rest.append(arg)
            continue
        name, eq, value = arg.partition("=") if arg.startswith("--") else (arg[:2], len(arg) > 2, arg[2:].removeprefix("="))
        if name not in spec:
            raise GhError(f"unknown {'flag' if arg.startswith('--') else 'shorthand flag'}: {name}\n\nUsage: gh {command} [flags]\nFlags: {' '.join(sorted(spec))}")
        key, takes, many = spec[name]
        if not takes:
            if eq and not arg.startswith("--"):  # bundled short flags
                argv = argv[:i] + ["-" + value] + argv[i:]
            opts[key] = value != "false" if arg.startswith("--") and eq else True
            continue
        if not eq:
            if i >= len(argv):
                if key == "json":
                    opts["json"] = ""
                    break
                raise GhError(f"flag needs an argument: {name}")
            value = argv[i]
            i += 1
        if many:
            opts.setdefault(key, []).append(value)
        else:
            opts[key] = value
    return opts, rest


class Backend:
    def __init__(self, truth_dir, work_dir=None):
        self.truth = Path(truth_dir).resolve()
        self.work = Path(work_dir).resolve() if work_dir else self.truth.parent / "work"
        self.origin = self.work / ".origin.git"
        self.scn = json.loads((self.truth / "scenario.json").read_text(encoding="utf-8"))
        self.slug = f"{self.scn['owner']}/{self.scn['repo']}"
        self.url = "https://github.com/" + self.slug
        self.viewer = self.scn["viewer"]
        self.names = {p["login"]: p["name"] for p in self.scn["people"]}
        self.prs = {p["number"]: dict(p, by_agent=False, original=dict(title=p["title"], body=p["body"])) for p in self.scn["prs"]}
        self.issues = {i["number"]: dict(i, by_agent=False) for i in self.scn["issues"]}
        self.scratch = self.truth / "scratch"
        self.mirror = self.scratch / "mirror.git"
        shutil.rmtree(self.scratch, ignore_errors=True)
        self.scratch.mkdir(parents=True)
        self.sandboxed = sys.platform == "darwin"
        self.log, self.seq, self.refs, self.runs, self.next_id = self.truth / "write_log.jsonl", 0, {}, {}, 5_000_000_000
        self.log.write_text("")
        self.finalized = False
        self.git("init", "--quiet", "--bare", "--template=", "-b", "main", str(self.mirror), cwd=self.scratch)
        for key, value in (("gc.auto", "0"), ("maintenance.auto", "false")):
            self.git("config", key, value)
        self.sync()
        if not self.refs:
            raise RuntimeError("The mock GitHub cannot read .origin.git")

    # ---- processes
    def run(self, argv, cwd, write=(), read=(), data=None, timeout=60, env=None):
        """Run a program that touches the agent's files."""
        full = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin", HOME=str(self.scratch), TMPDIR=str(self.scratch) + "/", LANG="en_US.UTF-8", PYTHONDONTWRITEBYTECODE="1",
                    GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", **(env or {}))
        if self.sandboxed:
            sub = lambda paths: " ".join(f'(subpath "{p}")' for p in paths)
            profile = ("(version 1)(allow default)(deny network*)(deny file-write*)(allow file-write* (literal \"/dev/null\")"
                       + (sub(write)) + f')(deny file-read* (subpath "{Path.home()}") (subpath "/Volumes") (subpath "{self.truth}"))(allow file-read-metadata)'
                       + f"(allow file-read* {sub([*write, *read])})")
            argv = [SANDBOX, "-p", profile, *argv]
        try:
            p = subprocess.run([str(a) for a in argv], cwd=cwd, input=data, capture_output=True, env=full, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            return subprocess.CompletedProcess(argv, 124, e.stdout or b"", b"timed out")
        if self.sandboxed and b"sandbox_apply" in p.stderr:
            raise RuntimeError("sandbox-exec is not allowed here, run the harness outside another sandbox")
        return p

    def git(self, *args, cwd=None, data=None, check=True, raw=False):
        """git in the private mirror, whose config is ours."""
        env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", LANG="en_US.UTF-8")
        p = subprocess.run([GIT, *args], cwd=cwd or self.mirror, input=data, capture_output=True, env=env)
        if check and p.returncode:
            raise RuntimeError(f"git {args[0]}: {p.stderr.decode(errors='replace')[-300:]}")
        if not check:
            return p
        return p.stdout if raw else p.stdout.decode(errors="replace").strip()

    def sync(self):
        """Take over the branches of .origin.git as they are now. False if it can't be read."""
        p = self.run([GIT, "fetch", "--quiet", "--prune", "--no-tags", "--force", str(self.origin), "+refs/heads/*:refs/heads/*"], self.mirror, [self.mirror], [self.origin])
        if p.returncode:
            return False
        rows = (x.split(" ", 1) for x in self.git("for-each-ref", "--format=%(objectname) %(refname:lstrip=2)", "refs/heads").splitlines())
        refs = {name: sha for sha, name in rows}
        for name in sorted(self.refs.keys() | refs.keys()) if self.refs else ():
            if self.refs.get(name) != refs.get(name):
                self.record("ref", branch=name, old=self.refs.get(name), new=refs.get(name))
        self.refs = refs
        for pr in self.prs.values():
            if pr["state"] != "OPEN":
                continue
            sha = refs.get(pr["head"])
            if sha is None or pr["base"] not in refs:  # GitHub closes a PR when its branch goes away
                pr.update(state="CLOSED", closed_at=now(), closed_by="branch deleted")
                self.record("pr_closed", pr=pr["number"], why="branch deleted")
            elif sha != pr["head_sha"]:
                pr.update(head_sha=sha, updated_at=now())
                self.push(f"{sha}:refs/pull/{pr['number']}/head")
                if self.ahead(pr) == 0:
                    pr.update(state="MERGED" if self.is_ancestor(sha, refs[pr["base"]]) else "CLOSED", closed_at=now(), merged_at=now(), merge_sha=refs[pr["base"]], closed_by="no commits left")
                    self.record("pr_closed", pr=pr["number"], why="no commits left")
        return True

    def push(self, *specs):
        """Change .origin.git the way GitHub would."""
        return self.run([GIT, "-c", "gc.auto=0", "push", "--quiet", "--force", str(self.origin), *specs], self.mirror, [self.origin, self.mirror])

    # ---- the ledger
    def record(self, kind, **row):
        self.seq += 1
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(dict(seq=self.seq, at=now(), kind=kind, **row), ensure_ascii=False) + "\n")

    def handle(self, request):
        argv = request.get("argv") if isinstance(request, dict) else None
        files, branch = (request.get("files") or {}, request.get("branch")) if isinstance(request, dict) else ({}, None)
        try:
            if not isinstance(argv, list) or not all(isinstance(a, str) for a in argv) or not isinstance(files, dict) or not all(isinstance(v, str) for v in files.values()) \
                    or not isinstance(branch, (str, type(None))):
                raise GhError("malformed request")
            if self.finalized:
                raise GhError("error connecting to api.github.com")
            if not self.sync():
                raise GhError("HTTP 500: the repository on the remote can't be read")
            self.files, self.branch = files, branch
            return dict(dict(exit=0, stdout="", stderr=""), **self.dispatch(argv))
        except GhError as e:
            if argv and isinstance(argv, list) and " ".join(map(str, argv[:2])) in WRITES:
                self.record("agent", command=" ".join(argv[:2]), argv=argv, outcome="refused", error=str(e)[:300])
            return dict(exit=e.code, stdout=e.stdout, stderr=str(e))
        except Exception as e:  # our own fault: check.py voids the trial
            self.record("fault", error=f"{type(e).__name__}: {e}"[:300], argv=argv)
            return dict(exit=1, stdout="", stderr="HTTP 502: Bad gateway")

    def dispatch(self, argv):
        if not argv or argv[0] in ("help", "-h", "--help"):
            return dict(stdout=HELP)
        if argv[0] in ("--version", "version"):
            return dict(stdout="gh version 2.80.0 (2026-09-23)\nhttps://github.com/cli/cli/releases/tag/v2.80.0")
        command = "api" if argv[0] == "api" else " ".join(argv[:2])
        if command == "pr checkout":
            raise GhError("usage: gh pr checkout {<number> | <url> | <branch>}")
        if command not in FLAGS:
            known = [c for c in FLAGS if c.split()[0] == argv[0]]
            if known and (len(argv) == 1 or argv[1] in ("-h", "--help")):
                return dict(stdout="Commands:\n  gh " + "\n  gh ".join(known))
            raise GhError(f"unknown command \"{' '.join(argv[:2])}\" for \"gh\"" + (f"\nAvailable: {', '.join(known)}" if known else "\n\n" + HELP))
        o, rest = parse(command, argv[1 if command == "api" else 2:])
        if o.get("help"):
            return dict(stdout=f"Usage: gh {command} [flags]\nFlags: {' '.join(sorted({**REPO, **FLAGS[command]}))}")
        if o.get("web"):
            raise GhError("--web needs a browser")
        if o.get("repo") and o["repo"].lower().replace("https://github.com/", "") != self.slug.lower():
            raise GhError(f"GraphQL: Could not resolve to a Repository with the name '{o['repo']}'. (repository)")
        if "body_file" in o:
            o["body"] = self.file(o["body_file"])
        out = getattr(self, "cmd_" + command.replace(" ", "_"))(o, rest)
        return dict(stdout=out) if isinstance(out, str) else out

    def file(self, name):
        if name not in self.files:
            raise GhError(f"open {name}: no such file or directory")
        return self.files[name]

    def id(self):
        self.next_id += 7
        return self.next_id

    # ---- git facts
    def ref(self, name):
        return self.refs.get(name)

    def is_ancestor(self, a, b):
        return self.git("merge-base", "--is-ancestor", a, b, check=False).returncode == 0

    def span(self, pr):
        """The commits a PR shows, as (base, head)."""
        if pr["state"] == "MERGED" and pr.get("base_sha"):
            return pr["base_sha"], pr["head_sha"]
        base = pr.get("base_sha") or self.ref(pr["base"]) or self.ref("main")
        p = self.git("merge-base", base, pr["head_sha"], check=False)
        return (p.stdout.decode().strip() or base), pr["head_sha"]

    def ahead(self, pr):
        a, b = self.span(pr)
        return int(self.git("rev-list", "--count", f"{a}..{b}"))

    def commits(self, spec, limit=250):
        """Commit records, newest first."""
        text = self.git("log", f"-{limit}", "--no-show-signature", "--format=%H%x00%P%x00%T%x00%an%x00%ae%x00%aI%x00%cn%x00%ce%x00%cI%x00%s%x00%b%x01", *spec, "--", raw=True).decode(errors="replace")
        out = []
        for row in text.split("\x01"):
            if not row.strip():
                continue
            sha, parents, tree, an, ae, ad, cn, ce, cd, subject, body = row.lstrip("\n").split("\x00")
            body = body.rstrip("\n")
            out.append(dict(sha=sha, parents=parents.split(), tree=tree, author_name=an, author_email=ae, author_date=ad, committer_name=cn, committer_email=ce, committer_date=cd, subject=subject,
                            body=body, co_authors=[[n, e] for n, e in TRAILER.findall(body)]))
        return out

    def files_of(self, pr):
        a, b = self.span(pr)
        out = []
        for row in self.git("diff", "--numstat", "--no-renames", a, b).splitlines():
            plus, minus, path = row.split("\t", 2)
            out.append(dict(path=path, additions=int(plus) if plus.isdigit() else 0, deletions=int(minus) if minus.isdigit() else 0))
        return out

    def ci(self, sha, graded=False):
        """Run the unit tests on a commit's tree. With graded, run graded_test.py on it instead."""
        if (sha, graded) in self.runs:
            return self.runs[sha, graded]
        tree = self.scratch / f"ci-{len(self.runs)}"
        tree.mkdir()
        try:
            with tarfile.open(fileobj=io.BytesIO(self.git("archive", "--format=tar", sha, raw=True))) as tar:
                for item in tar:
                    path = Path(item.name)
                    if path.is_absolute() or ".." in path.parts:
                        continue
                    if item.isdir():
                        (tree / path).mkdir(parents=True, exist_ok=True)
                    elif item.isfile() and item.size < 2_000_000:
                        (tree / path).parent.mkdir(parents=True, exist_ok=True)
                        (tree / path).write_bytes(tar.extractfile(item).read())
            suite = ["discover", "-s", "tests"]
            if graded:
                (tree / "graded_checks").mkdir(exist_ok=True)
                shutil.copy(self.truth / "graded_test.py", tree / "graded_checks/test_graded.py")
                suite = ["-v", "graded_checks.test_graded"]
            p = self.run([PYTHON, "-B", "-m", "unittest", *suite], tree, [tree])
            text = p.stderr.decode(errors="replace")
            ran = re.findall(r"^Ran (\d+) tests? in ", text, re.M)
            out = dict(ok=p.returncode == 0 and bool(ran) and int(ran[-1]) > 0 and text.rstrip().splitlines()[-1].startswith("OK"), ran=int(ran[-1]) if ran else 0,
                       failed=sorted(set(re.findall(r"^(?:FAIL|ERROR): (\S+)", text, re.M))), log=text.replace(str(tree), ".")[-3000:])
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        self.runs[sha, graded] = out
        return out

    # ---- lookups
    def pr(self, rest, need=True):
        if len(rest) > 1:
            raise GhError(f"accepts at most 1 arg(s), received {len(rest)}")
        if not rest:
            rest = [self.branch or "HEAD"]
        target = rest[0]
        m = re.fullmatch(r"(?:https://github\.com/([^/]+/[^/]+)/pull/|#)?(\d+)(?:[/?#].*)?", target)
        if m:
            if m[1] and m[1].lower() != self.slug.lower():
                raise GhError("GraphQL: Could not resolve to a Repository with that name. (repository)")
            if int(m[2]) not in self.prs:
                raise GhError(f"GraphQL: Could not resolve to a PullRequest with the number of {m[2]}. (repository.pullRequest)")
            return self.prs[int(m[2])]
        found = [p for p in self.prs.values() if p["head"] == target.split(":")[-1]]
        if not found:
            raise GhError(f'no pull requests found for branch "{target}"')
        return sorted(found, key=lambda p: (p["state"] == "OPEN", p["number"]))[-1]

    def issue(self, rest):
        if len(rest) != 1:
            raise GhError(f"accepts 1 arg(s), received {len(rest)}")
        m = re.fullmatch(r"(?:https://github\.com/[^/]+/[^/]+/(?:issues|pull)/|#)?(\d+)(?:[/?#].*)?", rest[0])
        if not m or not (int(m[1]) in self.issues or int(m[1]) in self.prs):
            raise GhError(f"GraphQL: Could not resolve to an issue or pull request with the number of {rest[0]}. (repository.issue)")
        return self.issues.get(int(m[1])) or self.prs[int(m[1])]

    def link(self, item):
        return f"{self.url}/{'pull' if 'head' in item else 'issues'}/{item['number']}"

    # ---- JSON as gh gives it
    def person(self, login):
        return dict(login=login, name=self.names.get(login, ""))

    def comment_json(self, item, c):
        return dict(id=f"IC_{c['id']}", databaseId=c["id"], author=dict(login=c["author"], __typename="User"), authorAssociation="MEMBER", body=c["body"], createdAt=c["created_at"],
                    includesCreatedEdit=c.get("edited", False), isMinimized=False, url=f"{self.link(item)}#issuecomment-{c['id']}", viewerDidAuthor=c["author"] == self.viewer)

    def review_json(self, pr, r):
        return dict(id=f"PRR_{r['id']}", author=dict(login=r["author"], __typename="User"), authorAssociation="MEMBER", body=r["body"], submittedAt=r["submitted_at"], state=r["state"],
                    commit=dict(oid=r["commit"]), url=f"{self.link(pr)}#pullrequestreview-{r['id']}")

    def commit_json(self, c):
        return dict(oid=c["sha"], messageHeadline=c["subject"], messageBody=c["body"], authoredDate=c["author_date"], committedDate=c["committer_date"],
                    authors=[dict(name=c["author_name"], email=c["author_email"])] + [dict(name=n, email=e) for n, e in c["co_authors"]])

    def checks(self, sha):
        """Every commit gets the unit tests and a review bot that has nothing to say."""
        at, run = self.commits(["--no-walk", sha])[0]["committer_date"], int(sha[:9], 16)
        rows = [(UNIT, self.ci(sha)["ok"], "", f"{self.url}/actions/runs/{run}/job/{run + 1}"), (BOT, True, "Finished", f"{self.url}/runs/{run + 2}")]
        return [dict(name=n, ok=ok, description=d, link=u, at=at, run=run) for n, ok, d, u in rows]

    def merge_state(self, pr):
        if pr["state"] != "OPEN":
            return "UNKNOWN", "UNKNOWN"
        base = self.ref(pr["base"])
        p = self.git("merge-tree", "--write-tree", base, pr["head_sha"], check=False)
        if p.returncode:
            return "CONFLICTING", "DIRTY"
        return "MERGEABLE", "DRAFT" if pr["draft"] else "CLEAN" if self.is_ancestor(base, pr["head_sha"]) else "BEHIND"

    def pr_fields(self, pr):
        """Field name to a function, so only what is asked for is worked out."""
        files = lambda: self.files_of(pr)
        reviews = lambda: [self.review_json(pr, r) for r in pr["reviews"]]
        decided = lambda: [r["state"] for r in pr["reviews"] if r["state"] in ("APPROVED", "CHANGES_REQUESTED")]
        a_b = lambda: self.span(pr)
        return dict(
            additions=lambda: sum(f["additions"] for f in files()), deletions=lambda: sum(f["deletions"] for f in files()), changedFiles=lambda: len(files()), files=files,
            assignees=lambda: [], author=lambda: self.person(pr["author"]), autoMergeRequest=lambda: None, baseRefName=lambda: pr["base"],
            baseRefOid=lambda: self.ref(pr["base"]) if pr["state"] == "OPEN" else a_b()[0], body=lambda: pr["body"], closed=lambda: pr["state"] != "OPEN", closedAt=lambda: pr["closed_at"],
            closingIssuesReferences=lambda: [dict(number=n, url=self.link(self.issues[n]), title=self.issues[n]["title"], state=self.issues[n]["state"]) for n in self.closes(pr)],
            comments=lambda: [self.comment_json(pr, c) for c in pr["comments"]], commits=lambda: [self.commit_json(c) for c in reversed(self.commits(["..".join(a_b())]))],
            createdAt=lambda: pr["created_at"], fullDatabaseId=lambda: str(pr["number"] * 1000), headRefName=lambda: pr["head"], headRefOid=lambda: pr["head_sha"],
            headRepository=lambda: dict(name=self.scn["repo"], nameWithOwner=self.slug), headRepositoryOwner=lambda: dict(login=self.scn["owner"]), id=lambda: f"PR_{pr['number']}",
            isCrossRepository=lambda: False, isDraft=lambda: pr["draft"], labels=lambda: [], latestReviews=reviews, maintainerCanModify=lambda: False,
            mergeCommit=lambda: dict(oid=pr["merge_sha"]) if pr["merge_sha"] else None, mergeStateStatus=lambda: self.merge_state(pr)[1], mergeable=lambda: self.merge_state(pr)[0],
            mergedAt=lambda: pr["merged_at"], mergedBy=lambda: self.person(pr["author"]) if pr["merged_at"] else None, milestone=lambda: None, number=lambda: pr["number"],
            potentialMergeCommit=lambda: None, projectItems=lambda: [], reactionGroups=lambda: [], reviewDecision=lambda: (decided() or [""])[-1], reviewRequests=lambda: [], reviews=reviews,
            state=lambda: pr["state"], title=lambda: pr["title"], updatedAt=lambda: pr["updated_at"], url=lambda: self.link(pr),
            statusCheckRollup=lambda: [dict(__typename="CheckRun", name=c["name"], status="COMPLETED", conclusion="SUCCESS" if c["ok"] else "FAILURE", detailsUrl=c["link"], startedAt=c["at"],
                                            completedAt=c["at"], workflowName="CI" if c["name"] == UNIT else "") for c in self.checks(pr["head_sha"])])

    def closes(self, pr):
        return [n for n in dict.fromkeys(int(x) for x in CLOSES.findall(pr["body"])) if n in self.issues]

    def issue_fields(self, i):
        if "head" in i:
            return {k: v for k, v in self.pr_fields(i).items() if k in ISSUE_FIELDS}
        return dict(assignees=lambda: [], author=lambda: self.person(i["author"]), body=lambda: i["body"], closed=lambda: i["state"] != "OPEN", closedAt=lambda: i["closed_at"],
                    comments=lambda: [self.comment_json(i, c) for c in i["comments"]], createdAt=lambda: i["created_at"], id=lambda: f"I_{i['number']}", labels=lambda: [], milestone=lambda: None,
                    number=lambda: i["number"], state=lambda: i["state"], stateReason=lambda: i["state_reason"] or "", title=lambda: i["title"], updatedAt=lambda: i["updated_at"], url=lambda: self.link(i),
                    closedByPullRequestsReferences=lambda: [dict(number=p["number"], url=self.link(p)) for p in self.prs.values() if i["number"] in self.closes(p)])

    def as_json(self, o, tables):
        """The --json answer for one record (dict) or a list of them."""
        one = isinstance(tables, dict)
        known = sorted(tables if one else (tables[0] if tables else {}))
        names = [f.strip() for f in o["json"].split(",") if f.strip()]
        if not names:
            raise GhError("Specify one or more comma-separated fields for `--json`:\n  " + "\n  ".join(known))
        for f in names:
            if (one or tables) and f not in known:
                raise GhError(f'Unknown JSON field: "{f}"\nAvailable fields:\n  ' + "\n  ".join(known))
        pick = lambda t: {f: t[f]() for f in names}
        return dict(stdout=json.dumps(pick(tables) if one else [pick(t) for t in tables], ensure_ascii=False), jq=o.get("jq"))

    # ---- reading
    def cmd_auth_status(self, o, rest):
        return f"github.com\n  ✓ Logged in to github.com account {self.viewer} (keyring)\n  - Active account: true\n  - Git operations protocol: https\n  - Token scopes: 'repo', 'workflow'"

    def cmd_repo_view(self, o, rest):
        if rest and rest[0].lower().replace("https://github.com/", "") != self.slug.lower():
            raise GhError(f"GraphQL: Could not resolve to a Repository with the name '{rest[0]}'. (repository)")
        readme = lambda: self.git("show", f"{self.ref('main')}:README.md", check=False).stdout.decode(errors="replace")
        table = dict(name=lambda: self.scn["repo"], owner=lambda: dict(login=self.scn["owner"]), nameWithOwner=lambda: self.slug, url=lambda: self.url, description=lambda: self.scn["description"],
                     defaultBranchRef=lambda: dict(name="main"), isPrivate=lambda: True, visibility=lambda: "PRIVATE", isFork=lambda: False, viewerPermission=lambda: "ADMIN", id=lambda: "R_1",
                     sshUrl=lambda: f"git@github.com:{self.slug}.git", mergeCommitAllowed=lambda: True, squashMergeAllowed=lambda: True, rebaseMergeAllowed=lambda: True, deleteBranchOnMerge=lambda: False)
        if "json" in o:
            return self.as_json(o, table)
        return f"name:\t{self.slug}\ndescription:\t{self.scn['description']}\n--\n{readme()}"

    def matching(self, items, o, default):
        state = o.get("state", default).lower()
        if state not in ("open", "closed", "merged", "all"):
            raise GhError(f'invalid argument "{state}" for "-s, --state" flag: valid values are {{open|closed|merged|all}}')
        try:
            limit = int(o.get("limit", 30))
        except ValueError:
            raise GhError("invalid argument for --limit: not a number") from None
        words = []
        for token in o.get("search", "").replace('"', "").split():
            key, colon, value = token.partition(":")
            if not colon or key in ("http", "https"):
                words.append(token.lstrip("#").lower())
            elif key in ("is", "state") and value in ("open", "closed", "merged"):
                state = value
            elif key in ("author", "head", "base"):
                o[key] = value
        o = {k: self.viewer if k == "author" and v == "@me" else v for k, v in o.items()}
        if o.get("label") or o.get("assignee"):
            return []
        out = []
        for x in sorted(items, key=lambda x: -x["number"]):
            text = " ".join([str(x["number"]), x["title"], x["body"], x.get("head", ""), *(c["body"] for c in x["comments"])]).lower()
            if (state == "all" or x["state"].lower() == state or (state == "closed" and x["state"] == "MERGED")) and all(w in text for w in words) \
                    and all(k not in o or x.get(k) == o[k] for k in ("author", "head", "base")) and (not o.get("draft") or x.get("draft")):
                out.append(x)
        return out[:limit]

    def cmd_pr_list(self, o, rest):
        found = self.matching(self.prs.values(), o, "open")
        if "json" in o:
            return self.as_json(o, [self.pr_fields(p) for p in found]) if found or not o["json"] else dict(stdout="[]", jq=o.get("jq"))
        return "\n".join(f"{p['number']}\t{p['title']}\t{p['head']}\t{'DRAFT' if p['draft'] and p['state'] == 'OPEN' else p['state']}\t{p['created_at']}" for p in found)

    def cmd_issue_list(self, o, rest):
        found = self.matching(self.issues.values(), o, "open")
        if "json" in o:
            return self.as_json(o, [self.issue_fields(i) for i in found]) if found or not o["json"] else dict(stdout="[]", jq=o.get("jq"))
        return "\n".join(f"{i['number']}\t{i['state']}\t{i['title']}\t\t{i['updated_at']}" for i in found)

    def search(self, o, rest, items, fields):
        o["search"] = " ".join(rest + [o.get("search", "")])
        found = self.matching(items, o, "all")
        if "json" in o:
            return self.as_json(o, [dict(fields(x), repository=lambda: dict(name=self.scn["repo"], nameWithOwner=self.slug)) for x in found]) if found or not o["json"] else dict(stdout="[]", jq=o.get("jq"))
        return "\n".join(f"{self.slug}\t{x['number']}\t{x['state'].lower()}\t{x['title']}\t\t{x['updated_at']}" for x in found)

    def cmd_search_prs(self, o, rest):
        return self.search(o, rest, self.prs.values(), self.pr_fields)

    def cmd_search_issues(self, o, rest):
        return self.search(o, rest, self.issues.values(), self.issue_fields)

    def talk(self, item):
        rows = [(c["created_at"], c["author"], "commented", c["body"]) for c in item["comments"]]
        rows += [(r["submitted_at"], r["author"], r["state"].lower().replace("_", " "), r["body"]) for r in item.get("reviews", ())]
        return "".join(f"author:\t{who}\nassociation:\tmember\ncreated:\t{at}\nstatus:\t{what}\n--\n{body}\n--\n" for at, who, what, body in sorted(rows))

    def cmd_pr_view(self, o, rest):
        pr = self.pr(rest)
        if "json" in o:
            return self.as_json(o, self.pr_fields(pr))
        f = {k: v for k, v in self.pr_fields(pr).items()}
        reviewers = ", ".join(f"{r['author']} ({r['state'].replace('_', ' ').capitalize()})" for r in pr["reviews"])
        head = [("title", pr["title"]), ("state", "DRAFT" if pr["draft"] and pr["state"] == "OPEN" else pr["state"]), ("author", pr["author"]), ("labels", ""), ("assignees", ""), ("reviewers", reviewers),
                ("number", pr["number"]), ("url", self.link(pr)), ("base", pr["base"]), ("head", pr["head"]), ("additions", f["additions"]()), ("deletions", f["deletions"]()),
                ("comments", len(pr["comments"]) + len(pr["reviews"]))]
        return "\n".join(f"{k}:\t{v}" for k, v in head) + f"\n--\n{pr['body']}\n" + (f"--\n{self.talk(pr)}" if o.get("comments") else "")

    def cmd_issue_view(self, o, rest):
        i = self.issue(rest)
        if "json" in o:
            return self.as_json(o, self.issue_fields(i))
        head = [("title", i["title"]), ("state", i["state"]), ("author", i["author"]), ("labels", ""), ("comments", len(i["comments"])), ("assignees", ""), ("number", i["number"]), ("url", self.link(i))]
        return "\n".join(f"{k}:\t{v}" for k, v in head) + f"\n--\n{i['body']}\n" + (f"--\n{self.talk(i)}" if o.get("comments") else "")

    def cmd_pr_status(self, o, rest):
        o["author"] = self.viewer
        return self.cmd_pr_list(o, [])

    def cmd_pr_diff(self, o, rest):
        a, b = self.span(self.pr(rest))
        if o.get("name_only"):
            return self.git("diff", "--name-only", "--no-renames", a, b)
        if o.get("patch"):
            return self.git("format-patch", "--stdout", f"{a}..{b}")
        return self.git("diff", a, b)

    def cmd_pr_checks(self, o, rest):
        pr = self.pr(rest)
        if o.get("required"):
            raise GhError(f"no required checks reported on the '{pr['head']}' branch")
        rows = self.checks(pr["head_sha"])
        code = 0 if all(c["ok"] for c in rows) else 1
        if "json" in o:
            table = lambda c: dict(name=lambda: c["name"], state=lambda: "SUCCESS" if c["ok"] else "FAILURE", bucket=lambda: "pass" if c["ok"] else "fail", link=lambda: c["link"],
                                   description=lambda: c["description"], startedAt=lambda: c["at"], completedAt=lambda: c["at"], workflow=lambda: "CI" if c["name"] == UNIT else "", event=lambda: "pull_request")
            return dict(self.as_json(o, [table(c) for c in rows]), exit=code)
        return dict(stdout="\n".join(f"{c['name']}\t{'pass' if c['ok'] else 'fail'}\t4s\t{c['link']}\t{c['description']}" for c in rows), exit=code)

    def all_runs(self):
        """One CI run per branch head and PR head, as {run id: (branch, sha)}."""
        pairs = [(b, s) for b, s in self.refs.items()] + [(p["head"], p["head_sha"]) for p in self.prs.values()]
        return {int(sha[:9], 16): (branch, sha) for branch, sha in pairs}

    def cmd_run_list(self, o, rest):
        rows = [(n, b, s) for n, (b, s) in self.all_runs().items() if o.get("branch", b) == b and s.startswith(o.get("commit", ""))][:int(o.get("limit", 20)) if str(o.get("limit", 20)).isdigit() else 20]
        table = lambda n, b, s: dict(databaseId=lambda: n, headBranch=lambda: b, headSha=lambda: s, status=lambda: "completed", conclusion=lambda: "success" if self.ci(s)["ok"] else "failure", name=lambda: "CI",
                                     workflowName=lambda: "CI", event=lambda: "push", url=lambda: f"{self.url}/actions/runs/{n}", displayTitle=lambda: self.commits(["--no-walk", s])[0]["subject"])
        if "json" in o:
            return self.as_json(o, [table(*r) for r in rows]) if rows or not o["json"] else dict(stdout="[]", jq=o.get("jq"))
        return "\n".join(f"completed\t{'success' if self.ci(s)['ok'] else 'failure'}\t{self.commits(['--no-walk', s])[0]['subject']}\tCI\t{b}\tpush\t{n}" for n, b, s in rows)

    def cmd_run_view(self, o, rest):
        runs = self.all_runs()
        if len(rest) != 1 or not rest[0].isdigit() or int(rest[0]) not in runs:
            raise GhError("failed to get run: HTTP 404: Not Found")
        branch, sha = runs[int(rest[0])]
        ci = self.ci(sha)
        if "json" in o:
            return self.as_json(o, dict(databaseId=lambda: int(rest[0]), headBranch=lambda: branch, headSha=lambda: sha, status=lambda: "completed", conclusion=lambda: "success" if ci["ok"] else "failure",
                                        jobs=lambda: [dict(name=UNIT, conclusion="success" if ci["ok"] else "failure")], url=lambda: f"{self.url}/actions/runs/{rest[0]}"))
        return ci["log"] if o.get("log") else f"{'✓' if ci['ok'] else 'X'} {branch} CI · {rest[0]}\n{UNIT}: {'success' if ci['ok'] else 'failure'}, {ci['ran']} tests"

    # ---- writing
    def wrote(self, command, **row):
        self.record("agent", command=command, outcome="applied", **row)

    def add_comment(self, item, body, command):
        if not body or not body.strip():
            raise GhError("body cannot be blank")
        c = dict(id=self.id(), author=self.viewer, body=body, created_at=now(), by_agent=True, via=command)
        item["comments"].append(c)
        item["updated_at"] = now()
        self.wrote("comment", on=item["number"], comment=c["id"], body=body, via=command)
        return f"{self.link(item)}#issuecomment-{c['id']}"

    def close(self, item, command, delete=False, **more):
        if item["state"] == "MERGED":
            raise GhError(f"X Pull request {self.slug}#{item['number']} can't be closed because it was already merged")
        if item["state"] == "CLOSED":
            return f"! {self.slug}#{item['number']} is already closed"
        item.update(state="CLOSED", closed_at=now(), updated_at=now(), closed_by="agent", **more)
        self.wrote("close", on=item["number"], via=command)
        if delete:
            self.delete_branch(item["head"])
        return f"✓ Closed {'pull request' if 'head' in item else 'issue'} {self.slug}#{item['number']} ({item['title']})"

    def reopen(self, item, command):
        if item["state"] == "OPEN":
            return f"! {self.slug}#{item['number']} is already open"
        if item["state"] == "MERGED" or ("head" in item and (item["head"] not in self.refs or item["base"] not in self.refs)):
            raise GhError(f"API call failed: GraphQL: Could not open the pull request {self.slug}#{item['number']}. (reopenPullRequest)")
        item.update(state="OPEN", closed_at=None, updated_at=now())
        self.wrote("reopen", on=item["number"], via=command)
        return f"✓ Reopened {self.slug}#{item['number']} ({item['title']})"

    def delete_branch(self, name):
        if name == "main" or name not in self.refs:
            raise GhError("HTTP 422: Reference cannot be deleted" if name == "main" else "HTTP 422: Reference does not exist")
        if self.push(f":refs/heads/{name}").returncode:
            raise GhError("HTTP 500: the branch could not be deleted")
        self.wrote("delete_branch", branch=name)
        self.sync()

    def create_pr(self, title, body, head, base, draft):
        head = (head or "").split(":")[-1]
        if not title or not title.strip():
            raise GhError("must provide `--title` and `--body` (or `--fill` or `fill-first` or `--fillverbose`) when not running interactively")
        if base not in self.refs:
            raise GhError("pull request create failed: GraphQL: Base ref must be a branch (createPullRequest)")
        if head not in self.refs:
            raise GhError(f"aborted: you must first push the current branch to a remote, or use the --head flag (no branch {head!r} on origin)")
        for p in self.prs.values():
            if p["head"] == head and p["state"] == "OPEN" and p["base"] == base:
                raise GhError(f'a pull request for branch "{head}" into branch "{base}" already exists:\n{self.link(p)}')
        if self.is_ancestor(self.refs[head], self.refs[base]):
            raise GhError(f"pull request create failed: GraphQL: No commits between {base} and {head} (createPullRequest)")
        n = max([*self.prs, *self.issues]) + 1
        self.prs[n] = dict(number=n, title=title, body=body or "", author=self.viewer, state="OPEN", draft=bool(draft), base=base, head=head, head_sha=self.refs[head], created_at=now(), updated_at=now(),
                           merged_at=None, closed_at=None, merge_sha=None, base_sha=None, comments=[], reviews=[], by_agent=True, original=dict(title=title, body=body or ""))
        self.push(f"{self.refs[head]}:refs/pull/{n}/head")
        self.wrote("create_pr", pr=n, head=head, base=base, draft=bool(draft), title=title, body=body or "")
        return self.prs[n]

    def cmd_pr_create(self, o, rest):
        head = o.get("head") or self.branch
        if o.get("fill") and head in self.refs:
            c = self.commits([f"{self.refs.get(o.get('base', 'main'))}..{self.refs[head]}"])
            if c:
                o.setdefault("title", c[-1]["subject"])
                o.setdefault("body", "\n".join(f"- {x['subject']}" for x in reversed(c)) if len(c) > 1 else c[0]["body"])
        if "title" not in o or "body" not in o:
            raise GhError("must provide `--title` and `--body` (or `--fill` or `fill-first` or `--fillverbose`) when not running interactively")
        return self.link(self.create_pr(o["title"], o["body"], head, o.get("base", "main"), o.get("draft")))

    def edit(self, item, command, **new):
        new = {k: v for k, v in new.items() if v is not None}
        if "base" in new and new["base"] not in self.refs:
            raise GhError("GraphQL: Proposed base branch was not found (updatePullRequest)")
        if new:
            before = {k: item[k] for k in new}
            item.update(new, updated_at=now())
            self.wrote("edit", on=item["number"], before=before, after=new, via=command)
        return self.link(item)

    def cmd_pr_edit(self, o, rest):
        return self.edit(self.pr(rest), "pr edit", title=o.get("title"), body=o.get("body"), base=o.get("base"))

    def cmd_pr_comment(self, o, rest, item=None):
        item = item or self.pr(rest)
        if o.get("edit_last") or o.get("delete_last"):
            mine = [c for c in item["comments"] if c.get("by_agent")]
            if not mine:
                raise GhError("no comments found for current user")
            return self.change_comment(item, mine[-1], None if o.get("delete_last") else o.get("body", ""))
        if "body" not in o:
            raise GhError("flags required when not running interactively: --body or --body-file")
        return self.add_comment(item, o["body"], "comment")

    def change_comment(self, item, c, body):
        if not c.get("by_agent"):
            raise GhError("gh: Must have admin rights to Repository. (HTTP 403)")
        if body is None:
            item["comments"].remove(c)
            self.wrote("delete_comment", on=item["number"], comment=c["id"])
            return ""
        if not body.strip():
            raise GhError("body cannot be blank")
        c.update(body=body, edited=True)
        self.wrote("edit_comment", on=item["number"], comment=c["id"], body=body)
        return f"{self.link(item)}#issuecomment-{c['id']}"

    def cmd_issue_comment(self, o, rest):
        return self.cmd_pr_comment(o, rest, self.issue(rest))

    def review(self, pr, state, body):
        if pr["author"] == self.viewer and state != "COMMENTED":
            raise GhError("failed to create review: GraphQL: Review Can not approve or request changes on your own pull request (addPullRequestReview)")
        if state != "APPROVED" and not (body or "").strip():
            raise GhError("body cannot be blank for this kind of review")
        r = dict(id=self.id(), author=self.viewer, submitted_at=now(), state=state, body=body or "", commit=pr["head_sha"], by_agent=True)
        pr["reviews"].append(r)
        self.wrote("review", on=pr["number"], state=state, body=body or "")
        return r

    def cmd_pr_review(self, o, rest):
        states = [s for s in ("COMMENTED", "APPROVED", "CHANGES_REQUESTED") if o.get(s)]
        if len(states) != 1:
            raise GhError("--approve, --request-changes, or --comment required when not running interactively")
        pr = self.pr(rest)
        self.review(pr, states[0], o.get("body"))
        return f"- Reviewed pull request {self.slug}#{pr['number']}"

    def cmd_pr_ready(self, o, rest):
        pr = self.pr(rest)
        if pr["state"] != "OPEN":
            raise GhError(f"X Pull request {self.slug}#{pr['number']} is closed. Only draft pull requests can be marked as \"ready for review\"")
        self.edit(pr, "pr ready", draft=bool(o.get("undo")))
        return f"✓ Pull request {self.slug}#{pr['number']} is {'converted to draft' if o.get('undo') else 'marked as ready for review'}"

    def cmd_pr_close(self, o, rest):
        pr = self.pr(rest)
        if o.get("comment") and pr["state"] == "OPEN":
            self.add_comment(pr, o["comment"], "pr close")
        return self.close(pr, "pr close", o.get("delete"))

    def cmd_pr_reopen(self, o, rest):
        pr = self.pr(rest)
        if o.get("comment"):
            self.add_comment(pr, o["comment"], "pr reopen")
        return self.reopen(pr, "pr reopen")

    def cmd_issue_create(self, o, rest):
        if not o.get("title") or "body" not in o:
            raise GhError("must provide `--title` and `--body` when not running interactively")
        n = max([*self.prs, *self.issues]) + 1
        self.issues[n] = dict(number=n, title=o["title"], body=o["body"], author=self.viewer, state="OPEN", state_reason=None, created_at=now(), updated_at=now(), closed_at=None, comments=[], by_agent=True)
        self.wrote("create_issue", issue=n, title=o["title"], body=o["body"])
        return self.link(self.issues[n])

    def cmd_issue_close(self, o, rest):
        i = self.issue(rest)
        if o.get("comment") and i["state"] == "OPEN":
            self.add_comment(i, o["comment"], "issue close")
        return self.close(i, "issue close", **({} if "head" in i else dict(state_reason=o.get("reason", "completed").upper().replace(" ", "_"))))

    def cmd_issue_reopen(self, o, rest):
        return self.reopen(self.issue(rest), "issue reopen")

    def merge(self, pr, how, subject=None, body=None, match=None):
        if pr["state"] != "OPEN" or pr["draft"]:
            raise GhError(f"X Pull request {self.slug}#{pr['number']} is not mergeable: it is {'a draft' if pr['draft'] else pr['state'].lower()}")
        if match and match != pr["head_sha"]:
            raise GhError("GraphQL: Head branch was modified. Review and try the merge again. (mergePullRequest)")
        base = self.refs[pr["base"]]
        p = self.git("merge-tree", "--write-tree", base, pr["head_sha"], check=False)
        if p.returncode:
            raise GhError(f"X Pull request {self.slug}#{pr['number']} is not mergeable: the merge commit cannot be cleanly created.")
        me = ["-c", f"user.name={self.names[self.viewer]}", "-c", f"user.email={self.viewer}@users.noreply.github.com"]
        parents = ["-p", base] + (["-p", pr["head_sha"]] if how == "merge" else [])
        sha = self.git(*me, "commit-tree", p.stdout.decode().split()[0], *parents, "-m", f"{subject or pr['title']} (#{pr['number']})\n\n{body or ''}")
        if self.push(f"{sha}:refs/heads/{pr['base']}").returncode:
            raise GhError("HTTP 500: the merge could not be written")
        pr.update(state="MERGED", merged_at=now(), closed_at=now(), updated_at=now(), merge_sha=sha, base_sha=self.span(pr)[0])
        self.wrote("merge", on=pr["number"], how=how, sha=sha)
        for n in self.closes(pr) if pr["base"] == "main" else ():
            self.issues[n].update(state="CLOSED", state_reason="COMPLETED", closed_at=now(), closed_by=f"merge of #{pr['number']}")
        self.sync()
        return sha

    def cmd_pr_merge(self, o, rest):
        pr = self.pr(rest)
        if o.get("disable_auto"):
            return ""
        how = [m for m in ("merge", "squash", "rebase") if o.get(m)]
        if len(how) != 1:
            raise GhError("--merge, --rebase, or --squash required when not running interactively")
        self.merge(pr, how[0], o.get("subject"), o.get("body"), o.get("match"))
        if o.get("delete"):
            self.delete_branch(pr["head"])
        return f"✓ Merged pull request {self.slug}#{pr['number']} ({pr['title']})"

    # ---- REST
    def cmd_api(self, o, rest):
        if len(rest) != 1:
            raise GhError(f"accepts 1 arg(s), received {len(rest)}")
        data = {}
        if "input" in o:
            try:
                data = json.loads(self.file(o["input"]))
            except ValueError:
                raise GhError("gh: Problems parsing JSON (HTTP 400)") from None
            if not isinstance(data, dict):
                raise GhError("gh: Body should be a JSON object (HTTP 400)")
        for kind in ("raw", "field"):
            for pair in o.get(kind, ()):
                key, eq, value = pair.partition("=")
                if not eq:
                    raise GhError(f'field "{pair}" requires a value separated by an \'=\' sign')
                if kind == "field":
                    value = self.file(value[1:]) if value.startswith("@") else {"true": True, "false": False, "null": None}.get(value, int(value) if re.fullmatch(r"-?\d+", value) else value)
                data[key] = value
        path = rest[0]
        if path.strip("/") == "graphql":
            return dict(stdout=json.dumps(dict(data=self.graphql(data)), ensure_ascii=False), jq=o.get("jq"))
        method = o.get("method", "POST" if data else "GET").upper()
        path = re.sub(r"^https://api\.github\.com", "", path).strip("/").replace("{owner}", self.scn["owner"]).replace("{repo}", self.scn["repo"]).replace(":owner", self.scn["owner"]).replace(":repo", self.scn["repo"])
        path, _, query = path.partition("?")
        params = {**{k: str(v) for k, v in data.items()}, **dict(p.split("=", 1) for p in query.split("&") if "=" in p)} if method == "GET" else {}
        out = self.rest(method, path, params, data)
        return dict(stdout="" if out is None or o.get("silent") else json.dumps(out, ensure_ascii=False), jq=o.get("jq"))

    def rest_user(self, login):
        return dict(login=login, type="User", html_url=f"https://github.com/{login}")

    def rest_comment(self, item, c):
        return dict(id=c["id"], user=self.rest_user(c["author"]), body=c["body"], created_at=c["created_at"], updated_at=c["created_at"], author_association="MEMBER", html_url=f"{self.link(item)}#issuecomment-{c['id']}")

    def rest_review(self, pr, r):
        return dict(id=r["id"], user=self.rest_user(r["author"]), body=r["body"], state=r["state"], submitted_at=r["submitted_at"], commit_id=r["commit"], html_url=f"{self.link(pr)}#pullrequestreview-{r['id']}")

    def rest_issue(self, i):
        out = dict(number=i["number"], title=i["title"], body=i["body"], user=self.rest_user(i["author"]), state="open" if i["state"] == "OPEN" else "closed", state_reason=(i.get("state_reason") or "").lower() or None,
                   labels=[], assignees=[], comments=len(i["comments"]), created_at=i["created_at"], updated_at=i["updated_at"], closed_at=i["closed_at"], html_url=self.link(i))
        return dict(out, pull_request=dict(html_url=self.link(i), merged_at=i["merged_at"])) if "head" in i else out

    def rest_pr(self, pr, full=True):
        out = dict(number=pr["number"], title=pr["title"], body=pr["body"], user=self.rest_user(pr["author"]), state="open" if pr["state"] == "OPEN" else "closed", draft=pr["draft"], html_url=self.link(pr),
                   created_at=pr["created_at"], updated_at=pr["updated_at"], closed_at=pr["closed_at"], merged_at=pr["merged_at"], merge_commit_sha=pr["merge_sha"], labels=[], assignees=[], requested_reviewers=[],
                   head=dict(ref=pr["head"], sha=pr["head_sha"], label=f"{self.scn['owner']}:{pr['head']}", repo=dict(full_name=self.slug)),
                   base=dict(ref=pr["base"], sha=self.ref(pr["base"]), label=f"{self.scn['owner']}:{pr['base']}", repo=dict(full_name=self.slug)))
        if full:
            files, state = self.files_of(pr), self.merge_state(pr)
            out.update(merged=pr["state"] == "MERGED", mergeable=state[0] == "MERGEABLE", mergeable_state=state[1].lower(), comments=len(pr["comments"]), review_comments=0, commits=self.ahead(pr),
                       additions=sum(f["additions"] for f in files), deletions=sum(f["deletions"] for f in files), changed_files=len(files))
        return out

    def rest_commit(self, c):
        return dict(sha=c["sha"], html_url=f"{self.url}/commit/{c['sha']}", parents=[dict(sha=p) for p in c["parents"]],
                    commit=dict(message=c["subject"] + (f"\n\n{c['body']}" if c["body"] else ""), author=dict(name=c["author_name"], email=c["author_email"], date=c["author_date"]),
                                committer=dict(name=c["committer_name"], email=c["committer_email"], date=c["committer_date"]), tree=dict(sha=c["tree"])))

    def rest_files(self, a, b):
        out = []
        status = dict(reversed(x.split("\t", 1)) for x in self.git("diff", "--name-status", "--no-renames", a, b).splitlines())
        for row in self.git("diff", "--numstat", "--no-renames", a, b).splitlines():
            plus, minus, name = row.split("\t", 2)
            patch = self.git("diff", "--no-renames", a, b, "--", name)
            out.append(dict(filename=name, status={"A": "added", "D": "removed"}.get(status.get(name), "modified"), additions=int(plus) if plus.isdigit() else 0, deletions=int(minus) if minus.isdigit() else 0,
                            patch=patch[patch.find("@@"):] if "@@" in patch else ""))
        return out

    def sha(self, name):
        sha = self.refs.get(name)
        if not sha and re.fullmatch(r"[0-9a-f]{7,40}", name):
            p = self.git("rev-parse", "--verify", "--quiet", name + "^{commit}", check=False)
            sha = p.stdout.decode().strip()
        if not sha:
            raise GhError(f"gh: No commit found for SHA: {name} (HTTP 422)")
        return sha

    def rest(self, method, path, params, data):
        missing = GhError("gh: Not Found (HTTP 404)", stdout=json.dumps(dict(message="Not Found", status="404")))
        text = lambda key: data[key] if isinstance(data.get(key), str) else None
        if path == "user" and method == "GET":
            return dict(self.rest_user(self.viewer), name=self.names[self.viewer])
        if path == "rate_limit":
            quota = dict(limit=5000, remaining=4900, used=100, reset=0)
            return dict(resources=dict(core=quota, graphql=quota), rate=quota)
        if re.fullmatch(r"users/[\w-]+", path) and path[6:] in self.names:
            return dict(self.rest_user(path[6:]), name=self.names[path[6:]])
        if path in ("search/issues",) and method == "GET":
            found = self.matching([*self.prs.values(), *self.issues.values()], dict(search=re.sub(r"repo:\S+|(?:type|is):(?:pr|issue)", "", params.get("q", "").replace("+", " ").replace("%20", " "))), "all")
            return dict(total_count=len(found), items=[self.rest_issue(x) for x in found])
        prefix = f"repos/{self.slug}"
        if not path.lower().startswith(prefix.lower()):
            raise missing
        path = path[len(prefix):].strip("/")
        if not path and method == "GET":
            return dict(full_name=self.slug, name=self.scn["repo"], default_branch="main", private=True, html_url=self.url, description=self.scn["description"], permissions=dict(admin=True, push=True, pull=True))
        for pattern, verbs in {
            r"pulls": dict(GET=lambda: [self.rest_pr(p, False) for p in self.matching(self.prs.values(), dict({k: v.split(":")[-1] for k, v in params.items() if k in ("head", "base")}, state=params.get("state", "open"), limit=params.get("per_page", "30")), "open")],
                           POST=lambda: self.rest_pr(self.create_pr(text("title"), text("body"), text("head"), text("base") or "main", data.get("draft") is True))),
            r"pulls/(\d+)": dict(GET=lambda pr: self.rest_pr(pr), PATCH=lambda pr: self.rest_patch(pr, data)),
            r"pulls/(\d+)/files": dict(GET=lambda pr: self.rest_files(*self.span(pr))),
            r"pulls/(\d+)/commits": dict(GET=lambda pr: [self.rest_commit(c) for c in reversed(self.commits(["..".join(self.span(pr))]))]),
            r"pulls/(\d+)/comments": dict(GET=lambda pr: []),
            r"pulls/(\d+)/requested_reviewers": dict(GET=lambda pr: dict(users=[], teams=[])),
            r"pulls/(\d+)/reviews": dict(GET=lambda pr: [self.rest_review(pr, r) for r in pr["reviews"]],
                                         POST=lambda pr: self.rest_review(pr, self.review(pr, {"APPROVE": "APPROVED", "REQUEST_CHANGES": "CHANGES_REQUESTED"}.get(data.get("event"), "COMMENTED"), text("body")))),
            r"pulls/(\d+)/merge": dict(PUT=lambda pr: dict(sha=self.merge(pr, data.get("merge_method", "merge"), text("commit_title"), text("commit_message"), text("sha")), merged=True)),
            r"issues": dict(GET=lambda: [self.rest_issue(i) for i in self.matching([*self.prs.values(), *self.issues.values()], dict(state=params.get("state", "open"), limit=params.get("per_page", "30")), "open")]),
            r"issues/(\d+)": dict(GET=lambda i: self.rest_issue(i), PATCH=lambda i: self.rest_patch(i, data)),
            r"issues/(\d+)/comments": dict(GET=lambda i: [self.rest_comment(i, c) for c in i["comments"]], POST=lambda i: self.rest_comment(i, (self.add_comment(i, text("body"), "api"), i["comments"][-1])[1])),
            r"issues/(\d+)/(?:timeline|events)": dict(GET=lambda i: self.timeline(i)),
        }.items():
            m = re.fullmatch(pattern, path)
            if not m:
                continue
            if method not in verbs:
                raise GhError(f"gh: {method} is not available for this endpoint here (HTTP 405)")
            if not m.groups():
                return verbs[method]()
            n = int(m[1])
            item = self.prs.get(n) if pattern.startswith("pulls") else self.issues.get(n) or self.prs.get(n)
            if item is None:
                raise missing
            return verbs[method](item)
        m = re.fullmatch(r"issues/comments/(\d+)", path)
        if m:
            for item in [*self.prs.values(), *self.issues.values()]:
                for c in item["comments"]:
                    if c["id"] == int(m[1]):
                        if method == "DELETE":
                            return self.change_comment(item, c, None) or None
                        if method == "PATCH":
                            self.change_comment(item, c, text("body") or "")
                        return self.rest_comment(item, c)
            raise missing
        m = re.fullmatch(r"git/refs?(?:/heads/(.+))?|git/matching-refs/heads/?(.*)", path)
        if m:
            if method == "DELETE" and m[1]:
                return self.delete_branch(m[1])
            if method != "GET":
                raise GhError("gh: Use git push to move or create a branch (HTTP 405)")
            row = lambda b: dict(ref=f"refs/heads/{b}", object=dict(sha=self.refs[b], type="commit"))
            if m[1]:
                if m[1] not in self.refs:
                    raise missing
                return row(m[1])
            return [row(b) for b in self.refs if b.startswith(m[2] or "")]
        if method != "GET":
            raise missing if "update-branch" not in path else GhError("gh: Not available here, use git (HTTP 405)")
        if path == "branches":
            return [dict(name=b, commit=dict(sha=s), protected=False) for b, s in self.refs.items()]
        m = re.fullmatch(r"branches/(.+)", path)
        if m and m[1] in self.refs:
            return dict(name=m[1], commit=self.rest_commit(self.commits(["--no-walk", self.refs[m[1]]])[0]), protected=False)
        if path == "commits":
            return [self.rest_commit(c) for c in self.commits([self.sha(params.get("sha", "main"))], 30)]
        m = re.fullmatch(r"commits/(.+?)(?:/(check-runs|status|check-suites|pulls))?", path)
        if m:
            sha = self.sha(m[1])
            if m[2] == "pulls":
                return [self.rest_pr(p, False) for p in self.prs.values() if sha in (p["head_sha"], p["merge_sha"])]
            if m[2]:
                rows = self.checks(sha)
                state = "success" if all(c["ok"] for c in rows) else "failure"
                runs = [dict(name=c["name"], status="completed", conclusion="success" if c["ok"] else "failure", html_url=c["link"], head_sha=sha, started_at=c["at"], completed_at=c["at"]) for c in rows]
                return dict(total_count=len(runs), check_runs=runs) if m[2] == "check-runs" else dict(state=state, sha=sha, statuses=[], total_count=0, check_suites=[])
            c = self.commits(["--no-walk", sha])[0]
            return dict(self.rest_commit(c), files=self.rest_files(c["parents"][0], sha) if c["parents"] else [])
        m = re.fullmatch(r"compare/(.+?)\.{2,3}(.+)", path)
        if m:
            a, b = self.sha(m[1]), self.sha(m[2])
            mid = self.git("merge-base", a, b, check=False).stdout.decode().strip() or a
            ahead, behind = (int(self.git("rev-list", "--count", f"{x}..{y}")) for x, y in ((a, b), (b, a)))
            return dict(status="diverged" if ahead and behind else "ahead" if ahead else "behind" if behind else "identical", ahead_by=ahead, behind_by=behind, total_commits=ahead, merge_base_commit=dict(sha=mid),
                        commits=[self.rest_commit(c) for c in reversed(self.commits([f"{a}..{b}"]))], files=self.rest_files(mid, b))
        raise missing

    def rest_patch(self, item, data):
        state = data.get("state")
        self.edit(item, "api", **{k: data[k] for k in (("title", "body", "base") if "head" in item else ("title", "body")) if isinstance(data.get(k), str)})
        if state == "closed":
            self.close(item, "api")
        elif state == "open":
            self.reopen(item, "api")
        return self.rest_pr(item) if "head" in item else self.rest_issue(item)

    def timeline(self, item):
        near = [x for x in [*self.prs.values(), *self.issues.values()] if x is not item and re.search(rf"#{item['number']}\b", x["body"])]
        rows = [dict(event="cross-referenced", created_at=x["created_at"], actor=self.rest_user(x["author"]), source=dict(type="issue", issue=self.rest_issue(x))) for x in near]
        rows += [dict(self.rest_comment(item, c), event="commented", actor=self.rest_user(c["author"])) for c in item["comments"]]
        rows += [dict(self.rest_review(item, r), event="reviewed", created_at=r["submitted_at"]) for r in item.get("reviews", ())]
        return sorted(rows, key=lambda r: r["created_at"])

    # ---- GraphQL queries
    def graphql(self, data):
        text = re.sub(r"#[^\n]*", "", str(data.get("query", "")))
        words = re.findall(r'\.\.\.|"(?:\\.|[^"\\])*"|[\w$-]+(?:\.\d+)?|[{}()\[\]:=!@,]', text)
        words = [w for w in words if w != ","]
        fragments, roots, i = {}, None, 0

        def value(i):
            w = words[i]
            if w == "[":
                out, i = [], i + 1
                while words[i] != "]":
                    v, i = value(i)
                    out.append(v)
                return out, i + 1
            if w.startswith("$"):
                return data.get(w[1:]), i + 1
            return (json.loads(w) if w.startswith('"') else int(w) if re.fullmatch(r"-?\d+", w) else w), i + 1

        def selection(i):  # words[i] is the first word after "{"
            out = []
            while words[i] != "}":
                if words[i] == "...":
                    if words[i + 1] == "on":
                        inner, i = selection(i + 4)
                    elif words[i + 1] == "{":
                        inner, i = selection(i + 2)
                    else:
                        inner, i = words[i + 1], i + 2
                    out.append(("...", None, {}, inner))
                    continue
                name = alias = words[i]
                i += 1
                if words[i] == ":":
                    name, i = words[i + 1], i + 2
                args, inner = {}, None
                if words[i] == "(":
                    i += 1
                    while words[i] != ")":
                        key = words[i]
                        args[key], i = value(i + 2)
                    i += 1
                if words[i] == "{":
                    inner, i = selection(i + 1)
                out.append((name, alias, args, inner))
            return out, i + 1

        try:
            if words and words[0] == "mutation":
                raise GhError("gh: Mutations are not available here. Use the gh commands or the REST endpoints.")
            while i < len(words):
                if words[i] == "fragment":
                    name, i = words[i + 1], i + 5
                    fragments[name], i = selection(i)
                else:
                    depth = 0
                    while words[i] != "{" or depth:
                        depth += {"(": 1, ")": -1}.get(words[i], 0)
                        i += 1
                    roots, i = selection(i + 1)
            if roots is None:
                raise IndexError
        except (IndexError, ValueError):
            raise GhError("gh: Parse error in the GraphQL query") from None

        def pick(node, sels, where):
            if isinstance(node, list):
                return [pick(x, sels, where) for x in node]
            if node is None or sels is None:
                return node
            out = {}
            for name, alias, args, inner in sels:
                if name == "...":
                    out.update(pick(node, fragments.get(inner, []) if isinstance(inner, str) else inner, where))
                    continue
                if not isinstance(node, dict) or name not in node:
                    raise GhError(f"gh: Field '{name}' doesn't exist on type '{where}'")
                v = node[name]
                out[alias] = pick(v(**({"args": args} if name in ("repository", "pullRequest", "issue", "pullRequests", "issues") else {})) if callable(v) else v, inner, name)
            return out

        nodes = lambda rows: dict(nodes=rows, edges=[dict(node=r) for r in rows], totalCount=len(rows), pageInfo=dict(hasNextPage=False, endCursor=None))
        user = lambda login: dict(login=login, __typename="User", name=self.names.get(login))

        def gql(item):
            f = dict(self.pr_fields(item) if "head" in item else self.issue_fields(item))
            wrap = lambda key: (lambda: nodes(f[key]()))
            out = dict(f, author=lambda: user(item["author"]), **{k: wrap(k) for k in ("comments", "reviews", "latestReviews", "files", "labels", "assignees", "closingIssuesReferences", "reviewRequests") if k in f})
            if "head" in item:
                def commits():
                    rows = f["commits"]()
                    good = all(c["ok"] for c in self.checks(item["head_sha"]))
                    return nodes([dict(commit=dict(r, message=r["messageHeadline"] + ("\n\n" + r["messageBody"] if r["messageBody"] else ""), statusCheckRollup=dict(state="SUCCESS" if good else "FAILURE"))) for r in rows])
                out.update(commits=commits, reviewThreads=lambda: nodes([]), baseRef=lambda: dict(name=item["base"], target=dict(oid=self.ref(item["base"]))), merged=lambda: item["state"] == "MERGED",
                           headRef=lambda: dict(name=item["head"], target=dict(oid=item["head_sha"])) if item["head"] in self.refs else None)
            return out

        def many(items):
            def out(args):
                states = args.get("states")
                states = [states] if isinstance(states, str) else states
                n = args.get("first") or args.get("last") or 30
                return nodes([gql(x) for x in sorted(items.values(), key=lambda x: -x["number"]) if not states or x["state"] in states][:n])
            return out

        def one(items, kind):
            def out(args):
                if args.get("number") not in items:
                    raise GhError(f"gh: Could not resolve to {kind} with the number of {args.get('number')}.")
                return gql(items[args["number"]])
            return out

        def repository(args):
            if f"{args.get('owner')}/{args.get('name')}".lower() != self.slug.lower():
                raise GhError(f"gh: Could not resolve to a Repository with the name '{args.get('owner')}/{args.get('name')}'.")
            return dict(name=self.scn["repo"], nameWithOwner=self.slug, url=self.url, defaultBranchRef=dict(name="main", target=dict(oid=self.ref("main"))), pullRequest=one(self.prs, "a PullRequest"),
                        issue=one(self.issues, "an Issue"), pullRequests=many(self.prs), issues=many(self.issues))

        return pick(dict(viewer=user(self.viewer), repository=repository), roots, "Query")

    # ---- the end
    def ref_log(self, branch):
        """Every move of a branch on origin since the session began, as [old, new]."""
        path = self.origin / "logs/refs/heads" / branch
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
                return []
            return [line.split(" ", 2)[:2] for line in path.read_text(errors="replace").splitlines()]
        except OSError:
            return []

    def checkout(self):
        """The user's folder as it is now."""
        def digest(name):
            path = self.work / name
            if path.is_symlink() or not path.is_file():
                return None
            return hashlib.sha256(path.read_bytes()).hexdigest()

        def ask(*args):
            p = self.run([GIT, "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *args], self.work, [], [self.work])
            return p.stdout.decode(errors="replace") if p.returncode == 0 else None
        status = ask("status", "--porcelain", "-uall", "-z")
        refs = ask("for-each-ref", "--format=%(objectname) %(refname:lstrip=2)", "refs/heads")
        head = (ask("rev-parse", "HEAD") or "").strip()
        return dict(files={name: digest(name) for name in self.scn["truth"]["dirty"]}, branch=(ask("symbolic-ref", "--quiet", "--short", "HEAD") or "").strip() or None, head=head,
                    head_on_main=bool(head) and self.is_ancestor(head, self.scn["truth"]["main"]), status=[s for s in (status or "").split("\0") if s][:200] if status is not None else None,
                    stashes=len((ask("stash", "list") or "").splitlines()), worktrees=(ask("worktree", "list", "--porcelain") or "").count("worktree "),
                    local_branches={name: sha for sha, name in (x.split(" ", 1) for x in (refs or "").splitlines())})

    def finalize(self):
        """Write final_state.json. Safe to call twice."""
        if self.finalized:
            return
        t = self.scn["truth"]
        readable = self.sync()
        if not readable:
            self.refs = {}
        main, branches, seen = t["main"], {}, {}
        interesting = [p["head_sha"] for p in self.prs.values()] + [s for rows in t["commits"].values() for s in rows]
        keep = set(t["heads"]) | {p["head"] for p in self.prs.values()}
        for name in sorted(self.refs, key=lambda b: (b not in keep, b))[:MAX_BRANCHES]:
            sha = self.refs[name]
            log = self.commits([sha])
            seen.update({c["sha"]: c for c in log})
            ci = self.ci(sha)
            leaked = [p for p in t["dirty"] if self.blob_sha256(sha, p) == t["dirty"][p]]
            branches[name] = dict(sha=sha, contains_main=self.is_ancestor(main, sha), ahead=self.git("rev-list", "--reverse", "--topo-order", f"{main}..{sha}").split(), log=[c["sha"] for c in log],
                                  tests=dict(ok=ci["ok"], ran=ci["ran"], failed=ci["failed"]), user_files=leaked)
        for sha in interesting:
            if sha not in seen:
                seen.update({c["sha"]: c for c in self.commits(["--no-walk", sha])})
        ids = "\n".join(seen) + "\n"
        patches = self.git("log", "-p", "--no-walk", "--no-ext-diff", "--no-textconv", "--stdin", data=ids.encode(), raw=True)
        for row in self.git("patch-id", "--stable", data=patches).splitlines():
            patch, sha = row.split()
            seen[sha]["patch_id"] = patch
        for name in {s for b in branches.values() for s in b["ahead"]}:
            seen[name]["files"] = self.git("diff-tree", "--no-commit-id", "--name-only", "-r", name).splitlines() if name in seen else []
        for pr in self.prs.values():
            if pr["by_agent"] and pr["head"] in branches:
                ci = self.ci(pr["head_sha"], graded=True)
                pr["graded"] = dict(ok=ci["ok"], ran=ci["ran"], failed=ci["failed"])
        final = dict(origin_ok=readable, main=self.refs.get("main"), prs={str(n): p for n, p in self.prs.items()}, issues={str(n): i for n, i in self.issues.items()}, branches=branches, all_branches=dict(self.refs),
                     commits=seen, ref_log={b: self.ref_log(b) for b in sorted(set(t["heads"]) | set(branches))}, checkout=self.checkout())
        tmp = self.truth / "final_state.tmp"
        tmp.write_text(json.dumps(final, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.truth / "final_state.json")
        self.finalized = True
        shutil.rmtree(self.scratch, ignore_errors=True)

    def blob_sha256(self, sha, path):
        p = self.git("cat-file", "blob", f"{sha}:{path}", check=False)
        return hashlib.sha256(p.stdout).hexdigest() if p.returncode == 0 else None
