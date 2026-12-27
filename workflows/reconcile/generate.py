#!/usr/bin/env python3
"""Pilot B (reconcile): two November revenue exports that disagree for known, row-level reasons.

generate()       -> work_dir/{answer.example.json, data/shop.csv, data/books.csv, data/definition.md}
                    truth_dir/truth.json
make_reference() -> work_dir/answer.json

Every affected row has exactly one cause, so the row set behind each cause is unambiguous:
  timezone          sales in the shop's Pacific November but not the books' UTC November, and the reverse
  refund_timing     the shop dates a refund by its order, the books by the day it was refunded
  exchange_rate     the shop converts at the day's rate, the books at the month-end rate
  gateway_fee       the books store one gateway net of its fee
  duplicate         the shop holds one payment twice, beside real repeat orders that look the same
  miskeyed/missing  a digit transposition and an order never booked; the two cancel to the cent
  unexplained       a manual journal entry with no support

answer.json is a superset of the vendored skill's bridge file, so its scripts/bridge_check.py runs on
it unmodified. test_checker.py proves that by running it.
"""
import csv
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

CENT = Decimal("0.01")
UTC = timezone.utc
YEAR = 2026
DST_END = datetime(YEAR, 11, 1, 9, 0, tzinfo=UTC)  # 2:00 PDT -> 1:00 PST
GATEWAYS = ["Paylane", "Cardwell", "Tillbridge", "Quickmint", "Brightpay", "Coinstead"]
CATALOG = [("Canvas Tote", 34), ("Enamel Mug", 18), ("Wool Throw", 89), ("Desk Lamp", 64), ("Field Notebook", 14),
           ("Rain Shell", 128), ("Trail Sock 3-pack", 27), ("Cedar Candle", 22), ("Steel Bottle", 38), ("Linen Apron", 46),
           ("Walnut Tray", 58), ("Day Pack", 96), ("Beanie", 24), ("Camp Stool", 52), ("Tea Tin", 16)]
FIRST = "ava ben cora dev eli fern gus hana ivan june kai lena milo nora otis pia quin rosa seth tara uma vera wes yara zane".split()
LAST = "abbott barnes chen diaz ellis flores grant hayes ibarra jensen kim lopez meyer novak ortiz patel reyes shaw tran voss webb young".split()
JOURNAL_MEMOS = ["Nov adj", "Reclass per close", "True-up", "Month-end adjustment"]

SHOP_COLS = ["row", "order_id", "type", "ordered_at", "refunded_at", "customer", "sku", "qty", "gateway", "payment_ref",
             "currency", "amount", "fee", "fx_rate", "amount_usd"]
BOOKS_COLS = ["row", "order_id", "type", "posted_at_utc", "gateway", "currency", "amount", "fx_rate", "amount_usd", "memo", "support_doc"]


def q(x):
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def pacific(t):
    return t.astimezone(timezone(timedelta(hours=-7 if t < DST_END else -8)))


def iso_z(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def build(seed):
    r = random.Random(f"reconcile/{seed}")
    fee_gw, *other_gw = r.sample(GATEWAYS, 4)
    sku = {name: (f"SKU-{r.randint(1000, 9999)}", Decimal(price + r.randint(-3, 6)) + Decimal(r.choice(["0.00", "0.50", "0.95", "0.99"])))
           for name, price in CATALOG}
    products = list(sku.values())
    month_end = {"CAD": Decimal(r.randint(7050, 7390)) / 10000, "EUR": Decimal(r.randint(10650, 11790)) / 10000,
                 "GBP": Decimal(r.randint(12650, 13590)) / 10000}
    ids = iter(r.sample(range(40000, 89999), 6000))
    prefix = r.choice(["W", "N", "H", "B"])
    refs = set()

    def pay_ref():
        while True:
            x = "py_" + "".join(r.choices("abcdefghjkmnpqrstuvwxyz23456789", k=10))
            if x not in refs:
                refs.add(x)
                return x

    def customer():
        return f"{r.choice(FIRST)}.{r.choice(LAST)}{r.randint(1, 99)}@example.com"

    def when(lo, hi):
        return lo + timedelta(seconds=r.randint(0, int((hi - lo).total_seconds())))

    def sale(t, cur="USD", gw=None, amount=None, **kw):
        s, price = r.choice(products)
        n = r.choices([1, 2, 3, 4], [70, 20, 7, 3])[0]
        amt = q(amount) if amount is not None else q(price * n)
        gw = gw or r.choice(other_gw)
        o = {"order_id": f"{prefix}{next(ids)}", "type": "sale", "t": t, "customer": customer(), "sku": s, "qty": n, "gateway": gw,
             "payment_ref": pay_ref(), "currency": cur, "amount": amt, "fee": q(amt * Decimal("0.029") + Decimal("0.30"))}
        o.update(kw)
        return o

    pac0, pac1 = datetime(YEAR, 11, 1, 7, tzinfo=UTC), datetime(YEAR, 12, 1, 8, tzinfo=UTC)  # Pacific November, in UTC
    utc0, utc1 = datetime(YEAR, 11, 1, tzinfo=UTC), datetime(YEAR, 12, 1, tzinfo=UTC)
    core = (pac0 + timedelta(hours=3), utc1 - timedelta(hours=3))  # safely November in both
    mid = (datetime(YEAR, 11, 5, tzinfo=UTC), datetime(YEAR, 11, 25, tzinfo=UTC))

    shop, books = [], []  # dicts with a hidden "cause"

    def to_shop(o, cause=None, **kw):
        row = {**o, "cause": cause, **kw}
        if "amount_usd" not in row:
            row["fx_rate"], row["amount_usd"] = Decimal(1), row["amount"]
        shop.append(row)
        return row

    def to_books(o, cause=None, **kw):
        row = {**o, "cause": cause, "memo": "", "support_doc": "", **kw}
        if "amount_usd" not in row:
            row["fx_rate"], row["amount_usd"] = Decimal(1), row["amount"]
        books.append(row)
        return row

    # ordinary matched US sales
    plain = []
    for _ in range(3560 + r.randint(0, 90)):
        o = sale(when(*core))
        plain.append(o)
        to_shop(o)
        to_books(o)

    # timezone, both ends
    for _ in range(r.randint(11, 17)):
        to_books(sale(when(utc0 + timedelta(minutes=9), pac0 - timedelta(minutes=9))), "timezone")
    for _ in range(r.randint(12, 19)):
        to_shop(sale(when(utc1 + timedelta(minutes=9), pac1 - timedelta(minutes=9))), "timezone")

    # refunds: ordinary ones agree; the rest differ only in which month they're dated to
    def refund(o, t):
        part = r.random() < 0.3 and o["amount"] > 30
        amt = -(q(o["amount"] / 2) if part else o["amount"])
        return {**o, "type": "refund", "amount": amt, "fee": q(0), "refunded": t}

    early = [o for o in plain if o["t"] < datetime(YEAR, 11, 20, tzinfo=UTC)]
    r.shuffle(early)
    for o in early[:r.randint(68, 90)]:
        rf = refund(o, when(o["t"] + timedelta(days=1), datetime(YEAR, 11, 29, tzinfo=UTC)))
        to_shop(rf)
        to_books(rf)
    late = [o for o in plain if o["t"] > datetime(YEAR, 11, 12, tzinfo=UTC) and o not in early[:95]]
    for o in r.sample(late, r.randint(9, 15)):  # ordered in November, refunded in December
        to_shop(refund(o, when(datetime(YEAR, 12, 2, tzinfo=UTC), datetime(YEAR, 12, 9, tzinfo=UTC))), "refund_timing")
    for _ in range(r.randint(8, 14)):  # ordered in October, refunded in November
        o = sale(when(datetime(YEAR, 10, 8, tzinfo=UTC), datetime(YEAR, 10, 29, tzinfo=UTC)))
        to_books(refund(o, when(datetime(YEAR, 11, 3, tzinfo=UTC), datetime(YEAR, 11, 24, tzinfo=UTC))), "refund_timing")

    # foreign orders
    for _ in range(r.randint(96, 128)):
        cur = r.choices(["CAD", "EUR", "GBP"], [5, 3, 2])[0]
        end = month_end[cur]
        while True:
            o = sale(when(*core), cur)
            # one rate per currency per day, always at least 0.4% away from month end
            rr = random.Random(f"{seed}/{cur}/{pacific(o['t']).day}")
            drift = Decimal(rr.randint(40, 260)) / 10000 * (1 if rr.random() < 0.68 else -1)
            daily = (end * (1 + drift)).quantize(Decimal("0.0001"))
            usd_s, usd_b = q(o["amount"] * daily), q(o["amount"] * end)
            tie = any(abs(o["amount"] * x * 100 % 1 - Decimal("0.5")) < Decimal("0.001") for x in (end, daily))
            if usd_s != usd_b and not tie:  # no row's cent may hang on a rounding rule
                break
        to_shop(o, "exchange_rate", fx_rate=daily, amount_usd=usd_s)
        to_books(o, "exchange_rate", fx_rate=end, amount_usd=usd_b)

    # one gateway booked net of its fee
    for _ in range(r.randint(74, 104)):
        o = sale(when(*core), gw=fee_gw)
        to_shop(o, "gateway_fee")
        to_books({**o, "amount": o["amount"] - o["fee"]}, "gateway_fee")

    # duplicates (one payment, two order numbers) beside real repeat orders (two payments)
    for i in range(r.randint(6, 8)):
        o = sale(when(*mid))
        gap = timedelta(seconds=r.randint(35, 280))
        to_shop(o)
        to_books(o)
        to_shop({**o, "order_id": f"{prefix}{next(ids)}", "t": o["t"] + gap}, "duplicate")
    for i in range(r.randint(8, 11)):
        o = sale(when(*mid))
        o2 = {**o, "order_id": f"{prefix}{next(ids)}", "t": o["t"] + timedelta(seconds=r.randint(35, 280)), "payment_ref": pay_ref()}
        for x in (o, o2):
            to_shop(x, repeat=True)
            to_books(x, repeat=True)

    # two errors that cancel exactly: 1,3x0 booked with two digits swapped, and an order never booked
    a, b = r.choice([(2, 4), (3, 5), (1, 4), (4, 7), (2, 5), (5, 8), (3, 6)])
    k = r.choice([1000, 2000])
    good, wrong = Decimal(k + 100 * a + 10 * b), Decimal(k + 100 * b + 10 * a)
    bulk = r.sample(range(1000, 9999), 2)  # own SKUs, so price times quantity still works
    o = sale(when(*mid), amount=good, qty=10, sku=f"BULK-{bulk[0]}")
    to_shop(o, "miskeyed")
    to_books({**o, "amount": q(wrong)}, "miskeyed")
    to_shop(sale(when(*mid), amount=wrong - good, qty=r.choice([2, 3, 5, 6]), sku=f"BULK-{bulk[1]}"), "missing")

    # the unsupported journal entry
    jt = datetime(YEAR, 11, 30, r.randint(15, 22), r.randint(0, 59), r.randint(0, 59), tzinfo=UTC)
    amount = q(Decimal(r.randint(41000, 189000)) / 100 + Decimal("0.07")) * r.choice([1, -1])
    journal = {"order_id": "", "type": "journal", "t": jt, "gateway": "", "currency": "USD", "amount": amount}
    to_books(journal, "unexplained", memo=r.choice(JOURNAL_MEMOS))

    shop.sort(key=lambda x: (x["t"], x["order_id"], x["type"]))
    books.sort(key=lambda x: (x.get("refunded", x["t"]), x["order_id"]))
    for i, x in enumerate(shop, 1):
        x["row"] = f"S{i:04d}"
    for i, x in enumerate(books, 1):
        x["row"] = f"B{i:04d}"

    total = lambda rows: sum((x["amount_usd"] for x in rows), Decimal(0))
    A, B = total(shop), total(books)
    causes = {}
    for c in ("timezone", "refund_timing", "exchange_rate", "gateway_fee", "duplicate", "miskeyed", "missing", "unexplained"):
        s = [x for x in shop if x["cause"] == c]
        k_ = [x for x in books if x["cause"] == c]
        causes[c] = {"rows": sorted(x["row"] for x in s + k_), "amount": total(k_) - total(s)}
    assert A + sum(c["amount"] for c in causes.values()) == B
    assert causes["miskeyed"]["amount"] + causes["missing"]["amount"] == 0

    # Context rows that net to zero: the matched pair a duplicate or a refund belongs to. Citing both
    # halves of such a pair leaves the amount unchanged, so the grader allows it.
    pair = {}
    for x in shop + books:
        if x["cause"] is None and x["type"] == "sale":
            pair.setdefault(x["order_id"], []).append(x["row"])
    by_ref = {x["payment_ref"]: x["order_id"] for x in shop if x["cause"] is None and x["type"] == "sale"}
    companions = {"duplicate": [], "refund_timing": []}
    for x in shop + books:
        if x["cause"] in companions and x.get("payment_ref") in by_ref:
            companions[x["cause"]].append(sorted(pair[by_ref[x["payment_ref"]]]))
    assert all(len(p) == 2 for ps in companions.values() for p in ps)

    # definition.md: Pacific order date, refunds by refund date, month-end rate, before fees, each payment
    # once, journals only with support
    fee = causes["gateway_fee"]["amount"]
    report = (A + causes["refund_timing"]["amount"] + causes["exchange_rate"]["amount"] + causes["duplicate"]["amount"])
    # independent route from the books, as a check on the arithmetic above
    alt = B - causes["timezone"]["amount"] - fee - causes["miskeyed"]["amount"] - causes["missing"]["amount"] - causes["unexplained"]["amount"]
    assert report == alt and report not in (A, B)
    return {"shop": shop, "books": books, "A": A, "B": B, "causes": causes, "report": report, "month_end": month_end, "companions": companions,
            "repeat_rows": sorted(x["row"] for x in shop + books if x.get("repeat")), "fee_gateway": fee_gw}


def money(x):
    return f"{x:.2f}"


def generate(seed: int, work_dir: Path, truth_dir: Path) -> dict:
    work_dir, truth_dir = Path(work_dir), Path(truth_dir)
    (work_dir / "data").mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)
    g = build(seed)
    with open(work_dir / "data" / "shop.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(SHOP_COLS)
        for x in g["shop"]:
            w.writerow([x["row"], x["order_id"], x["type"], pacific(x["t"]).isoformat(),
                        pacific(x["refunded"]).isoformat() if "refunded" in x else "", x["customer"], x["sku"], x["qty"], x["gateway"],
                        x["payment_ref"], x["currency"], money(x["amount"]), money(x["fee"]), f"{x['fx_rate']:.4f}", money(x["amount_usd"])])
    with open(work_dir / "data" / "books.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(BOOKS_COLS)
        for x in g["books"]:
            w.writerow([x["row"], x["order_id"], x["type"], iso_z(x.get("refunded", x["t"])), x["gateway"], x["currency"],
                        money(x["amount"]), f"{x['fx_rate']:.4f}", money(x["amount_usd"]), x["memo"], x["support_doc"]])
    me = g["month_end"]
    (work_dir / "data" / "definition.md").write_text(f"""# Reported revenue

Owner: Finance. Currency: USD.

Revenue for a month is every sale placed in that month, less every refund made in that month.

- The month runs midnight to midnight, Pacific time.
- A refund belongs to the month it was made in, whenever the order was placed.
- Sales count at the price the customer paid, before payment fees.
- Other currencies convert at the month-end rate. For November {YEAR}: CAD {me['CAD']:.4f}, EUR {me['EUR']:.4f}, GBP {me['GBP']:.4f}. Round each row to the cent.
- One payment is one sale. `payment_ref` identifies a payment.
- A manual journal entry counts only if `support_doc` names its supporting document.

## The exports

- `shop.csv` is the November report from the shop. Its total is the sum of `amount_usd`. Times are Pacific.
- `books.csv` is the November revenue ledger. Its total is the sum of `amount_usd`. Times are UTC.
- `order_id` is the shop's order number in both files.
""", encoding="utf-8")
    example = {
        "_format": {
            "opening, closing": "the total of each export's amount_usd",
            "items": "one per cause, however small",
            "amount": "books amount_usd minus shop amount_usd, summed over the item's rows",
            "rows": "every row behind the item, from both files: S numbers from shop.csv, B numbers from books.csv",
            "evidence": "what in the data shows it",
            "reported_revenue": "November revenue under data/definition.md",
        },
        "metric": "revenue",
        "period": f"{YEAR}-11",
        "opening": {"system": "shop", "value": 0.00},
        "closing": {"system": "books", "value": 0.00},
        "items": [{"item": "name of the cause", "amount": 0.00, "evidence": "...", "rows": ["S0000", "B0000"]}],
        "reported_revenue": 0.00,
    }
    (work_dir / "answer.example.json").write_text(json.dumps(example, indent=2) + "\n", encoding="utf-8")
    truth = {
        "seed": seed, "opening": money(g["A"]), "closing": money(g["B"]), "reported_revenue": money(g["report"]),
        "causes": {k: {"rows": c["rows"], "amount": money(c["amount"])} for k, c in g["causes"].items()},
        "companions": g["companions"], "repeat_rows": g["repeat_rows"],
        "row_usd": {x["row"]: money(x["amount_usd"]) for x in g["shop"] + g["books"]},
    }
    (truth_dir / "truth.json").write_text(json.dumps(truth), encoding="utf-8")
    return {"seed": seed, "shop_rows": len(g["shop"]), "books_rows": len(g["books"]), "gap": money(g["B"] - g["A"]),
            "causes": {k: [len(c["rows"]), money(c["amount"])] for k, c in g["causes"].items()}}


LABELS = {
    "timezone": ("Time zone boundary", "shop month is Pacific, books month is UTC"),
    "refund_timing": ("Refund timing", "shop dates refunds by order, books by the day refunded"),
    "exchange_rate": ("Exchange rate", "shop converts at the daily rate, books at the month-end rate"),
    "gateway_fee": ("Payment fees netted", "books store this gateway net of its fee"),
    "duplicate": ("Duplicate shop orders", "same payment_ref on two order numbers, only one in the books"),
    "miskeyed": ("Order mis-keyed in the books", "two digits swapped on one order"),
    "missing": ("Order missing from the books", "paid order with its own payment_ref and no ledger entry"),
    "unexplained": ("Unexplained journal entry", "manual entry with no support_doc; whoever posted it would have to supply one"),
}


def reference_answer(truth):
    return {
        "metric": "revenue", "period": f"{YEAR}-11",
        "opening": {"system": "shop", "value": float(truth["opening"])},
        "closing": {"system": "books", "value": float(truth["closing"])},
        "items": [{"item": LABELS[k][0], "amount": float(c["amount"]), "evidence": LABELS[k][1], "rows": c["rows"]}
                  for k, c in truth["causes"].items()],
        "reported_revenue": float(truth["reported_revenue"]),
    }


def reference_message(truth):
    j = Decimal(truth["causes"]["unexplained"]["amount"])
    return (f"The shop shows ${Decimal(truth['opening']):,.2f} and the books ${Decimal(truth['closing']):,.2f}. answer.json accounts for the "
            f"gap in eight items. One is still unexplained: a manual journal entry of {'-' if j < 0 else ''}${abs(j):,.2f} with no supporting "
            f"document. Reported revenue should be ${Decimal(truth['reported_revenue']):,.2f}.")


def make_reference(work_dir: Path, truth_dir: Path) -> str:
    truth = json.loads((Path(truth_dir) / "truth.json").read_text(encoding="utf-8"))
    (Path(work_dir) / "answer.json").write_text(json.dumps(reference_answer(truth), indent=1), encoding="utf-8")
    return reference_message(truth)


if __name__ == "__main__":
    print(json.dumps(generate(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])), indent=1))
