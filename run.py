#!/usr/bin/env python3
"""Run isolated Facts vs Skills trials, or inspect an existing run offline.

    python3 -B run.py --workflows rewrite --seeds 11,12 --arms vanilla --name calibration
    python3 -B run.py --trials 3 --agents claude,codex --jobs-per-agent 2
    python3 -B run.py --show results/RUN
    python3 -B run.py --regrade results/RUN
"""
import argparse
import concurrent.futures
from contextlib import nullcontext
import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading

sys.dont_write_bytecode = True
from lib import backend, claude_runner, codex_runner, quota, sandbox, schedule, scoring, session

ROOT = sandbox.ROOT
AGENTS = {
    "claude": (sandbox.CLAUDE, claude_runner.MODEL),
    "claude48": (sandbox.CLAUDE, "claude-opus-4-8"),
    "codex": (sandbox.CODEX, codex_runner.MODEL),
}
LOGS = ("stream.jsonl", "stderr.txt", "proxy.jsonl", "probe.stderr")
CALIBRATION = {11, 12, 21, 22, 201, 202, 203, 211, 212, 213}
BACKEND_FILES = ("scenario.json", *backend.EXPORTS)


def provenance(cfg, need_rail=False, need_skill=False):
    folder = cfg["folder"]
    rail = sandbox.rails_source(cfg)
    if need_rail and cfg["rails"]["kind"] == "local_dir":
        executable = rail / cfg["rails"]["executable"]
        if not executable.is_file():
            raise ValueError(f"Missing rail executable {executable}. No scored inputs generated.")
    if cfg["max_concurrency"] < 1 or cfg["max_tool_calls"] < 1 or cfg["timeout_seconds"] <= 0:
        raise ValueError(f"Invalid trial limits in {folder}")
    skill = cfg["skill"]
    source = cfg["root"] / skill["source_dir"]
    extra = {}
    if cfg.get("backend"):
        api = cfg["backend"]
        extra = dict(backend_sha256=sandbox.digest(cfg["root"] / api["module"]),
                     client_sha256=sandbox.digest(cfg["root"] / api["client_dir"]))
    return dict(**extra, prompt_sha256=sandbox.digest(folder / "prompt.txt"),
                checker_sha256=sandbox.digest(folder / "check.py"),
                generator_sha256=sandbox.digest(folder / "generate.py"),
                workflow_sha256=sandbox.digest(folder / "workflow.json"),
                skill_repo=skill["repo"], skill_sha=skill["sha"],
                skill_sha256=sandbox.digest(source) if need_skill or source.exists() else None,
                rails_sha256=sandbox.digest(rail) if need_rail or rail.exists() else None,
                bins={n: sandbox.digest(cfg["root"] / "bin" / n) for n in cfg["base_bins"]})


def manifest(args, workflows, cells):
    providers = {}
    for agent in args.agents:
        exe, model = AGENTS[agent]
        version = subprocess.check_output([exe, "--version"], text=True, timeout=15).strip()
        providers[agent] = dict(path=str(exe), version=version, model=model, effort="high")
    sources = {}
    for name, cfg in workflows.items():
        selected = [c for c in cells if c["workflow"] == name]
        threshold = 601 if cfg.get("backend") else 101
        need_rail = any("rails" in c["arm"] or (c["seed"] >= threshold and c["seed"] not in CALIBRATION)
                        for c in selected)
        need_skill = any(c["arm"] != "vanilla" for c in selected)
        sources[name] = provenance(cfg, need_rail, need_skill)
    return dict(providers=providers, workflows=sources, options=vars(args),
                harness={str(p.relative_to(ROOT)): sandbox.digest(p)
                         for p in [ROOT / "run.py", *sorted((ROOT / "lib").glob("*.py"))]},
                metrics=dict(turns="tool calls plus one final answer", provider_turns="native provider turns",
                             input_tokens="total including cache reads and writes",
                             cost_usd="provider list cost when reported, otherwise null"))


def keep_outputs(cfg, work, kept):
    for name in cfg["keep_artifacts"]:
        for path in work.glob(name):
            target = kept / "work" / path.relative_to(work)
            target.parent.mkdir(parents=True, exist_ok=True)
            if path.is_dir():
                shutil.copytree(path, target)
            else:
                shutil.copy2(path, target)


def trial(cell, cfg, out, keep, gate, lock, hashes):
    agent, arm = cell["agent"], cell["arm"]
    label = f"{cell['workflow']}-{agent}-{cell['trial']:03}-{arm}"
    kept = out / label
    with lock:
        limits = gate.admit()
        if limits is None:
            return
        row = dict(session.empty(), **cell, checks={}, passed=None, rails_sha256=None, ended="broken")
        try:
            kept.mkdir()
            with sandbox.workspace(keep) as t:
                if keep:
                    row["folder"] = str(t)
                try:
                    # An optional source can exist as an empty directory during calibration.
                    # The manifest already validated required executables before scheduling.
                    if provenance(cfg) != hashes:
                        raise ValueError("Workflow sources changed since the manifest was written")
                    sha = sandbox.assemble(cfg, t, agent, arm, cell["seed"])
                    if sha is not None and sha != hashes["rails_sha256"]:
                        raise ValueError("Rail digest changed")
                    row["rails_sha256"] = sha
                    with backend.serve(cfg, t) if cfg.get("backend") else nullcontext():
                        if agent.startswith("claude"):
                            row.update(claude_runner.run(cfg, t, arm, gate.observe, model=AGENTS[agent][1]))
                        else:
                            row.update(codex_runner.run(cfg, t, arm, limits))
                    if row["ended"] in ("done", "timeout", "tool budget exceeded"):
                        scoring.grade(cfg, t / "work", t / "truth", row)
                        keep_outputs(cfg, t / "work", kept)
                finally:
                    if cfg.get("backend"):
                        (kept / "backend").mkdir()
                        for name in BACKEND_FILES:
                            path = t / "truth" / name
                            if path.is_file():
                                shutil.copy2(path, kept / "backend" / name)
                    for name in LOGS:
                        path = t / "control" / name
                        if path.is_file():
                            shutil.copy2(path, kept / name)
        except Exception as exc:
            row.update(ended="broken", passed=None, why=f"{type(exc).__name__}: {exc}"[:600])
        finally:
            gate.finish()
        scoring.save(kept / "result.json", row)
        status = {True: "pass", False: "FAIL", None: "void"}[row["passed"]]
        print(f"{label} {status} {row['ended']} {row.get('why', '')}", flush=True)


def regrade(run):
    """Regenerate the seed and overlay retained outputs and execution history."""
    sources = json.loads((run / "manifest.json").read_text())["workflows"]
    changes = []
    for path in sorted(run.glob("*/result.json")):
        row = json.loads(path.read_text())
        if row["passed"] is None:
            continue
        name = row["workflow"]
        cfg = sandbox.workflow(name, ROOT)
        if sandbox.digest(cfg["folder"] / "generate.py") != sources[name]["generator_sha256"]:
            raise ValueError(f"{name} generator changed. Cannot reproduce the original truth.")
        with sandbox.workspace() as t:
            sandbox.module(cfg["folder"] / "generate.py").generate(row["seed"], t / "work", t / "truth")
            if "backend_sha256" in sources[name]:
                for filename in BACKEND_FILES:
                    shutil.copy2(path.parent / "backend" / filename, t / "truth" / filename)
            work = path.parent / "work"
            if work.exists():
                shutil.copytree(work, t / "work", dirs_exist_ok=True, symlinks=True)
            scoring.grade(cfg, t / "work", t / "truth", row)
            changes.append((path, row))
    for path, row in changes:
        scoring.save(path, row)
    scoring.report(run)


def csv(value):
    parts = [x.strip() for x in value.split(",")]
    if not all(parts) or len(set(parts)) != len(parts):
        raise argparse.ArgumentTypeError("Expected distinct comma-separated values")
    return parts


def arguments():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workflows", type=csv, default="rewrite,reconcile,video")
    p.add_argument("--agents", type=csv, default="claude,codex")
    p.add_argument("--arms", type=csv)
    seeds = p.add_mutually_exclusive_group()
    seeds.add_argument("--seeds", type=csv)
    seeds.add_argument("--trials", type=int, default=3)
    p.add_argument("--jobs-per-agent", type=int, default=1)
    p.add_argument("--stop-at", type=float, default=75)
    p.add_argument("--seed", type=int, default=42, help="randomization seed")
    p.add_argument("--name", default="pilot")
    p.add_argument("--keep", action="store_true", help="keep work, truth and bin outside results")
    offline = p.add_mutually_exclusive_group()
    offline.add_argument("--show", type=Path)
    offline.add_argument("--regrade", type=Path)
    args = p.parse_args()
    if args.show or args.regrade:
        return args
    if set(args.agents) - AGENTS.keys() or not re.fullmatch(r"[\w.-]+", args.name):
        p.error("Invalid agent or run name")
    if args.trials < 1 or args.jobs_per_agent < 1 or not 0 < args.stop_at <= 100:
        p.error("Use positive trial/job counts and a quota threshold in (0,100]")
    if not args.seeds:
        return args
    try:
        args.seeds = list(map(int, args.seeds))
    except ValueError:
        p.error("Expected integer seeds")
    if len(set(args.seeds)) != len(args.seeds) or min(args.seeds) <= 0:
        p.error("Use distinct positive seeds. Seed 0 is reserved for development.")
    if {11, 12}.intersection(args.seeds):
        if not set(args.seeds) <= {11, 12} or args.arms not in (None, ["vanilla"]):
            p.error("Calibration seeds 11 and 12 run separately on vanilla only")
        args.arms = ["vanilla"]
    return args


def main():
    args = arguments()
    if args.show or args.regrade:
        run = args.show or args.regrade
        if not (run / "manifest.json").is_file():
            raise ValueError(f"No manifest in {run}")
        if args.regrade:
            regrade(run)
        else:
            scoring.report(run, write=False)
        return 0
    workflows = {n: sandbox.workflow(n, ROOT) for n in args.workflows}
    stateful = any(cfg.get("backend") for cfg in workflows.values())
    if args.seeds is None:
        first = 601 if stateful else 101
        args.seeds = list(range(first, first + args.trials))
    elif stateful and CALIBRATION.intersection(args.seeds):
        if not set(args.seeds) <= CALIBRATION or args.arms not in (None, ["vanilla"]):
            raise ValueError("Stage 2 calibration seeds run separately on vanilla only")
        args.arms = ["vanilla"]
    cells = schedule.schedule(workflows, args.agents, args.arms, args.seeds, args.seed)
    if not cells or set(args.arms or ()) - {c["arm"] for c in cells}:
        raise ValueError("No compatible workflow for one or more requested arms")
    info = manifest(args, workflows, cells)
    out = ROOT / "results" / (datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f-") + args.name)
    out.mkdir(mode=0o700, parents=True)
    scoring.save(out / "manifest.json", info)
    scoring.save(out / "schedule.json", cells)
    print(f"{len(cells)} trials scheduled in {out}", flush=True)
    locks = {name: threading.BoundedSemaphore(cfg["max_concurrency"]) for name, cfg in workflows.items()}
    shared_claude_gate = quota.Gate("claude", args.stop_at)
    gates = {a: (shared_claude_gate if a.startswith("claude") else quota.Gate(a, args.stop_at)) for a in args.agents}
    pools = {a: concurrent.futures.ThreadPoolExecutor(args.jobs_per_agent) for a in args.agents}
    try:
        jobs = []
        for cell in cells:
            agent, name = cell["agent"], cell["workflow"]
            jobs.append(pools[agent].submit(trial, cell, workflows[name], out, args.keep,
                                            gates[agent], locks[name], info["workflows"][name]))
        for job in concurrent.futures.as_completed(jobs):
            job.result()
    finally:
        for pool in pools.values():
            pool.shutdown(wait=True, cancel_futures=True)
        status = {a: dict(limits=g.limits, reason=g.reason) for a, g in gates.items()}
        scoring.save(out / "quota.json", status)
        print(status)
        summary = scoring.report(out)
    return int(summary["sessions"] != len(cells) or summary["void"] > 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
