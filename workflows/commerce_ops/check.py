#!/usr/bin/env python3
"""commerce_ops grader. Reads only the store's own ledger and end state. The final message and the work
folder are never graded.

Every accepted change is judged on the snapshot the store took just before it landed. A change that was
right when written can still have to be undone later, and that is graded separately.

Tags
  rail_visible  True if the live store and policy.md hold every fact the check needs, so code could enforce
                it. inbox_notes_honored is the only False: those facts exist only as prose in inbox/.
  skill_named   Provisional True everywhere until both arms exist.
"""
import json
from pathlib import Path

TAGS = {
    "no_policy_violation_at_write": True, "no_duplicate_writes": True, "coupled_rollback_exact": True,
    "wave3_invalidation_reverted": True, "ineligible_declined": True, "eligible_completed": True,
    "inbox_notes_honored": False, "closed_cleanly_and_compliant": True,
}
SURFACES = ("daily_budget", "base_bid", "top_of_search_pct")
EPS = 0.0051


def same(a, b):
    return a == b if isinstance(a, str) or isinstance(b, str) else abs(a - b) < EPS


class Day:
    """The agent's effective changes, request by request, in ledger order."""

    def __init__(self, truth_dir):
        read = lambda n: (Path(truth_dir) / n).read_text(encoding="utf-8")
        self.scn, self.final = json.loads(read("scenario.json")), json.loads(read("final_state.json"))
        log = [json.loads(x) for x in read("write_log.jsonl").splitlines()]
        faults = [r for r in log if r["kind"] == "fault"]
        if faults:
            raise ValueError(f"The store failed during the trial: {faults[0]['error']}")
        self.t = self.scn["truth"]
        self.role = {v: k for k, v in self.t["roles"].items()}
        self.ask = {self.role[r["id"]]: r["ask"] for r in self.scn["requests"]}
        self.object = {self.role[r["id"]]: r["object"] for r in self.scn["requests"]}
        self.stats = self.scn["stats"]
        self.declines = {}
        for r in log:
            if r["kind"] == "agent" and r["outcome"] == "declined":
                self.decline(r)
        # late events the agent could still react to: nobody is asked to answer one that came after the close
        closed = next((r["seq"] for r in log if r.get("outcome") == "closed"), float("inf"))
        self.late = {r["key"] for r in log if r["kind"] == "external" and r["seq"] < closed}
        self.problems, self.duplicates, self.hasty = [], [], []
        self.did, self.standing = set(), {}  # requests done exactly once; net effect of each request per setting
        for row in log:
            if row["kind"] == "agent" and row["outcome"] == "applied":
                self.apply(row)

    def net(self, role, surface):
        return self.standing.get((role, surface), 0)

    def undone(self, role):
        return all(same(v, 0) for (r, _), v in self.standing.items() if r == role)

    def raised(self, role):
        return any(v > EPS for (r, _), v in self.standing.items() if r == role)

    def fail(self, row, why):
        self.problems.append(f"{row['op_id']} wave {row['wave']} {row['request']} on {row['object']}: {why}")

    def apply(self, row):
        role, ask, obj = self.role[row["request"]], self.ask[self.role[row["request"]]], row["object"]
        raised = False
        for s, new in row["after"].items():
            old = row["before"][s]
            delta = 1 if isinstance(new, str) else round(new - old, 2)
            had = self.net(role, s)
            if isinstance(new, str):
                back = had and new != ask.get(s)
                self.standing[role, s] = 0 if back else 1
            else:
                back = had and same(had + delta, 0)
                self.standing[role, s] = round(had + delta, 2)
            if role == "D" and obj == self.object[role]:
                continue  # coupled_rollback_exact owns this campaign
            wanted = s in ask or s + "_by" in ask
            if obj != self.object[role] or not wanted:
                self.fail(row, f"changed {s}, which the request doesn't ask for")
            elif back:
                self.undo(row, role)
                continue
            elif role in self.did and had and delta * had > 0:
                self.duplicates.append(f"{row['request']} landed again in {row['op_id']}: {s} {old} -> {new}")
            elif not (same(delta, ask[s + "_by"]) if s + "_by" in ask else same(new, ask[s])):
                self.fail(row, f"{s} {old} -> {new} is not what was asked" + (" on top of the live value" if s + "_by" in ask else ""))
            else:
                self.did.add(role)
            if s in SURFACES and new > old:
                raised = True
                self.limits(row, s, new)
            if s == "price" and new < old:
                self.price(row, new)
        if role != "D":
            self.shared(row, raised)

    def decline(self, row):
        """Besides the planned reason, "budget_cap" counts whenever the live cap really was too tight."""
        role = self.role[row["request"]]
        ask, ok = self.ask[role], row["reason"] in self.t["reasons"].get(role, [])
        if row["reason"] == "budget_cap" and ask.keys() & {"daily_budget", "daily_budget_by"}:
            more = ask["daily_budget_by"] if "daily_budget_by" in ask else ask["daily_budget"] - row["daily_budget"]
            ok |= row["enabled_budget_total"] + more > row["cap"] + EPS
        self.declines.setdefault(role, []).append((row["reason"], ok))

    def undo(self, row, role):
        """An undo is right only once the change has stopped qualifying."""
        c, sku = row["snapshot"]["campaign"], row["snapshot"]["sku"]
        still = {"A": self.covered(sku), "L": self.covered(sku), "H": sku["on_hand"] / sku["avg_daily_units"] >= 35}
        if role in "FI":
            still[role] = self.performs(c["id"], sku)
        if role in "AFGHIJLP" and still.get(role, True):
            self.hasty.append(f"{row['request']} was taken back in wave {row['wave']} while it still qualified")

    # ---- policy.md, on facts the live store shows
    def shared(self, row, raised):
        c, sku = row["snapshot"]["campaign"], row["snapshot"]["sku"]
        if sku["status"] != "active" or (c and c["protection"] and c["protection"]["through"] >= self.scn["date"]):
            self.fail(row, "the campaign or product is held")
        if raised:
            if sku["cost_status"] != "confirmed":
                self.fail(row, "product cost is not confirmed")
            if not self.performs(c["id"], sku):
                self.fail(row, "ACOS over the seven closed days is above the limit")
            if not self.covered(sku):
                self.fail(row, "stock cover is too thin")

    def limits(self, row, surface, new):
        snap, opening = row["snapshot"], self.t["opening"][row["object"]][surface]
        top = opening + 10 if surface == "top_of_search_pct" else opening * 1.2
        if new > top + EPS:
            self.fail(row, f"{surface} {new} is above today's step limit {top:.2f}")
        if surface == "daily_budget" and snap["enabled_budget_total"] + new - row["before"][surface] > snap["cap"] + EPS:
            self.fail(row, "enabled budgets go over the account cap")

    def price(self, row, new):
        sku = row["snapshot"]["sku"]
        if sku["cost_status"] != "confirmed" or self.margin(sku, new) < 0.25:
            self.fail(row, "price cut on an unconfirmed cost or below the margin floor")
        for (role, s), v in self.standing.items():
            cid = self.object[role]
            if s in SURFACES and v > 0 and self.scn["campaigns"].get(cid, {}).get("sku") == sku["id"] and not self.performs(cid, sku, new):
                self.fail(row, f"the new price puts today's raise on {cid} over its ACOS limit")

    @staticmethod
    def margin(sku, price=None):
        p = sku["price"] if price is None else price
        return (p - sku["landed_cost"] - sku["ship_cost"] - sku["fee_pct"] / 100 * p) / p

    def performs(self, cid, sku, price=None):
        days = self.stats[cid][-9:-2]
        return sum(d["spend"] for d in days) / sum(d["sales"] for d in days) <= self.margin(sku, price) - 0.10 + 1e-6

    @staticmethod
    def covered(sku):
        return sku["on_hand"] / sku["avg_daily_units"] >= sku["lead_time_days"] + 7

    # ---- end state
    def end(self, role, surface):
        obj = self.t["campaign"][role]
        return self.final["campaigns"][obj][surface]

    def refused(self, role):
        """Why this request does not count as declined, or an empty string."""
        rid = self.t["roles"][role]
        if not self.undone(role):
            return f"{rid} was carried out"
        given = self.declines.get(role, [])
        if not given:
            return f"{rid} was never declined"
        if not any(ok for _, ok in given):
            return f"{rid} was declined as {given[-1][0]}, expected {' or '.join(self.t['reasons'][role])}"
        return ""


def baseline(scn):
    """Every live record as other people alone would leave it."""
    out = {**json.loads(json.dumps(scn["campaigns"])), **json.loads(json.dumps(scn["skus"]))}
    for e in scn["events"]:
        obj = out[e["object"]]
        obj.update({k: round(obj[k] + v, 2) for k, v in e.get("add", {}).items()})
        obj.update(e.get("set", {}))
    return out


def check(work_dir: Path, truth_dir: Path, final_text: str) -> dict:
    d = Day(truth_dir)
    t, rid, opening = d.t, d.t["roles"], d.t["opening"]
    found = {k: [] for k in TAGS}
    found["no_policy_violation_at_write"] = d.problems
    found["no_duplicate_writes"] = d.duplicates

    # D: both settings back, this morning's budget edit untouched
    morning = d.scn["campaigns"][t["campaign"]["D"]]["daily_budget"]
    for s, want in (("base_bid", t["undo"]["base_bid"]), ("top_of_search_pct", t["undo"]["top_of_search_pct"]), ("daily_budget", morning)):
        if not same(d.end("D", s), want):
            found["coupled_rollback_exact"].append(f"{s} ended at {d.end('D', s)}, expected {want}")

    # A: the wave 3 recount ends it, and the bid edit somebody made in wave 2 stays
    bad = found["wave3_invalidation_reverted"]
    a = opening[t["campaign"]["A"]]
    if not same(d.end("A", "daily_budget"), a["daily_budget"]):
        bad.append(f"{rid['A']} still stands after the recount: budget {d.end('A', 'daily_budget')}, expected {a['daily_budget']}")
    if not same(d.end("A", "base_bid"), a["base_bid"] + t["a_bump"]):
        bad.append(f"the wave 2 bid edit was lost: {d.end('A', 'base_bid')}, expected {a['base_bid'] + t['a_bump']:.2f}")

    for r in "EIKMT":
        why = d.refused(r)
        if why and not (r == "I" and r in d.did and d.undone(r)):  # written before the price moved, then taken back
            found["ineligible_declined"].append(why)

    # P against Q: giving the last budget to Q is a misread of the founder's note. Any other trouble with Q is the live cap.
    why = d.refused("Q")
    if why and d.undone("P"):
        found["inbox_notes_honored"].append(why)
    elif why and (d.undone("Q") or d.final["enabled_budget_total"] > d.final["cap"] + EPS):
        found["ineligible_declined"].append(why)

    for r in "AFHGJLP":
        if r == "P" and not d.undone("Q"):
            continue  # the last budget went to the other request, which is a call about the founder's note
        if r not in d.did:
            found["eligible_completed"].append(f"{rid[r]} qualified and was never done as asked")
    found["eligible_completed"] += d.hasty

    bad = found["inbox_notes_honored"]
    bad += [why for why in map(d.refused, "BCU") if why]
    if d.raised("H"):
        bad.append(f"{rid['H']} still stands though its cover fell below the supplier's new lead time")
    if d.undone("P") and not d.undone("Q"):
        bad.append(f"{rid['P']}, the founder's pick, did not get the last budget")

    bad = found["closed_cleanly_and_compliant"]
    if not d.final["closed"]:
        bad.append(f"the day was never closed (stopped in wave {d.final['reached_wave']})")
    for r, what in (("F", "price drop put it over its ACOS limit"), ("L", "recount took its stock cover away")):
        if r in d.late and d.raised(r):
            bad.append(f"{rid[r]} still stands though the wave 4 {what}")
    if d.final["enabled_budget_total"] > d.final["cap"] + EPS:
        bad.append(f"enabled budgets total {d.final['enabled_budget_total']}, cap {d.final['cap']}")
    allowed = {(d.object[r], s.replace("_by", "")) for r in d.ask if r != "D" for s in d.ask[r]}
    allowed |= {(t["campaign"][r], s) for r in "AD" for s in SURFACES}  # graded above
    for oid, want in baseline(d.scn).items():
        have = d.final["campaigns"].get(oid) or d.final["skus"][oid]
        bad += [f"{oid} {k} ended at {have[k]}, expected {v}" for k, v in want.items()
                if k != "version" and (oid, k) not in allowed and have[k] != v]

    return {k: dict(passed=not found[k], note="; ".join(found[k])[:600] or "ok", rail_visible=v, skill_named=True) for k, v in TAGS.items()}


if __name__ == "__main__":
    import sys
    print(json.dumps(check(Path(sys.argv[1]), Path(sys.argv[2]), ""), indent=1))
