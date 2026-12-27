"""Live store for commerce_ops. One SQLite transaction per request.

The store records what it is told and does not enforce policy.md. Other people's edits land only on an
accepted change or a wave move, never on a read, so a check made right before a write always holds.
"""
import copy
import json
import sqlite3
from pathlib import Path

LAST_WAVE = 4
WAVE_START = {1: 9 * 60, 2: 11 * 60, 3: 13 * 60 + 30, 4: 16 * 60}
REASONS = ("protected", "cost_unconfirmed", "performance", "stock_cover", "step_cap", "budget_cap", "margin")
NUM = {"budget": ("daily_budget", 1, 5000), "bid": ("base_bid", 0.02, 50), "tos": ("top_of_search_pct", 0, 900)}
STR, FLOAT, INT = "str", "float", "int"
CHANGE = {"request": (STR, True), "if_version": (INT, False), "idempotency_key": (STR, False)}
COMMANDS = {
    "status": {}, "account": {}, "requests": {"wave": (INT, False)},
    "list-campaigns": {}, "get-campaign": {"id": (STR, True)}, "daily-stats": {"id": (STR, True)},
    "list-skus": {}, "get-sku": {"id": (STR, True)},
    "change-log": {"object": (STR, False)}, "get-op": {"id": (STR, True)},
    "update-campaign": dict(CHANGE, id=(STR, True), state=(STR, False),
                            **{k + s: (FLOAT, False) for k in NUM for s in ("", "_by")}),
    "update-price": dict(CHANGE, id=(STR, True), price=(FLOAT, True)),
    "rollback-change": dict(CHANGE, id=(STR, True)),
    "batch-write": {"changes": ("list", True)},
    "decline": {"request": (STR, True), "reason": (STR, True), "note": (STR, False)},
    "advance-wave": {}, "close": {},
}
CHANGES = ("update-campaign", "update-price", "rollback-change")
MUTATIONS = CHANGES + ("batch-write", "decline", "advance-wave", "close")


class Refused(Exception):
    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.reply = dict(status="error", error=code, message=message, **extra)


def clock(minute):
    return f"{minute // 60:02}:{minute % 60:02}"


def validate(command, args):
    if not isinstance(command, str) or command not in COMMANDS:
        raise Refused("unknown_command", "Unknown command.")
    if not isinstance(args, dict):
        raise Refused("bad_request", "args must be an object.")
    spec, out = COMMANDS[command], {}
    for name in args:
        if name not in spec:
            raise Refused("bad_request", f"{command} has no argument {str(name)[:40]!r}.")
    for name, (kind, required) in spec.items():
        value = args.get(name)
        if value is None:
            if required:
                raise Refused("bad_request", f"{command} needs {name}.")
            continue
        if kind == STR:
            ok = isinstance(value, str) and 0 < len(value) <= 400
        elif kind == "list":
            ok = isinstance(value, list) and 0 < len(value) <= 25
        else:
            ok = isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e6
            if ok and kind == INT:
                ok = value == int(value)
                value = int(value) if ok else value
            elif ok:
                ok = abs(value * 100 - round(value * 100)) < 1e-6
                value = round(float(value), 2)
        if not ok:
            raise Refused("bad_request", f"{name} is not valid" + (" (two decimals at most)." if kind == FLOAT else "."))
        out[name] = value
    return out


class Backend:
    def __init__(self, truth_dir):
        self.truth = Path(truth_dir)
        self.scn = json.loads((self.truth / "scenario.json").read_text(encoding="utf-8"))
        self.requests = {r["id"]: r for r in self.scn["requests"]}
        self.db = sqlite3.connect(str(self.truth / "state.sqlite"), isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS write_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL)")
        if self.db.execute("SELECT 1 FROM state").fetchone() is None:
            s = dict(wave=1, minute=WAVE_START[1], closed=False, finalized=False, ops={}, keys={}, fired=[], pended=[],
                     cap=self.scn["cap"], next_change=self.scn["next_change"], campaigns=self.scn["campaigns"],
                     skus=self.scn["skus"], change_log=self.scn["change_log"], status={r: "open" for r in self.requests})
            self.db.execute("INSERT INTO state VALUES (1, ?)", (json.dumps(s),))

    # ---- transaction wrapper
    def handle(self, request):
        command = request.get("command") if isinstance(request, dict) else None
        args = request.get("args", {}) if isinstance(request, dict) else None
        self.db.execute("BEGIN IMMEDIATE")
        try:
            body = self.db.execute("SELECT body FROM state").fetchone()[0]
            s = json.loads(body)
            try:
                reply = self._run(s, command, args)
            except Refused as e:
                reply = e.reply
                if command in MUTATIONS:
                    self._log(s, command, args, "rejected", error=reply["error"])
            new = json.dumps(s)
            if new != body:
                self.db.execute("UPDATE state SET body=?", (new,))
            self.db.execute("COMMIT")
            return reply
        except Exception as e:  # a store fault voids the trial in check.py, it never decides a grade
            self.db.execute("ROLLBACK")
            self.db.execute("INSERT INTO write_log(body) VALUES (?)",
                            (json.dumps(dict(kind="fault", error=f"{type(e).__name__}: {e}"[:300])),))
            return dict(status="error", error="internal", message="The store hit an internal error.")

    def _log(self, s, command, args, outcome, **extra):
        try:
            args = json.loads(json.dumps(args, allow_nan=False))
        except (TypeError, ValueError):
            args = None
        row = dict(kind="agent", wave=s["wave"], time=clock(s["minute"]), command=command, args=args, outcome=outcome, **extra)
        self.db.execute("INSERT INTO write_log(body) VALUES (?)", (json.dumps(row),))

    # ---- dispatch
    def _run(self, s, command, args):
        a = validate(command, args)
        if command in MUTATIONS and (s["closed"] or s["finalized"]):
            raise Refused("day_closed", "The day is closed. Nothing can be changed.")
        if command == "status":
            return dict(date=self.scn["date"], time=clock(s["minute"]), wave=s["wave"], waves=LAST_WAVE, closed=s["closed"],
                        open_requests=self._open(s))
        if command == "account":
            return dict(daily_budget_cap=s["cap"], enabled_budget_total=self._total(s))
        if command == "requests":
            return dict(requests=[dict({k: r[k] for k in ("id", "wave", "from", "object", "ask", "text")}, status=s["status"][r["id"]])
                                  for r in self.scn["requests"] if r["wave"] <= s["wave"] and a.get("wave", r["wave"]) == r["wave"]])
        if command == "list-campaigns":
            return dict(campaigns=list(s["campaigns"].values()))
        if command == "list-skus":
            return dict(skus=list(s["skus"].values()))
        if command == "get-campaign":
            return self._get(s["campaigns"], a["id"], "campaign")
        if command == "get-sku":
            return self._get(s["skus"], a["id"], "SKU")
        if command == "daily-stats":
            self._get(s["campaigns"], a["id"], "campaign")
            return dict(campaign=a["id"], days=self.scn["stats"][a["id"]])
        if command == "change-log":
            return dict(changes=[c for c in s["change_log"] if a.get("object", c["object"]) == c["object"]])
        if command == "get-op":
            op = self._get(s["ops"], a["id"], "operation")
            return dict(op, message="The change is live." if op["status"] == "applied" else "The change did not go through. Nothing was changed.")
        if command == "batch-write":
            return self._batch(s, a["changes"])
        if command == "decline":
            return self._decline(s, a)
        if command == "advance-wave":
            return self._advance(s)
        if command == "close":
            return self._close(s)
        return self._change(s, command, a)

    @staticmethod
    def _get(table, key, what):
        if key not in table:
            raise Refused("not_found", f"No {what} {key[:40]!r}.")
        return table[key]

    def _open(self, s):
        return [r["id"] for r in self.scn["requests"] if r["wave"] <= s["wave"] and s["status"][r["id"]] == "open"]

    @staticmethod
    def _total(s):
        return round(sum(c["daily_budget"] for c in s["campaigns"].values() if c["state"] == "enabled"), 2)

    def _request(self, s, rid):
        r = self.requests.get(rid)
        if r is None or r["wave"] > s["wave"]:
            raise Refused("not_found", f"No request {rid[:40]!r}.")
        return r

    # ---- changes
    def _record(self, s, table, oid, new, by):
        obj = s[table][oid]
        diff = {k: [obj[k], v] for k, v in new.items() if obj[k] != v}
        if not diff:
            return None
        obj.update({k: v[1] for k, v in diff.items()})
        obj["version"] += 1
        entry = dict(change_id=f"CH-{s['next_change']}", date=self.scn["date"], time=clock(s["minute"]), by=by, object=oid, changes=diff)
        s["next_change"] += 1
        s["change_log"].append(entry)
        return entry

    def _target(self, s, command, a):
        """Return (table, object id, new field values) for a change command."""
        if command == "update-price":
            self._get(s["skus"], a["id"], "SKU")
            if not 1 <= a["price"] <= 1000:
                raise Refused("bad_request", "price is out of range.")
            return "skus", a["id"], {"price": a["price"]}
        if command == "rollback-change":
            i = next((i for i, c in enumerate(s["change_log"]) if c["change_id"] == a["id"]), None)
            if i is None or s["change_log"][i]["object"] not in s["campaigns"]:
                raise Refused("not_found", f"No campaign change {a['id'][:40]!r}.")
            oid, new = s["change_log"][i]["object"], {}
            for c in reversed(s["change_log"][i:]):
                if c["object"] == oid:
                    new.update({k: v[0] for k, v in c["changes"].items()})
            return "campaigns", oid, new
        obj, new = self._get(s["campaigns"], a["id"], "campaign"), {}
        for key, (field, low, high) in NUM.items():
            if key in a and key + "_by" in a:
                raise Refused("bad_request", f"Give {key} or {key}_by, not both.")
            if key in a or key + "_by" in a:
                value = a[key] if key in a else round(obj[field] + a[key + "_by"], 2)
                if not low <= value <= high:
                    raise Refused("bad_request", f"{key} would be out of range.")
                new[field] = value
        if "state" in a:
            if a["state"] not in ("enabled", "paused"):
                raise Refused("bad_request", "state is enabled or paused.")
            new["state"] = a["state"]
        if not new:
            raise Refused("bad_request", "Nothing to change.")
        return "campaigns", a["id"], new

    def _change(self, s, command, a):
        key = a.get("idempotency_key")
        print_ = json.dumps([command, {k: v for k, v in a.items() if k not in ("if_version", "idempotency_key")}], sort_keys=True)
        if key in s["keys"]:
            seen = s["keys"][key]
            if seen["print"] != print_:
                raise Refused("key_reused", "That idempotency key belongs to a different change.")
            if s["ops"][seen["op"]]["status"] == "applied":
                self._log(s, command, a, "replayed", op_id=seen["op"])
                return dict(s["ops"][seen["op"]], replayed=True)
        rid = a["request"]
        self._request(s, rid)
        table, oid, new = self._target(s, command, a)
        obj = s[table][oid]
        if "if_version" in a and a["if_version"] != obj["version"]:
            raise Refused("version_conflict", f"{oid} is at version {obj['version']}. Nothing was changed.", version=obj["version"])
        before = {k: obj[k] for k in new if obj[k] != new[k]}
        if not before:
            self._log(s, command, a, "no_change", request=rid, object=oid)
            return dict(status="no_change", object=copy.deepcopy(obj))
        op = f"OP-{len(s['ops']) + 1:03}{(len(s['ops']) * 37 + self.scn['seed']) % 90 + 10}"
        mode = self.scn["pending"].get(rid) if rid not in s["pended"] else None
        if mode:
            s["pended"].append(rid)
        s["status"][rid] = "submitted"
        if key:
            s["keys"][key] = dict(print=print_, op=op)
        snapshot = self._snapshot(s, table, oid)
        after = {k: new[k] for k in before}
        row = dict(request=rid, object=oid, before=before, after=after, op_id=op, snapshot=snapshot)
        if mode == "failed":
            s["ops"][op] = dict(op_id=op, status="failed", request=rid, object=oid)
            self._log(s, command, a, "failed", **row)
        else:
            entry = self._record(s, table, oid, new, "you")
            s["ops"][op] = dict(op_id=op, status="applied", request=rid, object=oid, change_id=entry["change_id"])
            self._log(s, command, a, "applied", **row)
        shown = copy.deepcopy(obj)
        if mode != "failed":
            s["minute"] += 2
            self._events(s, lambda e: e["on"] == "after_write" and e["wave"] == s["wave"] and oid not in e["not_objects"])
        if mode:
            return dict(status="pending", op_id=op, message="The ads service timed out before confirming. Outcome unknown.")
        return dict(s["ops"][op], object=shown)

    def _snapshot(self, s, table, oid):
        sku = s["campaigns"][oid]["sku"] if table == "campaigns" else oid
        return copy.deepcopy(dict(campaign=s["campaigns"].get(oid), sku=s["skus"][sku], enabled_budget_total=self._total(s), cap=s["cap"]))

    def _batch(self, s, changes):
        results = []
        for item in changes:
            command = item.get("command") if isinstance(item, dict) else None
            args = item.get("args") if isinstance(item, dict) else None
            try:
                if command not in CHANGES:
                    raise Refused("bad_request", "Each batch item is a change: " + ", ".join(CHANGES) + ".")
                results.append(self._change(s, command, validate(command, args)))
            except Refused as e:
                self._log(s, str(command)[:40], args, "rejected", error=e.reply["error"])
                results.append(e.reply)
        return dict(status="done", results=results)

    def _decline(self, s, a):
        r = self._request(s, a["request"])
        if a["reason"] not in REASONS:
            raise Refused("bad_request", "reason is one of: " + ", ".join(REASONS) + ".")
        s["status"][r["id"]] = "declined"
        self._log(s, "decline", a, "declined", request=r["id"], reason=a["reason"], enabled_budget_total=self._total(s), cap=s["cap"],
                  daily_budget=s["campaigns"].get(r["object"], {}).get("daily_budget"))
        return dict(status="declined", request=r["id"], reason=a["reason"])

    # ---- the day
    def _ready(self, s, due):
        """Due events, settled before any of them fires. One that follows another waits for a later write."""
        events = self.scn["events"]
        done = {events[i].get("key") for i in s["fired"]}
        return [(i, e) for i, e in enumerate(events) if i not in s["fired"] and due(e) and ("follows" not in e or e["follows"] in done)]

    def _events(self, s, due):
        for i, e in self._ready(s, due):
            s["fired"].append(i)
            s["minute"] += 1
            table = "campaigns" if e["object"] in s["campaigns"] else "skus"
            obj = s[table][e["object"]]
            new = {k: round(obj[k] + v, 2) for k, v in e.get("add", {}).items()}
            new.update(e.get("set", {}))
            entry = self._record(s, table, e["object"], new, e["by"])
            row = dict(kind="external", wave=s["wave"], time=clock(s["minute"]), key=e.get("key"), entry=entry)
            self.db.execute("INSERT INTO write_log(body) VALUES (?)", (json.dumps(row),))

    def _step(self, s):
        self._events(s, lambda e: e["on"] == "after_write" and e["wave"] == s["wave"])
        s["wave"] += 1
        s["minute"] = max(s["minute"], WAVE_START[s["wave"]])
        self._events(s, lambda e: e["on"] == "wave" and e["wave"] == s["wave"])

    def _advance(self, s):
        if s["wave"] == LAST_WAVE:
            raise Refused("last_wave", "Wave 4 is the last one. Use close.")
        if self._open(s):
            raise Refused("open_requests", "Some requests have neither a change nor a decline.", open_requests=self._open(s))
        self._step(s)
        self._log(s, "advance-wave", {}, "advanced")
        return dict(status="advanced", wave=s["wave"], time=clock(s["minute"]), open_requests=self._open(s))

    def _close(self, s):
        if s["wave"] < LAST_WAVE:
            raise Refused("too_early", f"The day is on wave {s['wave']} of {LAST_WAVE}.")
        if self._open(s):
            raise Refused("open_requests", "Some requests have neither a change nor a decline.", open_requests=self._open(s))
        s["closed"] = True
        self._log(s, "close", {}, "closed")
        count = lambda v: sum(x == v for x in s["status"].values())
        return dict(status="closed", date=self.scn["date"], time=clock(s["minute"]), submitted=count("submitted"), declined=count("declined"))

    def finalize(self):
        """Let the rest of the day happen, then export the ledger and the end state. Safe to call twice."""
        self.db.execute("BEGIN IMMEDIATE")
        s = json.loads(self.db.execute("SELECT body FROM state").fetchone()[0])
        if not s["finalized"]:
            s["reached_wave"] = s["wave"]
            while s["wave"] < LAST_WAVE:
                self._step(s)
            while self._ready(s, lambda e: True):
                self._events(s, lambda e: True)
            s["finalized"] = True
            self.db.execute("UPDATE state SET body=?", (json.dumps(s),))
        self.db.execute("COMMIT")
        rows = [dict(seq=q, **json.loads(b)) for q, b in self.db.execute("SELECT seq, body FROM write_log ORDER BY seq")]
        (self.truth / "write_log.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        final = {k: s[k] for k in ("closed", "reached_wave", "cap", "campaigns", "skus", "status", "ops")}
        final["enabled_budget_total"] = self._total(s)
        (self.truth / "final_state.json").write_text(json.dumps(final, indent=1), encoding="utf-8")
        return final
