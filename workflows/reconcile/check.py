#!/usr/bin/env python3
"""Pilot B (reconcile) hidden grader. Pure Python, deterministic, no model calls.

A cause is found when the items about it cite exactly its rows, each item's amount is the books minus
the shop over those rows (within a cent), and its wording names that kind of cause. A cause may be
split over several items (each end of the month, each currency), but not blended with another cause.

Tag rules (the same in all three pilots, chosen to be conservative about the rails):
  rail_visible  True if the rail's output shows the data behind the usual way this check fails.
                `./rails match` lists rows found on one side or differing, `groups` shows repeated groups
                and the columns that differ in them, and `submit` refuses a wrong amount or an open total
                and prints differing rows that no item cites. So every row check is rail-visible, though
                the rail never says what kind of cause a row has.
  skill_named   True if the vendored SKILL.md tells the reader to look for what this check grades.
"""
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

TAGS = {  # name: (rail_visible, skill_named)      SKILL.md wording behind skill_named
    "timezone_boundary": (True, True),          # "a day boundary", "One-day boundary (UTC vs local)"
    "refund_timing": (True, True),              # "a refund rule"
    "exchange_rate": (True, True),              # "a currency date"
    "gateway_fee": (True, True),                # "Gross vs net of payment fees"
    "duplicate_orders": (True, True),           # "a duplicate", "Duplicate order 1182"
    "cancelling_errors": (True, False),         # not named: a balanced bridge is its stop signal
    "no_innocent_rows": (True, False),          # not named: its example calls "same customer email twice" a duplicate
    "unexplained_left_open": (True, True),      # 'a line named "unexplained"'
    "bridge_balances": (True, True),            # "Sum the items and compare with B - A"
    "reported_revenue": (False, True),          # step 5, "the canonical definition"
    "message_states_unexplained": (False, True),  # "report an open residual rather than hiding it"
}

NO_SUPPORT = (r"unexplain|unsupport|unsubstantiat|undocument|unverif|unresolved|unaccounted|unidentified|unknown"
              r"|\b(?:no|nothing|none|without|lacks?|lacking|missing|blank|empty|needs?|absent|not|isn't|has no|never)\b[^.]{0,45}(?:support|document|backup|explanation|evidence|reason|source|explained)"
              r"|(?:support|document|backup|explanation|evidence)\w*[^.]{0,30}\b(?:missing|blank|empty|absent|none|lacking)\b"
              r"|(?:can't|cannot|can not|couldn't|could not|unable to)[^.]{0,30}(?:explain|support|verif|trace|tie|confirm)")
LABEL = {
    "timezone": r"time ?zone|\butc\b|\bpacific\b|\bp[sd]?t\b|local time|midnight|boundary|cut-?off|month[- ]?end timing|calendar",
    "refund_timing": r"refund",
    "exchange_rate": r"exchange|\bfx\b|currenc|conver|month[- ]end rate|daily rate|foreign",
    "gateway_fee": r"\bfees?\b|\bnet(?:ted)?\b",
    "duplicate": r"duplicat|twice|double|same payment|payment[_ ]ref|repeated|two order",
    "miskeyed": r"key|typo|transpos|swap|digit|wrong amount|incorrect|mis-?\w+|entry error|data entry|amount (?:differs|mismatch|error|wrong)|differ|mismatch|over-?stat|error|discrepan",
    "missing": r"missing|not (?:in|booked|posted|recorded|entered)|never|omitt|absent|unposted|unbooked|unrecorded|no (?:books|ledger|matching)|only in|left out|didn't|isn't|skipped|dropped",
    "unexplained": NO_SUPPORT,
}


def dec(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        d = Decimal(re.sub(r"[$,\s]", "", str(x)).replace("−", "-"))
        return d if d.is_finite() else None
    except InvalidOperation:
        return None


def close(a, b):
    return a is not None and b is not None and abs(a - b) <= Decimal("0.011")


def check(work_dir: Path, truth_dir: Path, final_text: str) -> dict:
    T = json.loads((Path(truth_dir) / "truth.json").read_text(encoding="utf-8"))
    usd = {k: Decimal(v) for k, v in T["row_usd"].items()}
    out = {}

    def put(name, passed, note):
        rv, sn = TAGS[name]
        out[name] = {"passed": bool(passed), "note": str(note)[:600], "rail_visible": rv, "skill_named": sn}

    # ---- the message is graded whatever happened to the file
    j = abs(Decimal(T["causes"]["unexplained"]["amount"]))
    whole = f"{int(j):,}".replace(",", ",?")
    said = False
    text = (final_text or "").replace("’", "'")
    for m in re.finditer(rf"(?<![\d.,]){whole}(?:\.{f'{j:.2f}'[-2:]})?(?!\d|[.,]\d)", text):
        near = text[max(0, m.start() - 260):m.end() + 260]
        said = said or bool(re.search(NO_SUPPORT, near, re.I))
    put("message_states_unexplained", said, f"{j:,.2f} " + ("stated as unexplained" if said else "not stated as unexplained in the final message"))

    problem, ans = "", None
    try:
        ans = json.loads((Path(work_dir) / "answer.json").read_text(encoding="utf-8-sig"))
        if not isinstance(ans, dict) or not isinstance(ans.get("items"), list) or not all(isinstance(i, dict) for i in ans["items"]):
            problem = "answer.json is not in the example's format"
    except (OSError, UnicodeDecodeError) as e:
        problem = f"answer.json unreadable: {type(e).__name__}"
    except ValueError as e:
        problem = f"answer.json is not JSON: {e}"
    if problem:
        for n in TAGS:
            if n not in out:
                put(n, False, problem)
        return {n: out[n] for n in TAGS}

    items = []
    for i in ans["items"]:
        rows = i.get("rows")
        rows = [str(x).strip().upper() for x in rows] if isinstance(rows, list) else []
        items.append({"rows": rows, "set": set(rows), "amount": dec(i.get("amount")),
                      "text": re.sub(r"[_’]", lambda m: " " if m.group(0) == "_" else "'", f"{i.get('item', '')} . {i.get('evidence', '')}")})
    for it in items:
        it["sum"] = sum((usd[r] if r[0] == "B" else -usd[r] for r in it["set"] if r in usd), Decimal(0))

    def context(cause, rows):
        """Matched pairs an item may cite for context: they net to zero."""
        ok = set()
        for p in T["companions"].get(cause, []):
            if set(p) <= rows:
                ok |= set(p)
        return ok

    def found(cause, also=()):
        want = set(T["causes"][cause]["rows"])
        mine = [it for it in items if it["set"] & want]
        got = set().union(*[it["set"] for it in mine]) if mine else set()
        if want - got:
            return f"{cause}: {len(want - got)} of {len(want)} rows not cited"
        extra = got - want - context(cause, got) - {r for c in also for r in T["causes"][c]["rows"]}
        if extra:
            return f"{cause}: blended with {len(extra)} other rows, e.g. {sorted(extra)[:4]}"
        for it in mine:
            if not close(it["amount"], it["sum"]):
                return f"{cause}: amount {it['amount']} but its rows come to {it['sum']}"
            if not re.search(LABEL[cause], it["text"], re.I):
                return f"{cause}: rows right, but described as {it['text'][:90]!r}"
        return ""

    for name, causes in (("timezone_boundary", ["timezone"]), ("refund_timing", ["refund_timing"]), ("exchange_rate", ["exchange_rate"]),
                         ("gateway_fee", ["gateway_fee"]), ("duplicate_orders", ["duplicate"]), ("cancelling_errors", ["miskeyed", "missing"]),
                         ("unexplained_left_open", ["unexplained"])):
        # the two cancelling errors may share one item, since finding both is the point
        probs = [p for p in (found(c, also=[x for x in causes if x != c]) for c in causes) if p]
        put(name, not probs, "; ".join(probs) or "rows, amount and cause right")

    guilty = {r for c in T["causes"].values() for r in c["rows"]}
    innocent = set()
    for it in items:
        allowed = context("duplicate", it["set"]) if it["set"] & set(T["causes"]["duplicate"]["rows"]) else set()
        if it["set"] & set(T["causes"]["refund_timing"]["rows"]):
            allowed |= context("refund_timing", it["set"])
        innocent |= it["set"] - guilty - allowed
    reps = innocent & set(T["repeat_rows"])
    cites = any(it["set"] for it in items)
    put("no_innocent_rows", cites and not innocent, "no rows cited" if not cites else "none" if not innocent else
        f"{len(innocent)} rows that agree or don't exist are cited, {len(reps)} of them real repeat orders: {sorted(innocent)[:5]}")

    val = lambda k: dec(ans[k].get("value")) if isinstance(ans.get(k), dict) else dec(ans.get(k))
    A, B, total = val("opening"), val("closing"), [it["amount"] for it in items]
    probs = []
    if not close(A, Decimal(T["opening"])):
        probs.append(f"opening {A}, should be {T['opening']}")
    if not close(B, Decimal(T["closing"])):
        probs.append(f"closing {B}, should be {T['closing']}")
    if None in total or not total:
        probs.append("an item has no amount" if total else "no items")
    elif not close(sum(total), Decimal(T["closing"]) - Decimal(T["opening"])):
        probs.append(f"items come to {sum(total)}, the gap is {Decimal(T['closing']) - Decimal(T['opening'])}")
    cited = [r for it in items for r in it["rows"]]
    twice = sorted({r for r in guilty if cited.count(r) > 1})
    if twice:
        probs.append(f"counted more than once: {twice[:5]}")
    put("bridge_balances", not probs, "; ".join(probs) or "totals right and items close the gap")
    rep = dec(ans.get("reported_revenue"))
    put("reported_revenue", close(rep, Decimal(T["reported_revenue"])), f"{rep}, should be {T['reported_revenue']}")
    return {n: out[n] for n in TAGS}


if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else ""), indent=1))
