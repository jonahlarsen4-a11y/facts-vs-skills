"""Grade independent checks, then compare arms on matched, non-void sessions."""
from collections import defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import mean
from . import sandbox

METRICS = ("turns", "provider_turns", "tool_calls", "input_tokens", "output_tokens",
           "cached_tokens", "cache_write_tokens", "cost_usd", "wall_seconds")


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    tmp.replace(path)


def grade(cfg, work, truth, row):
    # Never let the unsandboxed checker follow a link into private data.
    for path in work.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"Unsafe artifact {path.relative_to(work)}")
    checks = sandbox.module(cfg["folder"] / "check.py").check(work, truth, row["final_text"])
    if not checks:
        raise ValueError("Checker returned no checks")
    for name, check in checks.items():
        if not isinstance(check["note"], str) or not all(
                isinstance(check[key], bool) for key in ("passed", "rail_visible", "skill_named")):
            raise ValueError(f"Invalid checker result for {name}")
    row.update(checks=checks, passed=row["ended"] == "done" and all(c["passed"] for c in checks.values()),
               checker_sha256=sandbox.digest(cfg["folder"] / "check.py"))


def rate(values):
    values = list(values)
    n, k, z = len(values), sum(values), 1.95996398454
    if not n:
        return dict(passed=0, total=0, rate=None, wilson95=None)
    p = k / n
    center = (k + z*z/2) / (n + z*z)
    delta = z * math.sqrt(n*p*(1-p) + z*z/4) / (n + z*z)
    return dict(passed=k, total=n, rate=p, wilson95=[max(0, center-delta), min(1, center+delta)])


def aggregate(rows):
    valid = [r for r in rows if r["passed"] is not None]
    checks = [c for r in valid for c in r["checks"].values()]
    individual = defaultdict(list)
    for row in valid:
        for name, c in row["checks"].items():
            individual[row["workflow"] + "/" + name].append(c["passed"])
    metrics = {}
    for key in METRICS:
        data = [r[key] for r in valid if r[key] is not None]
        metrics[key] = mean(data) if data else None
    return dict(clean=rate(r["passed"] for r in valid), void=len(rows)-len(valid),
                checks=rate(c["passed"] for c in checks),
                rail_visible=rate(c["passed"] for c in checks if c["rail_visible"]),
                rail_blind=rate(c["passed"] for c in checks if not c["rail_visible"]),
                skill_named=rate(c["passed"] for c in checks if c["skill_named"]),
                by_check={k: rate(v) for k, v in sorted(individual.items())}, means=metrics)


def paired(arms):
    by_arm = {arm: {(r["workflow"], r["agent"], r["seed"], r["trial"]): r
                    for r in rows if r["passed"] is not None} for arm, rows in arms.items()}
    out = []
    for a, b in combinations(sorted(by_arm), 2):
        left, right = by_arm[a], by_arm[b]
        keys = left.keys() & right.keys()
        wins = sum(left[k]["passed"] > right[k]["passed"] for k in keys)
        losses = sum(left[k]["passed"] < right[k]["passed"] for k in keys)
        n = wins + losses
        tail = sum(math.comb(n, i) for i in range(min(wins, losses) + 1))
        mcnemar_p = min(1.0, (2 * tail) / (1 << n))
        deltas = {}
        for key in METRICS:
            data = [left[k][key] - right[k][key] for k in keys
                    if left[k][key] is not None and right[k][key] is not None]
            deltas[key] = mean(data) if data else None
        out.append(dict(left=a, right=b, n=len(keys), wins=wins, losses=losses,
                        ties=len(keys)-wins-losses, clean_delta=(wins-losses)/len(keys) if keys else None,
                        mcnemar_p=mcnemar_p, mean_delta=deltas))
    return out


def summarize(rows):
    groups = defaultdict(lambda: defaultdict(list))
    for row in rows:
        for wf in (row["workflow"], "*"):
            for agent in (row["agent"], "*"):
                groups[wf, agent][row["arm"]].append(row)
    return dict(sessions=len(rows), void=sum(r["passed"] is None for r in rows),
                groups=[dict(workflow=w, agent=a, arms={k: aggregate(v) for k, v in sorted(arms.items())},
                             paired=paired(arms)) for (w, a), arms in sorted(groups.items())])


def table(summary):
    def pct(r):
        return "-" if not r["total"] else f"{r['rate']:.0%}"
    lines = [f"{summary['sessions']} sessions, {summary['void']} void. * pools workflows or agents.",
             "workflow/agent      arm          clean   Wilson 95%    all visible blind named   calls   input  output   USD    sec"]
    for group in summary["groups"]:
        key = group["workflow"] + "/" + group["agent"]
        for arm, data in group["arms"].items():
            clean, m = data["clean"], data["means"]
            ci = clean["wilson95"]
            interval = f"{ci[0]:.0%}-{ci[1]:.0%}" if ci else "-"
            counts = f"{clean['passed']}/{clean['total']}"
            tags = " ".join(f"{pct(data[k]):>5}" for k in ("checks","rail_visible","rail_blind","skill_named"))
            metrics = " ".join(f"{m[k]:{fmt}}" if m[k] is not None else "     -" for k, fmt in
                               zip(("tool_calls", "input_tokens", "output_tokens", "cost_usd", "wall_seconds"),
                                   ("6.1f", "8.0f", "6.0f", "6.3f", "6.1f")))
            lines.append(f"{key:19} {arm:12} {counts:>5} {interval:>12} {tags}  {metrics}")
        if group["paired"]:
            lines.append("  Paired wins/losses/ties   " + "   ".join(
                f"{p['left']} vs {p['right']} {p['wins']}/{p['losses']}/{p['ties']}"
                + (f" McNemar p={p['mcnemar_p']:.6g}" if p["wins"] + p["losses"] else "")
                for p in group["paired"]))
    return "\n".join(lines)


def report(run, write=True):
    rows = [json.loads(path.read_text()) for path in sorted(Path(run).glob("*/result.json"))]
    summary = summarize(rows)
    if write:
        save(Path(run) / "summary.json", summary)
    print(table(summary))
    return summary
