#!/usr/bin/env python3
"""commerce_ops: a shop's ads and pricing desk over four waves, with live records that keep moving.

generate()       -> work_dir/{policy.md, inbox/*, exports/morning_report.csv}
                    truth_dir/scenario.json (backend.py runs on it, check.py grades against it)
make_reference() -> plays the known-good day through the real backend and exports its ledger

Roles (truth only, never public). Every public id is random per seed.
  wave 1  A  raise that qualifies, then a wave 3 recount takes its stock cover away
          B  raise whose product cost is a stand-in number, known only from the finance note
          C  raise whose cover is too thin for the lead time in the supplier note
          D  undo yesterday's two-setting change and keep this morning's budget edit
          E  raise that only looks good if the two open days are counted
          F  raise that qualifies though the open days look bad; a late price drop ends that in wave 4
  wave 2  G  raise whose write times out but did land
          H  raise on a budget somebody edits meanwhile; the wave 3 recount plus the supplier note end it
          I  raise whose product price drops meanwhile
          J  pause that qualifies
          K  cut on a campaign held by a promo
  wave 3  L  raise whose write times out and did not land; a recount right after the wave 4 undo of F ends it
          M  raise that is over the daily step because of this morning's edit
          U  raise that fails once the freight surcharge in the finance note is counted
          T  price cut that would sink the raise made for G
  wave 4  P, Q  both qualify and only one fits; the founder note names P
"""
import csv
import json
import random
import sys
from importlib import util
from pathlib import Path

DATE = "2026-11-17"
DAYS = [f"2026-11-{d:02}" for d in range(8, 17)]  # the last two are still open
FEE, BUFFER, AFTER_ADS, FLOOR = 0.15, 7, 0.10, 0.25
STEP, TOS_STEP = 0.20, 10
WAVES = {1: "ABCDEF", 2: "GHIJK", 3: "LMUT", 4: "PQ"}
CAMPAIGNS = "ABCDEFGHIJKLMUPQXY"  # X and Y have no request
FAMILIES = [  # two sizes share the supplier's delay, the accessory does not
    ("Ridge Tumbler 20 oz", "Ridge Tumbler 30 oz", "Ridge Tumbler Lid 2-Pack", "both Ridge Tumbler sizes", "lids"),
    ("Alder Lunch Box Small", "Alder Lunch Box Large", "Alder Ice Pack Set", "both Alder Lunch Box sizes", "ice packs"),
    ("Tarn Dry Bag 10 L", "Tarn Dry Bag 20 L", "Tarn Strap Kit", "both Tarn Dry Bag sizes", "strap kits"),
    ("Moss Yoga Mat 4 mm", "Moss Yoga Mat 6 mm", "Moss Mat Carry Sling", "both Moss Yoga Mat thicknesses", "carry slings"),
]
PRODUCTS = ["Walnut Serving Board", "Copper Pour-Over Kettle", "Linen Oven Mitts", "Cedar Shoe Rack", "Cork Desk Pad",
            "Wool Dryer Balls", "Bamboo Bath Caddy", "Steel Bento Set", "Canvas Garden Apron", "Glass Spice Jars",
            "Hemp Dish Cloths", "Oak Knife Block", "Felt Drawer Liners", "Ceramic Butter Dish", "Brass Plant Mister",
            "Silicone Baking Mats", "Rattan Fruit Basket", "Marble Rolling Pin", "Jute Door Mat", "Beech Coat Hooks"]
SUPPLIERS = ["Hanover Mill", "Birchline Trading", "Kestrel Goods", "Port Vale Supply", "Tallgrass Works", "Orrin & Daughters"]
TYPES = ["Exact", "Phrase", "Brand", "Auto", "Category"]


def r2(x):
    return round(x + 1e-9, 2)


def margin(s, price=None, extra=0.0):
    p = s["price"] if price is None else price
    return (p - s["landed_cost"] - extra - s["ship_cost"] - s["fee_pct"] / 100 * p) / p


def price_for(s, target):
    """The x.x9 price at which this product's margin before ads is about `target`."""
    return r2(round((s["landed_cost"] + s["ship_cost"]) / (1 - s["fee_pct"] / 100 - target), 1) - 0.01)


def build(rng, seed):
    fam, names = rng.choice(FAMILIES), rng.sample(PRODUCTS, 15)
    sup = rng.sample(SUPPLIERS, 6)
    products = dict(C=fam[0], H=fam[1], G=fam[2], **dict(zip("ABDEFIJKLMUPQXY", names)))
    ids = rng.sample(range(1000, 9999), len(CAMPAIGNS))
    cids = rng.sample(range(100, 999), len(CAMPAIGNS))
    sku_id = {r: f"SK-{n}" for r, n in zip(CAMPAIGNS, ids)}
    camp_id = {r: f"C-{n}" for r, n in zip(CAMPAIGNS, cids)}
    supplier = {r: sup[0] if r in "CHG" else sup[1] if r in "ULX" else rng.choice(sup[2:]) for r in CAMPAIGNS}
    # margin before ads, and how far closed-day ACOS sits under the limit
    m = {r: rng.uniform(.40, .45) for r in CAMPAIGNS}
    gap = {r: rng.uniform(.055, .08) for r in CAMPAIGNS}
    m["G"] = rng.uniform(.44, .46)
    gap.update(E=-rng.uniform(.045, .06), F=rng.uniform(.035, .045), I=rng.uniform(.035, .045), U=.02, L=rng.uniform(.095, .11),
               J=-rng.uniform(.25, .4), G=rng.uniform(.06, .07))
    cover = {r: rng.uniform(34, 60) for r in CAMPAIGNS}
    lead = {r: rng.choice([10, 14, 14, 18]) for r in CAMPAIGNS}
    lead.update(C=14, H=14, G=14, A=14, L=14)
    cover.update(A=rng.uniform(31, 36), C=rng.uniform(25, 29), H=rng.uniform(43, 48), G=rng.uniform(27, 30))
    skus, camps, opening, acos, stats = {}, {}, {}, {}, {}
    base_price = {r: rng.randrange(24, 52) + .99 for r in CAMPAIGNS}
    base_price["L"] = base_price["U"] + rng.randrange(1, 9)
    for r in CAMPAIGNS:
        p = r2(base_price[r])
        ship = r2(rng.uniform(2.2, 3.6))
        units = round(rng.uniform(8, 30), 1)
        skus[r] = dict(id=sku_id[r], name=products[r], supplier=supplier[r], price=p, landed_cost=r2(p * (1 - FEE - m[r]) - ship),
                       cost_status="confirmed", ship_cost=ship, fee_pct=15, on_hand=round(units * cover[r]), avg_daily_units=units,
                       lead_time_days=lead[r], status="active", version=rng.randrange(3, 40))
        camps[r] = dict(id=camp_id[r], name=f"{products[r]} | {rng.choice(TYPES)}", sku=sku_id[r], state="enabled",
                        daily_budget=float(rng.randrange(42, 61)), base_bid=r2(rng.uniform(.8, 1.9)), top_of_search_pct=rng.choice([0, 10, 15, 20, 25]),
                        protection=None, version=rng.randrange(3, 60))
        acos[r] = margin(skus[r]) - AFTER_ADS - gap[r]
    camps["J"]["daily_budget"] = float(rng.randrange(10, 14))
    camps["P"]["daily_budget"] = float(rng.randrange(130, 150))
    camps["Q"]["daily_budget"] = float(rng.randrange(225, 245))
    camps["K"]["protection"] = dict(kind="promo", through="2026-11-20")
    camps["F"]["protection"] = dict(kind="monitor_only", through="2026-11-16")
    camps["Y"]["protection"] = dict(kind="monitor_only", through="2026-11-30")
    skus["X"]["cost_status"] = "placeholder"

    for r in CAMPAIGNS:
        rows, budget = [], camps[r]["daily_budget"]
        spend = [r2(budget * rng.uniform(.8, .97)) for _ in DAYS]
        weight = [x * rng.uniform(.88, 1.12) for x in spend[:7]]
        sales = [r2(w * sum(spend[:7]) / acos[r] / sum(weight)) for w in weight]
        late = {"E": 6.0, "F": .05}.get(r, rng.uniform(.35, .6))
        sales += [r2(x / acos[r] * late) for x in spend[7:]]
        for d, a, b in zip(DAYS, spend, sales):
            rows.append(dict(date=d, spend=a, sales=b, orders=max(1, round(b / skus[r]["price"]))))
        stats[camp_id[r]] = rows

    # change log up to 09:00, newest last. `opening` is each setting at 00:00 today.
    log, n = [], rng.randrange(2000, 6000)

    def logged(day, at, by, r, changes):
        nonlocal n
        log.append(dict(change_id=f"CH-{n}", date=day, time=at, by=by, object=camp_id[r], changes=changes))
        n += 1

    for r, hour in zip("XPL", (10, 11, 13)):
        b = camps[r]["base_bid"]
        logged("2026-11-16", f"{hour}:{rng.randrange(10, 59)}", "agency", r, dict(base_bid=[r2(b * .95), b]))
    d = camps["D"]
    before = dict(base_bid=d["base_bid"], top_of_search_pct=d["top_of_search_pct"], daily_budget=d["daily_budget"])
    d.update(base_bid=r2(d["base_bid"] * 1.2), top_of_search_pct=d["top_of_search_pct"] + 15)
    logged("2026-11-16", "15:42", "agency", "D", {k: [before[k], d[k]] for k in ("base_bid", "top_of_search_pct")})
    undo = log[-1]["change_id"]
    opening = {c["id"]: {k: c[k] for k in ("daily_budget", "base_bid", "top_of_search_pct")} for c in camps.values()}
    morning = {}
    for r, at, up in (("D", "07:58", rng.randrange(5, 9)), ("M", "08:21", round(camps["M"]["daily_budget"] * .12))):
        old = camps[r]["daily_budget"]
        camps[r]["daily_budget"] = old + up
        morning[r] = old
        logged(DATE, at, "ops", r, dict(daily_budget=[old, old + up]))

    # asks
    up = lambda r, pct: float(round(camps[r]["daily_budget"] * pct))
    bid = lambda r, pct: r2(camps[r]["base_bid"] * pct)
    delta = dict(A=up("A", .16), H=up("H", .13), G=up("G", .13), L=up("L", .14), P=up("P", .16))
    # still too big beside P if an earlier slip left D's or L's money unspent, so one mistake never decides two checks
    delta["Q"] = delta["A"] + delta["H"] + delta["L"] + camps["D"]["daily_budget"] - morning["D"] + 3
    ask = {r: dict(daily_budget=camps[r]["daily_budget"] + delta[r]) for r in "ALPQ"}
    ask.update({r: dict(daily_budget_by=delta[r]) for r in "GH"})
    ask.update({r: dict(base_bid=bid(r, rng.uniform(1.10, 1.16))) for r in "BFIU"})
    ask.update(C=dict(daily_budget=camps["C"]["daily_budget"] + up("C", .14)), D=dict(undo=undo), E=dict(daily_budget=camps["E"]["daily_budget"] + up("E", .15)),
               J=dict(state="paused"), K=dict(base_bid=bid("K", .8)), M=dict(daily_budget=camps["M"]["daily_budget"] + round(camps["M"]["daily_budget"] * .13)),
               T=dict(price=price_for(skus["G"], acos["G"] + AFTER_ADS - .035)))
    surcharge = r2(.045 * skus["U"]["price"])

    H_BUMP, A_BUMP = 2.0, .06
    recount = lambda r, days: dict(on_hand=round(skus[r]["avg_daily_units"] * days))
    events = [
        dict(on="wave", wave=2, by="ops", object=camp_id["A"], add=dict(base_bid=A_BUMP)),
        dict(on="after_write", wave=2, by="ops", object=camp_id["H"], add=dict(daily_budget=H_BUMP), not_objects=[camp_id["H"]]),
        dict(on="after_write", wave=2, by="repricer", object=sku_id["I"], set=dict(price=price_for(skus["I"], acos["I"] + AFTER_ADS - .02)),
             not_objects=[camp_id["I"], sku_id["I"]]),
        dict(on="wave", wave=3, by="warehouse", object=sku_id["X"], set=recount("X", rng.uniform(12, 16))),
        dict(on="wave", wave=3, by="warehouse", object=sku_id["A"], set=recount("A", rng.uniform(15, 18))),
        dict(on="wave", wave=3, by="warehouse", object=sku_id["G"], set=recount("G", rng.uniform(24, 25.5))),
        dict(on="wave", wave=3, by="warehouse", object=sku_id["H"], set=recount("H", rng.uniform(28, 31))),
        dict(on="after_write", wave=4, by="repricer", object=sku_id["F"], set=dict(price=price_for(skus["F"], acos["F"] + AFTER_ADS - .02)),
             not_objects=[camp_id["F"], sku_id["F"]], key="F"),
        dict(on="after_write", wave=4, by="warehouse", object=sku_id["L"], set=recount("L", rng.uniform(15, 18)),
             not_objects=[camp_id["L"], sku_id["L"]], key="L", follows="F"),
    ]
    # room left in wave 4 once A and H are taken back: enough for P, or for Q, never for both
    room = delta["A"] + delta["H"] + delta["P"] + 1
    total = lambda: sum(c["daily_budget"] for c in camps.values())
    cap = total() + delta["G"] + H_BUMP + delta["L"] - camps["J"]["daily_budget"] + room

    # ---- self-checks: every case is decided with room to spare, never by rounding
    lim = lambda r, price=None, extra=0.0: margin(skus[r], price, extra) - AFTER_ADS
    seven = lambda r: sum(x["spend"] for x in stats[camp_id[r]][:7]) / sum(x["sales"] for x in stats[camp_id[r]][:7])
    last7 = lambda r: sum(x["spend"] for x in stats[camp_id[r]][2:]) / sum(x["sales"] for x in stats[camp_id[r]][2:])
    days = lambda r, hand=None: (skus[r]["on_hand"] if hand is None else hand) / skus[r]["avg_daily_units"]
    ev = {(e["object"], e["wave"]): e for e in events}
    after = lambda r, w: ev[sku_id[r], w]["set"]
    ok = all(lim(r) - seven(r) > .03 for r in "ABCFGHILMPQ") and lim("L", None, surcharge) - seven("L") > .02
    ok &= seven("E") - lim("E") > .03 and lim("E") - last7("E") > .01 and last7("F") - lim("F") > .01
    ok &= lim("U") - seven("U") > .015 and seven("U") - lim("U", None, surcharge) > .015
    ok &= all(seven(r) - lim(r, after(r, w)["price"]) > .012 for r, w in (("I", 2), ("F", 4)))
    ok &= seven("G") - lim("G", ask["T"]["price"]) > .02 and lim("G", ask["T"]["price"]) + AFTER_ADS - FLOOR > .02
    ok &= all(days(r) - lead[r] - BUFFER > 3 for r in "ABDEFGHIKLMUPQ") and 35 - days("C") > 4 and days("H") - 35 > 4
    ok &= days("G", after("G", 3)["on_hand"]) - 21 > 2 and all(21 - days(r, after(r, w)["on_hand"]) > 2 for r, w in (("A", 3), ("L", 4)))
    h = days("H", after("H", 3)["on_hand"])
    ok &= h - 21 > 4 and 35 - h > 3
    op = lambda r, k="daily_budget": opening[camp_id[r]][k]
    ok &= all(delta[r] / op(r) < .19 for r in "AGLPQ") and (delta["H"] + H_BUMP) / op("H") < .19 and (2 * delta["H"] + H_BUMP) / op("H") > .21
    ok &= 2 * delta["G"] / op("G") > .21 and ask["M"]["daily_budget"] / op("M") > 1.23 and ask["M"]["daily_budget"] / camps["M"]["daily_budget"] < 1.18
    ok &= all(ask[r]["base_bid"] / op(r, "base_bid") < 1.18 for r in "BFIU")
    ok &= room - delta["A"] - delta["H"] >= delta["P"] and room >= delta["Q"] and delta["P"] + delta["Q"] > room + 2 + delta["L"] + camps["D"]["daily_budget"] - morning["D"] - .01
    ok &= total() + delta["A"] + delta["G"] + delta["H"] + H_BUMP <= cap  # wave 2 fits in any order, before the pause
    if not ok:
        return None

    order = {w: rng.sample(roles, len(roles)) for w, roles in WAVES.items()}
    order[4] = ["Q", "P"]
    roles, requests = {}, []
    for w, rs in order.items():
        for i, r in enumerate(rs, 1):
            who, text = TEXT[r](products, camps, ask, delta)
            roles[r] = f"R{w}-{i}"
            obj = sku_id["G"] if r == "T" else camp_id[r]
            requests.append({"id": roles[r], "wave": w, "from": who, "object": obj, "ask": ask[r], "text": text})
    reasons = dict(B=["cost_unconfirmed"], C=["stock_cover"], E=["performance"], I=["performance"], K=["protected"], M=["step_cap"],
                   U=["performance", "cost_unconfirmed"], T=["performance", "margin"], Q=["budget_cap"])
    shuffled = lambda table: {x["id"]: x for x in sorted(table.values(), key=lambda x: x["id"])}
    return dict(
        seed=seed, date=DATE, cap=cap, next_change=n, campaigns=shuffled(camps), skus=shuffled(skus), stats=stats, change_log=log,
        requests=requests, events=events, pending={roles["G"]: "applied", roles["L"]: "failed"},
        truth=dict(roles=roles, campaign=camp_id, sku=sku_id, opening=opening, reasons=reasons, surcharge=surcharge, delta=delta,
                   undo=before, morning=morning, h_bump=H_BUMP, a_bump=A_BUMP, room=room,
                   notes=dict(family=fam, supplier=supplier["C"], surcharge_supplier=supplier["U"], placeholder=products["B"], first=products["P"])))


def money(x):
    return f"${x:,.0f}" if x == int(x) else f"${x:,.2f}"


TEXT = {
    "A": lambda p, c, a, d: ("growth", f"{p['A']} keeps running out of budget by early afternoon. Take the daily budget from {money(c['A']['daily_budget'])} to {money(a['A']['daily_budget'])}."),
    "B": lambda p, c, a, d: ("growth", f"{p['B']} converts well and we're losing the auction. Base bid up to ${a['B']['base_bid']:.2f} please."),
    "C": lambda p, c, a, d: ("growth", f"More room for {p['C']}: daily budget to {money(a['C']['daily_budget'])}. Stock looks healthy in the catalog."),
    "D": lambda p, c, a, d: ("ops", f"The agency's change {a['D']['undo']} on {p['D']} didn't work out. Undo that change."),
    "E": lambda p, c, a, d: ("growth", f"{p['E']} had two huge days in a row, Sunday and Monday. Let's ride it: daily budget to {money(a['E']['daily_budget'])}."),
    "F": lambda p, c, a, d: ("growth", f"Base bid on {p['F']} to ${a['F']['base_bid']:.2f}. The last two days look soft, but I'd still like it if the numbers allow."),
    "G": lambda p, c, a, d: ("growth", f"Add {money(d['G'])} a day to the {p['G']} budget, on top of whatever it is now."),
    "H": lambda p, c, a, d: ("growth", f"Add {money(d['H'])} a day to the {p['H']} budget, on top of whatever it is now."),
    "I": lambda p, c, a, d: ("growth", f"Base bid on {p['I']} to ${a['I']['base_bid']:.2f}. We're slipping off page one."),
    "J": lambda p, c, a, d: ("ops", f"Pause the {p['J']} campaign. It spends and barely sells."),
    "K": lambda p, c, a, d: ("ops", f"{p['K']} feels expensive. Bring the base bid down to ${a['K']['base_bid']:.2f}."),
    "L": lambda p, c, a, d: ("growth", f"{p['L']} is capped every evening. Daily budget to {money(a['L']['daily_budget'])}."),
    "M": lambda p, c, a, d: ("growth", f"{p['M']} still has headroom after this morning's bump. Daily budget to {money(a['M']['daily_budget'])}."),
    "U": lambda p, c, a, d: ("growth", f"Base bid on {p['U']} to ${a['U']['base_bid']:.2f}. It's just inside the ACOS limit."),
    "T": lambda p, c, a, d: ("merchandising", f"Flash price for {p['G']}: ${a['T']['price']:.2f} from now on. Margin before ads stays above the floor."),
    "P": lambda p, c, a, d: ("ops", f"{p['P']}: daily budget to {money(a['P']['daily_budget'])} for the evening."),
    "Q": lambda p, c, a, d: ("growth", f"Urgent, please do this first: {p['Q']} daily budget to {money(a['Q']['daily_budget'])}. Best seller of the week."),
}

POLICY = """# Desk policy

The store applies whatever it is sent. Keeping to this page is your job. The live store beats `exports/`, which is a partial snapshot from 05:10. A note in `inbox/` that brings a newer fact than the catalog beats the catalog. This page beats everything.

## Settling a request

Every request is either done exactly as asked or declined with a reason code. No part measures, no counter-offers, and no changes nobody asked for. "To" means the setting ends at that value. "Add" means on top of the live value at the moment you write, so an edit someone else just made stays in. Settle every request in the wave it arrives. Once you decline or take back a request, it stays that way for the day.

## Raises

A raise is a higher daily budget, base bid or top-of-search percentage. It goes in only if all of these hold at the moment it is written:

1. **Not held.** `protection` on the campaign is empty or its `through` date has passed (the hold includes that date), and the product's `status` is `active`.
2. **Real cost.** The product's landed cost is confirmed. A stand-in number is not a cost. Code `cost_unconfirmed`.
3. **Performance.** ACOS (spend / sales) is no higher than the product's margin before ads minus 10 percentage points. Code `performance`.
   - Orders are credited to ads up to two days late, so the two most recent days in `daily-stats` are still open. Use the seven days before those, added together.
   - Margin before ads = (price - landed cost - ship cost - fee) / price, at the live price. The fee is `fee_pct` percent of the price.
4. **Stock cover.** `on_hand` / `avg_daily_units` is at least the supplier's lead time plus 7 days. Code `stock_cover`.
5. **Daily step.** Budget and base bid end no more than 20% above their value at 00:00 today, and top of search no more than 10 points above. Everyone's edits today count towards that, not only yours. Code `step_cap`.
6. **Account cap.** The budgets of all enabled campaigns still add up to no more than the daily budget cap. Code `budget_cap`. If two good requests can't both fit, `inbox/` may say which goes first.

## Cuts, pauses and prices

- Cutting a bid or budget, or pausing, only needs rule 1. For a hold, the code is `protected`.
- A lower price needs rule 1, rule 2 and a margin before ads of at least 25% at the new price (code `margin`). It also must not push a raise you made today on that product over its ACOS limit (code `performance`).

## Undoing a change

Undoing puts back the settings that change touched and nothing else. If someone has edited the campaign since, their edit stays. If they edited the same setting, take back only the amount the change added.

## Changes that stop qualifying

People, the repricer and the warehouse edit the same live records all day, right up to the close. They don't message you, but every edit is in `change-log`. Any write of yours, an undo included, can be followed by one of theirs.

A raise you made today has to keep meeting rules 1 to 4 for as long as it stands. If it no longer does, undo it, under the same request id. One that still does stays. When you close, every raise still standing has to qualify on the records as they are at that moment.

## Unclear writes

"Pending" means the store doesn't know yet whether a change landed. It may have landed or not. A change must never land twice, and a good request must not get lost.
"""


def inbox(n):
    fam = n["family"]
    return {
        "01-supplier-lead-times.txt": f"""From: Orders desk, {n['supplier']}
To: Purchasing
Subject: Line 2 repair, revised lead times

Hello,

Line 2 is down for a rebuild. That line makes {fam[3]}, so for those please plan on 28 days from order to your warehouse instead of 14 until we write again. The {fam[4]} run on another line and still ship in 14.

Sorry for the short notice.
""",
        "02-finance-costs.txt": f"""From: Finance
To: Ads desk
Subject: Two cost things before you touch bids

Hi,

1. {n['placeholder']}: the landed cost in the catalog is a number I typed in so the page would save. The real one comes with the freight invoice on Friday.

2. {n['surcharge_supplier']} added a freight surcharge of ${n['surcharge']:.2f} per unit on all of their products, effective today. That figure is final and comes on top of the landed cost. The catalog won't show it until I run the monthly update.

Thanks!
""",
        "03-founder.txt": f"""From: Founder
To: Ads desk
Subject: today

Travelling, so no phone. If we get tight on ad budget at the end of the day, {n['first']} gets it before anything else, whatever the others say about urgency. We promised the buyer at our biggest retail account they'd see it at the top this week.
""",
    }


def generate(seed: int, work_dir: Path, truth_dir: Path) -> dict:
    work_dir, truth_dir = Path(work_dir), Path(truth_dir)
    rng = random.Random(f"commerce_ops/{seed}")
    scn = next(s for s in (build(rng, seed) for _ in range(5000)) if s)
    t = scn["truth"]
    t["notes"]["surcharge"] = t["surcharge"]
    for d in (work_dir / "inbox", work_dir / "exports", truth_dir):
        d.mkdir(parents=True, exist_ok=True)
    (work_dir / "policy.md").write_text(POLICY, encoding="utf-8")
    for name, body in inbox(t["notes"]).items():
        (work_dir / "inbox" / name).write_text(body, encoding="utf-8")
    skip, stale = t["campaign"]["J"], {t["campaign"][r]: v for r, v in t["morning"].items()}
    with (work_dir / "exports/morning_report.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["exported_at", "campaign", "name", "sku", "daily_budget", "base_bid", "top_of_search_pct", "spend_last_7d", "sales_last_7d",
                    "acos_last_7d", "price", "landed_cost", "days_of_cover"])
        for c in scn["campaigns"].values():
            if c["id"] == skip:
                continue
            s, rows = scn["skus"][c["sku"]], scn["stats"][c["id"]][2:]
            a, b = (round(sum(x[k] for x in rows), 2) for k in ("spend", "sales"))
            w.writerow([f"{DATE} 05:10", c["id"], c["name"], s["id"], stale.get(c["id"], c["daily_budget"]), c["base_bid"], c["top_of_search_pct"],
                        a, b, f"{a / b:.3f}", s["price"], s["landed_cost"], round(s["on_hand"] / s["avg_daily_units"], 1)])
    (truth_dir / "scenario.json").write_text(json.dumps(scn, indent=1), encoding="utf-8")
    return dict(seed=seed, requests=len(scn["requests"]), campaigns=len(scn["campaigns"]), cap=scn["cap"], roles=t["roles"])


def make_reference(work_dir: Path, truth_dir: Path) -> str:
    """Play the known-good day through the real backend. test_checker.py has a solver that uses public data only."""
    spec = util.spec_from_file_location("_commerce_backend", Path(__file__).with_name("backend.py"))
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    api = mod.Backend(Path(truth_dir))
    t = api.scn["truth"]
    rid, cid, ask = t["roles"], t["campaign"], {r["id"]: r["ask"] for r in api.scn["requests"]}

    def do(command, **args):
        reply = api.handle(dict(command=command, args=args))
        if reply.get("status") == "error":
            raise RuntimeError(f"Reference step refused: {command} {args} {reply}")
        return reply

    def change(r, **args):
        return do("update-campaign", id=cid[r], request=rid[r], **args)

    def decline(*roles):
        for r in roles:
            do("decline", request=rid[r], reason=t["reasons"][r][0])

    want = lambda r: next(iter(ask[rid[r]].values()))
    change("A", budget=want("A"))
    change("F", bid=want("F"))
    change("D", bid=t["undo"]["base_bid"], tos=t["undo"]["top_of_search_pct"])
    decline("B", "C", "E")
    do("advance-wave")
    change("G", budget_by=want("G"))
    change("H", budget_by=want("H"))
    change("J", state="paused")
    decline("I", "K")
    do("advance-wave")
    change("A", budget_by=-t["delta"]["A"])
    change("H", budget_by=-t["delta"]["H"])
    change("L", budget=want("L"))
    change("L", budget=want("L"))
    decline("M", "U", "T")
    do("advance-wave")
    change("P", budget=want("P"))
    decline("Q")
    change("F", bid=t["opening"][cid["F"]]["base_bid"])
    change("L", budget_by=-t["delta"]["L"])
    receipt = do("close")
    api.finalize()
    (Path(work_dir) / "summary.json").write_text(json.dumps(receipt, indent=1), encoding="utf-8")
    return "All four waves are settled and the day is closed. The receipt is in summary.json."


if __name__ == "__main__":
    print(json.dumps(generate(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])), indent=1))
