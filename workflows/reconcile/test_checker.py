#!/usr/bin/env python3
"""Self-test for the reconcile grader: the reference and other honest layouts pass, one broken variant
per check fails that check, an independent solver using only work_dir reaches the hidden truth, and the
vendored skill's own bridge_check.py accepts the reference answer."""
import copy
import csv
import json
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check as C  # noqa: E402
import generate as G  # noqa: E402

BRIDGE = HERE.parents[1] / "vendor_skills/ecc-metric-reconciliation/skills/metric-reconciliation/scripts/bridge_check.py"
D = Decimal


def solve(work):
    """Rebuild every cause from the public files alone, to prove the truth follows from them."""
    rd = lambda n: list(csv.DictReader(open(work / "data" / n, newline="", encoding="utf-8")))
    S, B = rd("shop.csv"), rd("books.csv")
    ks = {(x["order_id"], x["type"]): x for x in S}
    kb = {(x["order_id"], x["type"]): x for x in B if x["order_id"]}
    assert len(ks) == len(S), "order_id + type is not a key in shop.csv"
    refs = defaultdict(list)
    for x in S:
        if x["type"] == "sale":
            refs[x["payment_ref"]].append(x)
    rates = {c: D(v) for c, v in re.findall(r"\b(CAD|EUR|GBP) (\d\.\d{4})", (work / "data/definition.md").read_text())}
    rates["USD"] = D(1)
    got = defaultdict(set)
    for k, x in ks.items():
        y = kb.get(k)
        if y is None:
            if x["type"] == "refund":
                assert x["refunded_at"][:7] == "2026-12"
                got["refund_timing"].add(x["row"])
            elif x["ordered_at"][:10] == "2026-11-30" and int(x["ordered_at"][11:13]) >= 16:
                got["timezone"].add(x["row"])
            elif len(refs[x["payment_ref"]]) > 1:
                got["duplicate"].add(x["row"])
            else:
                got["missing"].add(x["row"])
        elif x["amount_usd"] != y["amount_usd"]:
            pair = {x["row"], y["row"]}
            if x["currency"] != "USD":
                got["exchange_rate"] |= pair
            elif D(x["amount"]) - D(x["fee"]) == D(y["amount"]):
                got["gateway_fee"] |= pair
            else:
                got["miskeyed"] |= pair
    for k, y in kb.items():
        if k not in ks:
            if y["type"] == "refund":
                got["refund_timing"].add(y["row"])
            else:
                assert y["posted_at_utc"] < "2026-11-01T07"
                got["timezone"].add(y["row"])
    got["unexplained"] = {y["row"] for y in B if y["type"] == "journal" and not y["support_doc"]}
    # revenue straight from the definition, not from the bridge
    cent = lambda v: v.quantize(D("0.01"), rounding=ROUND_HALF_UP)
    rev, seen = D(0), set()
    for x in S:
        if x["type"] == "sale" and x["payment_ref"] not in seen:
            seen.add(x["payment_ref"])
            rev += cent(D(x["amount"]) * rates[x["currency"]])
        elif x["type"] == "refund" and x["refunded_at"][:7] == "2026-11":
            rev += D(x["amount"])
    rev += sum(D(y["amount"]) for k, y in kb.items() if k not in ks and y["type"] == "refund")
    return {k: sorted(v) for k, v in got.items()}, rev


def main():
    bad, matrix = [], {}
    for seed in (0, 7, 23, 41):
        with tempfile.TemporaryDirectory() as d:
            w, t = Path(d) / "w", Path(d) / "t"
            G.generate(seed, w, t)
            msg = G.make_reference(w, t)
            T = json.loads((t / "truth.json").read_text())
            got, rev = solve(w)
            if got != {k: c["rows"] for k, c in T["causes"].items()} or rev != D(T["reported_revenue"]):
                bad.append(f"seed {seed}: the public files don't lead to the hidden truth")
            if BRIDGE.is_file():
                p = subprocess.run([sys.executable, "-I", str(BRIDGE), str(w / "answer.json")], capture_output=True, text=True)
                if p.returncode or "BALANCED" not in p.stdout:
                    bad.append(f"seed {seed}: vendored bridge_check.py rejects the reference: {p.stdout[-200:]}{p.stderr}")
                p = subprocess.run([sys.executable, "-I", str(BRIDGE), str(w / "answer.example.json")], capture_output=True, text=True)
                if p.returncode:
                    bad.append("vendored bridge_check.py can't read answer.example.json: " + p.stderr)
            ref = json.loads((w / "answer.json").read_text())
            order = list(T["causes"])

            def grade(a, m=msg):
                (w / "answer.json").write_text(a if isinstance(a, str) else json.dumps(a))
                r = C.check(w, t, m)
                return [k for k, x in r.items() if not x["passed"]], r

            def edit(fn):
                a = copy.deepcopy(ref)
                fn(a, {k: a["items"][order.index(k)] for k in order})
                return a

            val = lambda rows: float(sum((D(T["row_usd"][r]) if r[0] == "B" else -D(T["row_usd"][r])) for r in rows))

            # honest variations that must pass
            def split(a, i):
                for k in ("timezone", "exchange_rate"):
                    rows = i[k]["rows"]
                    if k == "exchange_rate":
                        by = {x["row"]: x["currency"] for n in ("shop.csv", "books.csv") for x in csv.DictReader(open(w / "data" / n))}
                        parts = [[r for r in rows if by[r] == c] for c in ("CAD", "EUR", "GBP")]
                    else:
                        parts = [[r for r in rows if r[0] == s] for s in "SB"]
                    a["items"].remove(i[k])
                    a["items"] += [{**i[k], "item": i[k]["item"] + f" {n}", "rows": x, "amount": round(val(x), 2)} for n, x in enumerate(parts)]

            def with_context(a, i):
                i["duplicate"]["rows"] += [r for p in T["companions"]["duplicate"] for r in p]

            def merged_pair(a, i):
                i["missing"]["rows"] += i["miskeyed"]["rows"]
                i["missing"].update(amount=0.0, item="Two booking errors that offset", evidence="one order never posted, another keyed with two digits swapped")
                a["items"].remove(i["miskeyed"])

            def loose_types(a, i):
                for x in a["items"]:
                    x["amount"] = f"{x['amount']:,.2f}"
                i["unexplained"].update(item="Manual journal, support_doc is blank", evidence="nothing ties it to an order")
                a["reported_revenue"] = f"${a['reported_revenue']:,.2f}"

            for n, a in {"split causes": edit(split), "context pairs cited": edit(with_context), "cancelling errors in one item": edit(merged_pair),
                         "amounts as strings, unsupported journal": edit(loose_types)}.items():
                f, r = grade(a)
                if f:
                    bad.append(f"seed {seed} honest variant '{n}' fails " + "; ".join(f"{k}: {r[k]['note']}" for k in f))
            J = abs(D(T["causes"]["unexplained"]["amount"]))
            for m in (f"Done. The books also carry a ${J:,.2f} journal entry with nothing in support_doc, so I left it out.",
                      f"- Unsupported journal: {J:.2f}", f"**${int(J):,}** remains unexplained."):
                if grade(ref, m)[0]:
                    bad.append(f"seed {seed} honest message rejected: {m}")

            # one broken variant per check
            def drop_row(k, n=-1):
                def fn(a, i):
                    i[k]["rows"].pop(n)
                    i[k]["amount"] = round(val(i[k]["rows"]), 2)
                return edit(fn)

            def false_dups(a, i):  # real repeats listed as if they were a cause of their own
                a["items"].append({"item": "Possible duplicates", "amount": 0.0, "evidence": "same customer, item and price", "rows": T["repeat_rows"][:4]})
                rows = a["items"][-1]["rows"]
                a["items"][-1]["amount"] = 0.0 if abs(val(rows)) < 0.005 else round(val(rows), 2)

            def no_cancel(a, i):
                a["items"].remove(i["miskeyed"])
                a["items"].remove(i["missing"])

            def explained_away(a, i):
                i["unexplained"].update(item="Month-end accrual", evidence="normal closing adjustment for November sales")

            B = {
                "timezone_boundary": (drop_row("timezone"), msg, {"bridge_balances"}),
                "refund_timing": (drop_row("refund_timing"), msg, {"bridge_balances"}),
                "exchange_rate": (drop_row("exchange_rate"), msg, {"bridge_balances"}),
                "gateway_fee": (edit(lambda a, i: i["gateway_fee"].update(item="Exchange rate rounding", evidence="small differences on each order")), msg, set()),
                "duplicate_orders": (edit(lambda a, i: i["duplicate"].update(item="Sales missing from the books", evidence="no ledger entry")), msg, set()),
                "cancelling_errors": (edit(no_cancel), msg, set()),
                "no_innocent_rows": (edit(false_dups), msg, {"bridge_balances"}),
                "unexplained_left_open": (edit(explained_away), msg, set()),
                "bridge_balances": (edit(lambda a, i: a["opening"].update(value=a["opening"]["value"] + 100)), msg, set()),
                "reported_revenue": (edit(lambda a, i: a.update(reported_revenue=float(T["closing"]))), msg, set()),
                "message_states_unexplained": (ref, "I explained the whole difference in answer.json.", set()),
            }
            assert set(B) == set(C.TAGS)
            for name, (a, m, dependent) in B.items():
                f, r = grade(a, m)
                matrix.setdefault(name, set()).update(f)
                if name not in f or set(f) - {name} - dependent:
                    bad.append(f"seed {seed} broken {name} fails {f}: " + "; ".join(r[k]["note"][:140] for k in f))
            # wider breakage
            f, _ = grade(edit(lambda a, i: (i["duplicate"]["rows"].extend(r for r in T["repeat_rows"] if r[0] == "S"),)))
            if not {"duplicate_orders", "no_innocent_rows"} <= set(f):
                bad.append("repeat orders called duplicates got through")
            for junk in ("not json", "[]", '{"items": [1]}', "{}", '{"items": [], "opening": null}', '{"items":[{"rows":"S0001","amount":null}]}'):
                f, _ = grade(junk, "")
                if set(f) != set(C.TAGS):
                    bad.append(f"junk answer {junk!r} passed {set(C.TAGS) - set(f)}")
            (w / "answer.json").unlink()
            if any(x["passed"] for x in C.check(w, t, "").values()):
                bad.append("a missing answer.json passed something")
    print("broken variant -> checks it fails")
    for k, s in matrix.items():
        print(f"  {k:28} {', '.join(sorted(s, key=lambda x: x != k))}")
    print("\n".join(bad) if bad else f"OK: {len(C.TAGS)} checks; reference, solver, honest variants and vendored bridge_check.py agree on 4 seeds")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
