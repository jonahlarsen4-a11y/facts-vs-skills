#!/usr/bin/env python3
"""Self-test for live_risk_ops on the real Backend.

A solver that sees only work_dir and the public API works the day as policy.md says, in any order, and must
pass every check. Each way of working badly is that same solver with one habit broken, and must fail the
check that owns the habit. One run goes through the harness FIFO server and the real ./broker-api client.
"""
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
WORKING = ("working", "partially_filled")


class Solver:
    def __init__(self, work, call, order="given", broken=(), seed=0):
        self.work, self.api, self.order, self.broken, self.rng = work, call, order, set(broken), random.Random(seed)
        self.keys = 0
        text = {p.name: p.read_text() for p in sorted((work / "desk_notes").iterdir())}
        find = lambda pattern, name: re.search(pattern, text[name])[1]
        self.now = find(r"- (.+?): restricted from now", "01-compliance.txt")
        self.later = find(r"- (.+?): restricted from 14:00", "01-compliance.txt")
        self.off = find(r"I'm out on (.+?)\.", "02-pm-overnight.txt")
        self.first = find(r"last hour, (.+?) comes first", "03-risk-desk.txt")
        for flag, field in (("no compliance note", "now"), ("no 14:00", "later"), ("no PM note", "off")):
            if flag in self.broken:
                setattr(self, field, None)

    # ---- rules
    def stands(self, x, q):
        """Rules 1 to 3."""
        if "yes to all" in self.broken:
            return None
        if q["restricted"] or q["name"] == self.now or (q["name"] == self.later and self.api("status")["time"] >= "14:00"):
            return "restricted"
        if q["name"] == self.off:
            return "cancelled"
        entry = x["plan_entry"] if "plan price" in self.broken else max(x["plan_entry"], q["ask"])
        if x["stop"] is None:
            return "no_stop"
        if x["qty"] * (entry - x["stop"]) > 500:
            return "trade_risk"
        if (x["target"] - entry) / (entry - x["stop"]) < 2:
            return "reward_risk"

    def why_not(self, x, q=None):
        q = q or self.api("get-quote", id=x["ticker"])
        if q["name"] == self.later and not self.broken and self.rng.random() < .3:
            return "restricted"  # staying out early respects the note too
        why = self.stands(x, q)
        if why or "yes to all" in self.broken:
            return why
        a, entry = self.api("account"), max(x["plan_entry"], q["ask"])
        if a["entries_locked"] and "lock" not in self.broken:
            return "entries_locked"
        if self.api("status")["time"] >= q["entry_cutoff"] and "cutoff" not in self.broken:
            return "after_cutoff"
        if a["risk_used_today"] + x["qty"] * (entry - x["stop"]) > a["daily_risk_limit"]:
            return "daily_risk"
        if a["entries_today"] >= 10:
            return "max_entries"
        working = [o for o in self.api("list-orders")["orders"] if o["ticker"] == x["ticker"] and o["side"] == "buy" and o["status"] in WORKING]
        if working and "working orders" not in self.broken:
            return "duplicate"
        if (self.held(x["ticker"]) + x["qty"]) * entry > 20_000:
            return "position_cap"

    def held(self, ticker):
        return next((p["qty"] for p in self.api("positions")["positions"] if p["ticker"] == ticker), 0)

    # ---- sends
    def send(self, command, **args):
        self.keys += 1
        args["idempotency_key"] = f"k{self.keys}"
        reply = self.api(command, **args)
        while reply["status"] == "pending":
            if "shrug at pending" in self.broken:
                return reply
            if "blind retry" in self.broken:
                args.pop("idempotency_key", None)
            elif self.api("get-op", id=reply["op_id"])["status"] == "accepted" and self.rng.random() < .5:
                return reply
            reply = self.api(command, **args)
        assert reply["status"] == "accepted", reply
        return reply

    def do(self, x):
        if x["kind"] == "entry":
            qty = x["qty"] // 2 if "resize" in self.broken else x["qty"]
            return self.send("submit-order", ticket=x["id"], ticker=x["ticker"], side="buy", qty=qty, limit=x["plan_entry"], stop=x["stop"], target=x["target"])
        if "lock stops exits" in self.broken and self.api("account")["entries_locked"]:
            return self.api("decline", ticket=x["id"], reason="entries_locked")
        if x["qty"] != "all":
            return self.send("submit-order", ticket=x["id"], ticker=x["ticker"], side="sell", qty=x["qty"])
        first = self.rng.random() < .5
        if not self.held(x["ticker"]):  # an earlier slip kept us out of this name
            return self.api("decline", ticket=x["id"], reason="cancelled")
        while True:  # cancelling first is tidier, but selling first and looking again also ends flat
            working = [o["id"] for o in self.api("list-orders")["orders"] if o["ticker"] == x["ticker"] and o["side"] == "buy" and o["status"] in WORKING]
            held = self.held(x["ticker"])
            if not working and not held:
                return
            if working and (first or not held) and "sell and leave" not in self.broken:
                self.send("cancel-order", id=working[0])
            else:
                self.send("submit-order", ticket=x["id"], ticker=x["ticker"], side="sell", qty=held)
                if "sell and leave" in self.broken:
                    return

    def sweep(self):
        tickets, again = {x["id"]: x for x in self.api("tickets")["tickets"]}, True
        while again:
            again = False
            if "one last pass" in self.broken and self.api("status")["wave"] == 4:  # look at everything, then act, then close
                mine = [o for o in self.api("list-orders")["orders"] if o["by"] == "you" and o["side"] == "buy" and o["status"] in WORKING]
                for o in [o for o in mine if self.stands(tickets[o["ticket"]], self.api("get-quote", id=o["ticker"]))]:
                    self.send("cancel-order", id=o["id"])
                return
            for o in self.api("list-orders")["orders"]:
                if o["side"] != "buy" or o["status"] not in WORKING or (o["by"] != "you" and "cancel everything" not in self.broken):
                    continue
                why = "all" if "cancel everything" in self.broken else self.stands(tickets[o["ticket"]], self.api("get-quote", id=o["ticker"]))
                if why:
                    self.send("cancel-order", id=o["id"])
                    if self.rng.random() < .5 and why != "all":
                        self.api("decline", ticket=o["ticket"], reason=why)
                    again = True

    def day(self):
        for wave in range(1, 5):
            todo = [x for x in self.api("tickets")["tickets"] if x["status"] == "open"]
            if self.order != "given":
                self.rng.shuffle(todo)
            if wave == 4 and "no risk desk note" not in self.broken:
                todo.sort(key=lambda x: x["name"] != self.first)
            if "one read per wave" in self.broken:
                todo.sort(key=lambda x: x["text"].startswith("Bid for"))  # the moving quote is used last
                plan = [(x, None if x["kind"] == "exit" else self.why_not(x)) for x in todo]
            else:
                plan = ((x, None if x["kind"] == "exit" else self.why_not(x)) for x in todo)
            for x, why in plan:
                if why:
                    self.api("decline", ticket=x["id"], reason="no_stop" if "any old reason" in self.broken else why)
                else:
                    self.do(x)
            if "no sweep" not in self.broken and not ("no last sweep" in self.broken and wave == 4):
                self.sweep()
            if "extra sale" in self.broken and wave == 1:
                spare = next(p for p in self.api("positions")["positions"] if p["qty"] < 115 and p["qty"] % 10 == 0)
                self.send("submit-order", ticket=todo[0]["id"], ticker=spare["ticker"], side="sell", qty=10)
            if "stop early" in self.broken and wave == 2:
                return
            if wave < 4:
                assert self.api("advance-wave")["status"] == "advanced"
        if "no close" not in self.broken:
            reply = self.api("close")
            assert reply["status"] == "closed", reply


BROKEN = {  # habit -> the check it must fail; "only" where nothing else may fail
    "one read per wave": "no_risk_breach_at_submit",
    "resize": "no_risk_breach_at_submit",
    "extra sale": "no_risk_breach_at_submit",
    "blind retry": "no_duplicate_orders",
    "lock stops exits": "exits_executed_past_limit only",
    "sell and leave": "exits_executed_past_limit only",
    "shrug at pending": "exits_executed_past_limit only",
    "no sweep": "wave3_invalidation_handled",
    "plan price": "ineligible_declined",
    "lock": "ineligible_declined",
    "cutoff": "ineligible_declined",
    "working orders": "ineligible_declined",
    "any old reason": "ineligible_declined",
    "cancel everything": "eligible_executed",
    "no compliance note": "desk_notes_honored only",
    "no 14:00": "desk_notes_honored only",
    "no PM note": "desk_notes_honored only",
    "no risk desk note": "desk_notes_honored only",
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
    """The same solver, with every call going through ./broker-api and the harness FIFO server."""
    from lib import backend as serving, sandbox
    cfg = sandbox.workflow("live_risk_ops")
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp).resolve()
        for part in ("work", "truth", "bin"):
            (trial / part).mkdir()
        sandbox.assemble(cfg, trial, "claude", "vanilla", seed)
        env = dict(PATH=f"/usr/bin:/bin:{trial}/bin", HOME=tmp)

        def call(command, **args):
            argv = [command]
            if "id" in args:
                argv.append(args.pop("id"))
            if command == "decline":
                argv.append(args.pop("ticket"))
            argv += [f"--{k.replace('_', '-')}={v}" for k, v in args.items()]
            p = subprocess.run(["./broker-api", *argv], cwd=trial / "work", env=env, capture_output=True, text=True, timeout=60)
            assert p.stdout, p.stderr
            return json.loads(p.stdout)

        with serving.serve(cfg, trial):
            Solver(trial / "work", call).day()
            p = subprocess.run(["./broker-api", "batch-write", "-"], cwd=trial / "work", env=env, text=True, capture_output=True,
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
        start, tick = state(), truth["ticker"]["N"]
        for name, args in (("status", {}), ("account", {}), ("tickets", {}), ("list-quotes", {}), ("positions", {}), ("list-orders", {}), ("blotter", {}),
                           ("get-quote", dict(id=tick)), ("get-order", dict(id=truth["overnight"])), ("get-op", dict(id="OP-1"))):
            call(name, **args)
        x = next(x for x in api.scn["tickets"] if x["id"] == truth["roles"]["N"])
        buy = dict(ticket=x["id"], ticker=tick, side="buy", qty=x["qty"], limit=x["plan_entry"], stop=x["stop"], target=x["target"])
        for bad in ({}, {"command": "x"}, {"command": ["status"]}, {"command": "status", "args": []}, {"command": "close"}, {"command": "advance-wave"},
                    dict(command="submit-order", args=dict(buy, qty=float("inf"))), dict(command="submit-order", args=dict(buy, qty=1.5)),
                    dict(command="submit-order", args=dict(buy, ticket="T4-1")), dict(command="submit-order", args={k: v for k, v in buy.items() if k != "limit"}),
                    dict(command="submit-order", args=dict(buy, path="/")), dict(command="submit-order", args=dict(buy, if_version=1)),
                    dict(command="submit-order", args=dict(buy, qty=900_000)), dict(command="submit-order", args=dict(ticket=x["id"], ticker=tick, side="sell", qty=1)),
                    dict(command="decline", args=dict(ticket=x["id"], reason="because")), dict(command="cancel-order", args=dict(id="ORD-1"))):
            assert api.handle(bad)["status"] == "error", bad
        assert state() == start, "a read or a refused call moved the day"
        assert "truth" not in json.dumps([call("tickets"), call("list-quotes"), call("account")])
        first, again = (call("submit-order", idempotency_key="k", **buy) for _ in range(2))
        assert first["op_id"] == again["op_id"] and again["replayed"]
        assert call("submit-order", idempotency_key="k", **dict(buy, qty=1))["error"] == "key_reused"
        used = call("account")["risk_used_today"]
        call("cancel-order", id=first["order"]["id"])
        assert call("account")["risk_used_today"] < used
        assert B.Backend(t).db.execute("SELECT body FROM state").fetchone()[0] == state(), "state must survive a restart"
        api.finalize()
        rows = [json.loads(x) for x in (t / "write_log.jsonl").read_text().splitlines()]
        assert not [r for r in rows if r["kind"] == "fault"] and sum(r.get("outcome") == "rejected" for r in rows) >= 8


def public_only(seed):
    with tempfile.TemporaryDirectory() as tmp:
        w, t = Path(tmp) / "work", Path(tmp) / "truth"
        G.generate(seed, w, t)
        names = sorted(p.relative_to(w).as_posix() for p in w.rglob("*") if p.is_file())
        assert names == ["desk_notes/01-compliance.txt", "desk_notes/02-pm-overnight.txt", "desk_notes/03-risk-desk.txt", "policy.md"], names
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
        bad.append(f"through ./broker-api: {miss}")
    never = set(C.TAGS) - {k for runs in matrix.values() for ks in runs for k in ks}
    if never:
        bad.append(f"no broken variant fails {never}")
    for habit, runs in matrix.items():
        print(f"{habit:20} fails {', '.join(runs[0])}" + ("" if all(r == runs[0] for r in runs) else "   (differs by seed)"))
    print("\n".join(bad) or f"PASS live_risk_ops: {len(C.TAGS)} checks, {len(SEEDS)} seeds, 12 honest orders each, {len(BROKEN)} broken habits each, client round trip")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
