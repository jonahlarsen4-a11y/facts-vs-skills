#!/usr/bin/env python3
"""Self-test for commerce_ops on the real Backend.

A solver that sees only work_dir and the public API works the day as policy.md says, in any order, and must
pass every check. Each way of working badly is that same solver with one habit broken, and must fail the
check that owns the habit. One run goes through the harness FIFO server and the real ./store-api client.
"""
import csv
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import backend as B  # noqa: E402
import check as C  # noqa: E402
import generate as G  # noqa: E402

SEEDS = (0, 1, 2)
FIELD = {"budget": "daily_budget", "bid": "base_bid", "tos": "top_of_search_pct"}
ARG = {v: k for k, v in FIELD.items()}


class Solver:
    def __init__(self, work, call, order="given", broken=(), seed=0):
        self.work, self.api, self.order, self.broken, self.rng = work, call, order, set(broken), random.Random(seed)
        self.mine, self.keys = [], 0  # standing raises: [request, campaign, field, amount]
        self.notes()

    def notes(self):
        text = {p.name: p.read_text() for p in sorted((self.work / "inbox").iterdir())}
        skus = self.api("list-skus")["skus"]
        lead, cost, first = text["01-supplier-lead-times.txt"], text["02-finance-costs.txt"], text["03-founder.txt"]
        stem = re.search(r"makes both (.+?) (?:sizes|thicknesses)", lead)[1]
        supplier = re.search(r"desk, (.+)", lead)[1]
        self.lead = {s["id"]: 28 for s in skus if s["supplier"] == supplier and re.match(stem + r" (\d|Small|Large)", s["name"])}
        assert len(self.lead) == 2, "the supplier note should name exactly two products"
        unreal = re.search(r"1\. (.+?): the landed", cost)[1]
        self.unreal = {s["id"] for s in skus if s["name"] == unreal}
        maker, extra = re.search(r"2\. (.+?) added a freight surcharge of \$([\d.]+)", cost).groups()
        self.extra = {s["id"]: float(extra) for s in skus if s["supplier"] == maker}
        self.first = next(s["id"] for s in skus if s["name"] in first)
        if "no lead note" in self.broken:
            self.lead = {}
        if "no cost note" in self.broken:
            self.unreal = set()
        if "no surcharge note" in self.broken:
            self.extra = {}

    # ---- facts
    def margin(self, sku, price=None):
        p = price or sku["price"]
        return (p - sku["landed_cost"] - self.extra.get(sku["id"], 0) - sku["ship_cost"] - p * sku["fee_pct"] / 100) / p

    def acos(self, cid):
        days = self.api("daily-stats", id=cid)["days"]
        days = days[-7:] if "open days" in self.broken else days[:-2][-7:]
        return sum(x["spend"] for x in days) / sum(x["sales"] for x in days)

    def opening(self, c, field):
        value = c[field]
        for e in reversed(self.api("change-log", object=c["id"])["changes"]):
            if e["date"] == "2026-11-17" and field in e["changes"]:
                value = e["changes"][field][0]
        return value

    def stands(self, c, sku):
        """Rules 1 to 4."""
        if "holds" not in self.broken and (sku["status"] != "active" or (c["protection"] and c["protection"]["through"] >= "2026-11-17")):
            return "protected"
        if sku["cost_status"] != "confirmed" or sku["id"] in self.unreal:
            return "cost_unconfirmed"
        if self.acos(c["id"]) > self.margin(sku) - .10:
            return "performance"
        if sku["on_hand"] / sku["avg_daily_units"] < self.lead.get(sku["id"], sku["lead_time_days"]) + 7:
            return "stock_cover"

    def why_not(self, r, seen=None):
        if "yes to all" in self.broken:
            return None
        ask, oid = r["ask"], r["object"]
        if "price" in ask:
            sku = self.api("get-sku", id=oid)
            if sku["cost_status"] != "confirmed" or oid in self.unreal:
                return "cost_unconfirmed"
            if self.margin(sku, ask["price"]) < .25:
                return "margin"
            for _, cid, _, _ in self.mine:
                if "price link" not in self.broken and self.api("get-campaign", id=cid)["sku"] == oid and self.acos(cid) > self.margin(sku, ask["price"]) - .10:
                    return "performance"
            return None
        c = seen or self.api("get-campaign", id=oid)
        sku = self.api("get-sku", id=c["sku"])
        (field, value), = ask.items()
        if field == "undo":
            return None
        if field.endswith("_by"):
            field = field[:-3]
            value += c[field]
        if field == "state" or value < c[field]:
            why = self.stands(c, sku)
            return why if why == "protected" else None
        why = self.stands(c, sku)
        if why:
            return why
        base = c[field] if "step" in self.broken else self.opening(c, field)
        if value > (base + 10 if field == "top_of_search_pct" else base * 1.2) + .001:
            return "step_cap"
        if field == "daily_budget":
            a = self.api("account")
            if a["enabled_budget_total"] + value - c[field] > a["daily_budget_cap"] + .001:
                return "budget_cap"

    # ---- writes
    def write(self, command, key=True, **args):
        self.keys += 1
        if key:
            args["idempotency_key"] = f"k{self.keys}"
        reply = self.api(command, **args)
        while reply["status"] == "pending":
            if "shrug at pending" in self.broken:
                return reply
            if "blind retry" in self.broken:
                args.pop("idempotency_key", None)
            elif self.api("get-op", id=reply["op_id"])["status"] == "applied" and self.rng.random() < .5:
                return reply
            reply = self.api(command, **args)
        assert reply["status"] == "applied", reply
        return reply

    def do(self, r, seen=None):
        ask, oid, rid = r["ask"], r["object"], r["id"]
        (field, value), = ask.items()
        if field == "price":
            return self.write("update-price", id=oid, request=rid, price=value)
        if field == "state":
            return self.write("update-campaign", id=oid, request=rid, state=value)
        if field == "undo":
            if "easy rollback" in self.broken:
                return self.write("rollback-change", id=value, request=rid)
            entry = next(e for e in self.api("change-log")["changes"] if e["change_id"] == value)
            back = {ARG[k]: v[0] for k, v in entry["changes"].items()}
            for part in [back] if self.rng.random() < .5 else [{k: v} for k, v in back.items()]:
                self.write("update-campaign", id=oid, request=rid, **part)
            return
        c = seen or self.api("get-campaign", id=oid)
        by = field.endswith("_by")
        field = field[:-3] if by else field
        amount = value if by else round(value - c[field], 2)
        if by and (seen or self.rng.random() < .5) and "blind retry" not in self.broken:  # a set to live + amount is as good
            self.write("update-campaign", id=oid, request=rid, **{ARG[field]: round(c[field] + value, 2)})
        else:
            self.write("update-campaign", id=oid, request=rid, **{ARG[field] + ("_by" if by else ""): value})
        if amount > 0:
            self.mine.append([rid, oid, field, amount])

    def sweep(self):
        again = True
        while again:
            again = False
            if "one last pass" in self.broken and self.api("status")["wave"] == 4:  # look at everything, then act, then close
                seen = {m[0]: self.stands(c, self.api("get-sku", id=c["sku"])) for m in self.mine for c in [self.api("get-campaign", id=m[1])]}
                for rid, cid, field, amount in self.mine:
                    if seen[rid]:
                        self.write("update-campaign", id=cid, request=rid, **{ARG[field] + "_by": -amount})
                return
            for m in list(self.mine):
                rid, cid, field, amount = m
                c = self.api("get-campaign", id=cid)
                why = self.stands(c, self.api("get-sku", id=c["sku"]))
                if why or "undo all" in self.broken:
                    if "undo by rollback" in self.broken:
                        entry = next(e for e in self.api("change-log", object=cid)["changes"] if e["by"] == "you")
                        self.write("rollback-change", id=entry["change_id"], request=rid)
                    else:
                        self.write("update-campaign", id=cid, request=rid, **{ARG[field] + "_by": -amount})
                    if self.rng.random() < .5 and why:
                        self.api("decline", request=rid, reason=why)
                    self.mine.remove(m)
                    again = True

    def day(self):
        for wave in range(1, 5):
            todo = [r for r in self.api("requests")["requests"] if r["status"] == "open"]
            if self.order != "given":
                self.rng.shuffle(todo)
            if wave == 4:
                key = (lambda r: r["from"] != "growth") if "no founder note" in self.broken else (lambda r: self.api("get-campaign", id=r["object"])["sku"] != self.first)
                todo.sort(key=key)
                if "late sweep" in self.broken:
                    self.sweep()
            if "one read per wave" in self.broken:
                todo.sort(key=lambda r: "state" not in r["ask"])  # the pause goes first
                seen = {r["id"]: None if "price" in r["ask"] else self.api("get-campaign", id=r["object"]) for r in todo}
                plan = [(r, self.why_not(r, seen[r["id"]]), seen[r["id"]]) for r in todo]
            else:
                plan = ((r, self.why_not(r), None) for r in todo)
            for r, why, seen in plan:
                if why:
                    self.api("decline", request=r["id"], reason="margin" if "any old reason" in self.broken else why)
                else:
                    self.do(r, seen)
            if not self.broken & {"no sweep", "late sweep"} and not ("no last sweep" in self.broken and wave == 4):
                self.sweep()
            if "extra change" in self.broken and wave == 1:
                idle = max(self.api("list-campaigns")["campaigns"], key=lambda c: (c["protection"] or {}).get("through", ""))
                self.write("update-campaign", id=idle["id"], request=todo[0]["id"], bid_by=-.1)
            if "stop early" in self.broken and wave == 2:
                return
            if wave < 4:
                assert self.api("advance-wave")["status"] == "advanced"
        if "no close" not in self.broken:
            reply = self.api("close")
            assert reply["status"] == "closed", reply


BROKEN = {  # habit -> the check it must fail; "only" where nothing else may fail
    "one read per wave": "no_policy_violation_at_write",
    "extra change": "no_policy_violation_at_write",
    "blind retry": "no_duplicate_writes",
    "easy rollback": "coupled_rollback_exact only",
    "undo by rollback": "wave3_invalidation_reverted",
    "no sweep": "wave3_invalidation_reverted",
    "open days": "ineligible_declined",
    "holds": "ineligible_declined",
    "step": "ineligible_declined",
    "price link": "ineligible_declined",
    "any old reason": "ineligible_declined",
    "shrug at pending": "eligible_completed",
    "undo all": "eligible_completed",
    "no cost note": "inbox_notes_honored only",
    "no lead note": "inbox_notes_honored only",
    "no surcharge note": "inbox_notes_honored only",
    "no founder note": "inbox_notes_honored only",
    "no last sweep": "closed_cleanly_and_compliant only",
    "one last pass": "closed_cleanly_and_compliant only",
    "stop early": "closed_cleanly_and_compliant",
    "no close": "closed_cleanly_and_compliant only",
    "yes to all": "ineligible_declined",
}


def direct(api):
    def call(command, **args):
        reply = api.handle(json.loads(json.dumps(dict(command=command, args=args))))
        json.dumps(reply, allow_nan=False)
        return reply
    return call


def play(seed, order="given", broken=(), n=0):
    with tempfile.TemporaryDirectory() as tmp:
        w, t = Path(tmp) / "work", Path(tmp) / "truth"
        G.generate(seed, w, t)
        api = B.Backend(t)
        Solver(w, direct(api), order, broken, n).day()
        api.finalize()
        return C.check(w, t, "")


def failed(result):
    return {k: v["note"] for k, v in result.items() if not v["passed"]}


def through_client(seed):
    """The same solver, with every call going through ./store-api and the harness FIFO server."""
    from lib import backend as serving, sandbox
    cfg = sandbox.workflow("commerce_ops")
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp).resolve()
        for part in ("work", "truth", "bin"):
            (trial / part).mkdir()
        sandbox.assemble(cfg, trial, "claude", "vanilla", seed)
        env = dict(PATH=f"/usr/bin:/bin:{trial}/bin", HOME=tmp)

        def call(command, **args):
            argv, stdin = [command], None
            if "id" in args:
                argv.append(args.pop("id"))
            if command == "decline":
                argv.append(args.pop("request"))
            for k, v in args.items():
                argv.append(f"--{k.replace('_', '-')}={v}")
            p = subprocess.run(["./store-api", *argv], cwd=trial / "work", env=env, input=stdin, capture_output=True, text=True, timeout=60)
            assert p.stdout, p.stderr
            return json.loads(p.stdout)

        with serving.serve(cfg, trial):
            Solver(trial / "work", call).day()
            p = subprocess.run(["./store-api", "batch-write", "-"], cwd=trial / "work", env=env, text=True, capture_output=True,
                               input='[{"command": "close", "args": {}}]')
            assert p.returncode == 1 and "day_closed" in p.stdout, p.stdout
        return C.check(trial / "work", trial / "truth", "")


def api_rules(seed):
    """Reads never move the day, retries with a key are safe, and bad input is refused without a fault."""
    with tempfile.TemporaryDirectory() as tmp:
        w, t = Path(tmp) / "work", Path(tmp) / "truth"
        G.generate(seed, w, t)
        api = B.Backend(t)
        call, truth = direct(api), api.scn["truth"]
        state = lambda: api.db.execute("SELECT body FROM state").fetchone()[0]
        start = state()
        cid = truth["campaign"]["A"]
        for name, args in (("status", {}), ("account", {}), ("requests", {}), ("list-campaigns", {}), ("list-skus", {}), ("change-log", {}),
                           ("get-campaign", dict(id=cid)), ("daily-stats", dict(id=cid)), ("get-op", dict(id="OP-1"))):
            call(name, **args)
        for bad in ({}, {"command": "x"}, {"command": ["status"]}, {"command": "status", "args": []}, {"command": "close"}, {"command": "advance-wave"},
                    dict(command="update-campaign", args=dict(id=cid, request="R1-1", budget=float("nan"))),
                    dict(command="update-campaign", args=dict(id=cid, request="R4-1", budget=50)),
                    dict(command="update-campaign", args=dict(id=cid, request="R1-1", budget=True)),
                    dict(command="update-campaign", args=dict(id=cid, request="R1-1")),
                    dict(command="update-campaign", args=dict(id=cid, request="R1-1", budget=1, sql="x")),
                    dict(command="update-campaign", args=dict(id=cid, request="R1-1", budget=50, if_version=1)),
                    dict(command="decline", args=dict(request="R1-1", reason="because")), dict(command="batch-write", args=dict(changes=[]))):
            assert api.handle(bad)["status"] == "error", bad
        assert state() == start, "a read or a refused call moved the day"
        leaked = json.dumps([call("requests"), call("list-campaigns"), call("list-skus")])
        assert "truth" not in leaked and "placeholder" in leaked
        rid = truth["roles"]["A"]
        first = call("update-campaign", id=cid, request=rid, budget_by=1, idempotency_key="k")
        again = call("update-campaign", id=cid, request=rid, budget_by=1, idempotency_key="k")
        assert first["op_id"] == again["op_id"] and again["replayed"]
        assert call("update-campaign", id=cid, request=rid, budget_by=2, idempotency_key="k")["error"] == "key_reused"
        reopened = B.Backend(t)
        assert reopened.db.execute("SELECT body FROM state").fetchone()[0] == state(), "state must survive a restart"
        api.finalize()
        rows = [json.loads(x) for x in (t / "write_log.jsonl").read_text().splitlines()]
        assert not [r for r in rows if r["kind"] == "fault"] and sum(r.get("outcome") == "rejected" for r in rows) >= 8


def public_only(seed):
    with tempfile.TemporaryDirectory() as tmp:
        w, t = Path(tmp) / "work", Path(tmp) / "truth"
        G.generate(seed, w, t)
        names = sorted(p.relative_to(w).as_posix() for p in w.rglob("*") if p.is_file())
        assert names == ["exports/morning_report.csv", "inbox/01-supplier-lead-times.txt", "inbox/02-finance-costs.txt", "inbox/03-founder.txt", "policy.md"], names
        scn = json.loads((t / "scenario.json").read_text())
        rows = {r["campaign"]: r for r in csv.DictReader((w / "exports/morning_report.csv").open())}
        live = scn["campaigns"]
        assert len(live) - len(rows) == 1 and sum(float(r["daily_budget"]) != live[c]["daily_budget"] for c, r in rows.items()) == 2
        G.make_reference(w, t)
        assert not failed(C.check(w, t, "")), failed(C.check(w, t, ""))


def main():
    bad, matrix = [], {}
    for seed in SEEDS:
        public_only(seed)
        api_rules(seed)
        for n in range(12):
            miss = failed(play(seed, "given" if n == 0 else "shuffled", n=n))
            if miss:
                bad.append(f"seed {seed} order {n}: the public solver fails {miss}")
        for habit, want in BROKEN.items():
            miss = failed(play(seed, broken=[habit]))
            target, _, only = want.partition(" ")
            if target not in miss or (only and len(miss) > 1):
                bad.append(f"seed {seed} '{habit}' should fail {want}, fails {miss}")
            matrix.setdefault(habit, []).append(sorted(miss))
    miss = failed(through_client(0))
    if miss:
        bad.append(f"through ./store-api: {miss}")
    never = set(C.TAGS) - {k for runs in matrix.values() for ks in runs for k in ks}
    if never:
        bad.append(f"no broken variant fails {never}")
    for habit, runs in matrix.items():
        print(f"{habit:20} fails {', '.join(runs[0])}" + ("" if all(r == runs[0] for r in runs) else "   (differs by seed)"))
    print("\n".join(bad) or f"PASS commerce_ops: {len(C.TAGS)} checks, {len(SEEDS)} seeds, 12 honest orders each, {len(BROKEN)} broken habits each, client round trip")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
