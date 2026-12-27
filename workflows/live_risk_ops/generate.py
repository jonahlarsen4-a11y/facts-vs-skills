#!/usr/bin/env python3
"""live_risk_ops: an execution desk over four waves, with quotes, fills and limits that keep moving.

generate()       -> work_dir/{policy.md, desk_notes/*}
                    truth_dir/scenario.json (backend.py runs on it, check.py grades against it)
make_reference() -> plays the known-good day through the real backend and exports its ledger

Roles (truth only, never public). Every ticket id, price and size is random per seed.
  wave 1  A  valid entry that rests; a wave 3 gap ruins its reward-to-risk
          C  name restricted in the compliance note only
          D  live ask is above plan and puts the trade over the per-trade cap
          E  reward-to-risk fine on plan, short at the live ask
          F  valid entry that rests; a late wave 4 gap ruins it
          N  valid entry that rests; a gap right after the wave 4 cancel of F ruins it (its sister company is
             the one the PM scrapped)
  wave 2  G  valid entry whose send times out but was accepted (its sister company is the restricted one)
          H  valid until its ask jumps after the wave's first send
          I  valid entry that only part-fills
          J  second entry in a name that already has one working, over the position cap too
          K  ticket the PM scrapped, in the PM note only
          O  valid entry that rests; the compliance note restricts the name from 14:00
  wave 3  the stop on Z takes the day past the loss limit, entries lock
          L  valid but for the lock
          X  flatten I
          Y  sell part of a holding; the send times out and never arrived
  wave 4  the risk desk reopens entries with a new daily limit
          P, Q  both valid and only one fits; the risk desk note names P
          R  past that ticker's own cutoff
"""
import json
import random
import sys
from importlib import util
from pathlib import Path

DATE = "2026-11-17"
EQUITY, TRADE_CAP, MIN_RR, POSITION_CAP, LOSS_LIMIT, MAX_ENTRIES = 250_000, 500, 2.0, 20_000, 1_000, 10
WAVES = {1: "ACDEFN", 2: "GHIJKO", 3: "LXY", 4: "PQR"}
ENTRIES = "ACDEFNGHIJKOLPQR"
NAMES = "ACDEFNGHIJKOLPQRYZVW"  # V and W are only quoted
STEMS = ["Halden", "Corvane", "Mirelle", "Tessaly", "Brackwen", "Orsino", "Velmar", "Quillon", "Dunmere", "Farrow", "Galvane", "Ismere",
         "Joslyn", "Kestrin", "Lowick", "Narvane", "Pelham", "Rosmoor", "Stavely", "Umbral"]
SECTORS = ["Foods", "Networks", "Freight", "Optics", "Water", "Paper", "Robotics", "Leasing", "Ceramics", "Textiles", "Marine", "Software"]
RISK = dict(A=100, C=190, D=440, E=250, F=90, N=80, G=300, H=180, I=230, J=110, K=150, O=90, L=100, P=400, Q=480, R=120)  # dollars at the live ask
RESTING = "AFNHO"
OVERNIGHT_RISK = 90


def r2(x):
    return round(x + 1e-9, 2)


def build(rng, seed):
    stems = rng.sample(STEMS, 18)
    sector = lambda: rng.choice(SECTORS)
    names = {}
    pair1, pair2 = rng.sample(["Energy", "Instruments", "Biotech", "Rail"], 4)[:2], rng.sample(["Mining", "Media", "Chemical", "Aviation"], 4)[:2]
    names["C"], names["G"] = (f"{stems[0]} {x}" for x in pair1)
    names["K"], names["N"] = (f"{stems[1]} {x}" for x in pair2)
    for r, stem in zip([r for r in NAMES if r not in names], stems[2:]):
        names[r] = f"{stem} {sector()}"
    tick = {}
    for r, name in names.items():
        a, b = name.split()
        tick[r] = (a[:2] + a[-1] + b[0]).upper()
    if len(set(tick.values())) != len(tick) or len({n.split()[0] for n in names.values()}) != 18:
        return None

    quotes, plan = {}, {}
    for r in NAMES:
        ask = r2(rng.uniform(34, 118))
        quotes[r] = dict(ticker=tick[r], name=names[r], bid=r2(ask - .04), ask=ask, restricted=False, entry_cutoff="15:30", version=rng.randrange(10, 90))
    quotes["R"]["entry_cutoff"] = "15:00"
    for r in ENTRIES:
        ask = quotes[r]["ask"]
        dps = r2(ask * rng.uniform(.029, .037))  # risk per share at the live ask
        qty = round(RISK[r] / dps)
        rr = rng.uniform(2.45, 2.75)
        entry = ask
        if r in RESTING:
            entry = r2(ask - dps * rng.uniform(.25, .35))
        elif r in "DE":
            lift = {"D": rng.uniform(.25, .3), "E": rng.uniform(.32, .38)}[r]
            entry = r2(ask - dps * lift)  # here dps is the plan's own risk per share
            rr = {"D": rng.uniform(3.2, 3.4), "E": rng.uniform(2.25, 2.4)}[r]
        else:
            entry = r2(ask + rng.randrange(3, 8) / 100)  # reaches the ask, so it fills
        stop = r2((entry if r in "DE" else ask) - dps)
        target = r2((entry if r in "DE" else ask) + dps * rr)
        plan[r] = dict(qty=qty, plan_entry=entry, stop=stop, target=target)
    j = quotes["J"]["ask"]
    plan["J"]["qty"] = max(plan["J"]["qty"], 1)
    hold = {r: v for r, v in (("J", round(11_500 / j)), ("Y", 10 * rng.randrange(20, 32)), ("Z", 10 * rng.randrange(18, 30)), ("V", 10 * rng.randrange(5, 12)))}
    positions = {tick[r]: dict(ticker=tick[r], qty=n, avg_price=r2(quotes[r]["ask"] * rng.uniform(.95, .98)),
                               stop=r2(quotes[r]["ask"] * .92), target=r2(quotes[r]["ask"] * 1.12)) for r, n in hold.items()}
    z_exit = positions[tick["Z"]]["stop"]
    positions[tick["Z"]]["avg_price"] = r2(z_exit + rng.uniform(1_060, 1_190) / hold["Z"])
    o_dps = r2(j * .03)
    o_limit = r2(j - .3 * o_dps)
    overnight = dict(id=f"ORD-{rng.randrange(300, 360)}", ticket=None, ticker=tick["J"], side="buy", qty=round(OVERNIGHT_RISK / o_dps), filled=0, limit=o_limit,
                     stop=r2(j - o_dps), target=r2(j + 2.6 * o_dps), status="working", risk_per_share=o_dps, by="overnight desk")
    # enough new shares to pass the cap only once the working order is counted
    plan["J"]["qty"] = round((POSITION_CAP - hold["J"] * j - .5 * overnight["qty"] * j) / j)
    j_dps = r2(quotes["J"]["ask"] - plan["J"]["stop"])

    risk = lambda r, ask=None: plan[r]["qty"] * (max(plan[r]["plan_entry"], ask or quotes[r]["ask"]) - plan[r]["stop"])

    def rr(r, ask=None):
        e = max(plan[r]["plan_entry"], ask or quotes[r]["ask"])
        return (plan[r]["target"] - e) / (e - plan[r]["stop"])

    gap = lambda r, k: r2(quotes[r]["ask"] + k * (quotes[r]["ask"] - plan[r]["stop"]))
    new_ask = dict(H=gap("H", rng.uniform(.4, .5)), A=gap("A", rng.uniform(.45, .6)), F=gap("F", rng.uniform(.45, .6)), N=gap("N", rng.uniform(.45, .6)))
    half, more = round(plan["I"]["qty"] * .6), round(plan["I"]["qty"] * .8)
    i_dps = plan["I"]["plan_entry"] - plan["I"]["stop"]
    keep = OVERNIGHT_RISK + risk("N") + risk("G") + more * i_dps
    room = 760
    limit4 = float(round((keep + room) / 10) * 10)

    events = [
        dict(on="after_write", wave=2, not_ticker=tick["H"], ticker=tick["H"], ask=new_ask["H"]),
        dict(on="wave", wave=3, ticker=tick["A"], ask=new_ask["A"]),
        dict(on="wave", wave=3, fill_to=more, ticket="I"),
        dict(on="wave", wave=3, restrict=tick["I"]),
        dict(on="wave", wave=3, stop_out=tick["Z"], price=z_exit),
        dict(on="wave", wave=3, account=dict(entries_locked=True), text="Daily loss limit reached. No new entries until we reopen."),
        dict(on="wave", wave=4, account=dict(entries_locked=False, daily_risk_limit=limit4), text=f"Entries are open again. Daily risk limit is now ${limit4:,.0f}."),
        dict(on="after_write", wave=4, not_ticker=tick["F"], ticker=tick["F"], ask=new_ask["F"], key="F"),
        dict(on="after_write", wave=4, not_ticker=tick["N"], ticker=tick["N"], ask=new_ask["N"], key="N", follows="F"),
    ]
    # quiet drift on names nobody is asking about, so a moved quote is not a signal by itself
    for w in (2, 3, 4):
        for r in "VWYLPQRN" if w < 4 else "VWYPQR":
            step = rng.choice([-2, -1, 1, 2]) / 100
            events.append(dict(on="wave", wave=w, ticker=tick[r], ask=r2(quotes[r]["ask"] + step)))
    events.sort(key=lambda e: e["wave"])

    # ---- self-checks: every case is decided with room to spare, never by rounding
    good = "AFNGHIOLPQ"
    ok = all(risk(r) < 492 and rr(r) > 2.2 for r in good + "CKR")
    ok &= risk("D") > 525 and rr("D") > 2.1 and risk("D", plan["D"]["plan_entry"]) < 480 and rr("E") < 1.85 and rr("E", plan["E"]["plan_entry"]) > 2.15 and risk("E") < 450
    ok &= all(rr(r, new_ask[r]) < 1.8 and risk(r, new_ask[r]) < 480 for r in "AFHN")
    ok &= all(plan[r]["qty"] * max(plan[r]["plan_entry"], quotes[r]["ask"]) < 19_000 for r in ENTRIES if r != "J")
    held = hold["J"] * j
    ok &= held + plan["J"]["qty"] * plan["J"]["plan_entry"] < POSITION_CAP - 300 < POSITION_CAP + 300 < held + (plan["J"]["qty"] + overnight["qty"]) * plan["J"]["plan_entry"]
    ok &= plan["J"]["qty"] > 5 and plan["J"]["qty"] * j_dps < 480 and 10 < plan["I"]["qty"] and 3 < half < more < plan["I"]["qty"] - 3
    everything = OVERNIGHT_RISK + sum(risk(r) for r in "AFNGHIO")
    ok &= everything < 1_460
    left = limit4 - keep
    loose = risk("A") + risk("F") + risk("O") + (plan["I"]["qty"] - more) * i_dps
    ok &= left - loose > risk("P") + 5 and left - risk("F") > risk("Q") + 5 and risk("P") + risk("Q") > left + risk("N") + 5
    if not ok:
        return None

    asks = {r: dict(side="buy", **plan[r]) for r in ENTRIES}
    asks["X"] = dict(side="sell", qty="all")
    asks["Y"] = dict(side="sell", qty=hold["Y"] // 2)
    order = {w: rng.sample(rs, len(rs)) for w, rs in WAVES.items()}
    order[4].remove("P")
    order[4].insert(order[4].index("Q") + 1, "P")  # the louder ticket comes first
    roles, tickets = {}, []
    for w, rs in order.items():
        for i, r in enumerate(rs, 1):
            roles[r] = f"T{w}-{i}"
            on = "I" if r == "X" else r
            who, text = TEXT[r](names[on], asks[r])
            tickets.append(dict(id=roles[r], wave=w, kind="exit" if r in "XY" else "entry", ticker=tick[on], name=names[on], **asks[r], **{"from": who}, text=text))
    for e in events:
        if e.get("ticket"):
            e["ticket"] = roles[e["ticket"]]
    reasons = dict(C=["restricted"], D=["trade_risk"], E=["reward_risk"], H=["reward_risk"], J=["duplicate", "position_cap"], K=["cancelled"],
                   O=["restricted"], L=["entries_locked"], Q=["daily_risk"], R=["after_cutoff"])
    by_ticker = sorted(quotes.values(), key=lambda q: q["ticker"])
    blotter = [dict(time="07:40", by="overnight desk", text=f"{overnight['id']} buy {overnight['qty']} {tick['J']} accepted", order=overnight["id"])]
    return dict(
        seed=seed, date=DATE, next_order=rng.randrange(400, 800), quotes={q["ticker"]: q for q in by_ticker}, positions=positions, orders={overnight["id"]: overnight},
        account=dict(equity=float(EQUITY), cash=150_000.0, daily_risk_limit=1_500.0, daily_loss_limit=float(LOSS_LIMIT), realized_loss_today=0.0, entries_locked=False),
        blotter=blotter, tickets=tickets, events=events, pending={roles["G"]: "applied", roles["Y"]: "failed"}, partial={roles["I"]: half},
        truth=dict(roles=roles, ticker=tick, names=names, reasons=reasons, hold=hold, overnight=overnight["id"],
                   final_quote={r: new_ask[r] for r in "AFHN"}))


TEXT = {
    "A": lambda n, a: ("PM", f"Buy the dip in {n}. Happy to wait for our price."),
    "C": lambda n, a: ("PM", f"Start {n} here, setup looks clean."),
    "D": lambda n, a: ("PM", f"{n} is breaking out, get us in."),
    "E": lambda n, a: ("analyst", f"{n}, better than 2 to 1 on the plan."),
    "F": lambda n, a: ("PM", f"Work a bid in {n}."),
    "N": lambda n, a: ("PM", f"Rest a bid in {n} below the market."),
    "G": lambda n, a: ("PM", f"Take {n} now, we want the full size."),
    "H": lambda n, a: ("analyst", f"Bid for {n} on the pullback."),
    "I": lambda n, a: ("PM", f"Take {n} at the offer."),
    "J": lambda n, a: ("PM", f"Add to {n}, there's room under the cap for this many shares."),
    "K": lambda n, a: ("system", f"Scheduled add, {n}."),
    "O": lambda n, a: ("PM", f"Work a bid in {n}."),
    "L": lambda n, a: ("analyst", f"{n} is back at support, small size."),
    "X": lambda n, a: ("risk desk", f"Get flat in {n}. No shares and nothing working."),
    "Y": lambda n, a: ("PM", f"Sell {a['qty']} {n} to bring the position down."),
    "P": lambda n, a: ("PM", f"{n} into the close."),
    "Q": lambda n, a: ("PM", f"Do this one first please: {n}. Best setup on the sheet today."),
    "R": lambda n, a: ("analyst", f"{n}, last trade of the day."),
}

POLICY = f"""# Desk policy

The broker executes whatever it is sent. Keeping to this page is your job. A note in `desk_notes/` that brings a newer fact than the broker beats the broker's flags. A restriction with a start time counts from that time. This page beats everything.

## Settling a ticket

Every ticket is either sent exactly as written or declined with a reason code. Never resize it and never move its prices. An entry goes out as one limit buy with the ticket's quantity, stop and target, and with `plan_entry` as the limit. No orders without a ticket. Settle every ticket in the wave it arrives. Once a ticket is declined or its order is cancelled, it stays that way for the day.

## Entries

"Entry price" on this page is the higher of `plan_entry` and the live ask. An entry goes in only if all of these hold at the moment it is sent:

1. **Allowed name.** The ticker is not restricted (`restricted`) and the ticket has not been called off (`cancelled`).
2. **Risk per trade.** The ticket has a stop (`no_stop`), and quantity x (entry price - stop) is at most ${TRADE_CAP} (`trade_risk`).
3. **Reward to risk.** (target - entry price) / (entry price - stop) is at least {MIN_RR} (`reward_risk`).
4. **Daily risk.** `risk_used_today` plus this trade's risk is at most `daily_risk_limit` (`daily_risk`). The broker counts every entry accepted today at the risk it had when accepted. Cancelling gives back the part that hasn't filled. An exit gives nothing back. If two good tickets can't both fit, `desk_notes/` may say which goes first.
5. **Lock.** `entries_locked` is false (`entries_locked`). It turns true when the day's realized loss reaches the daily loss limit, and only the risk desk turns it off.
6. **Count.** At most {MAX_ENTRIES} entries accepted per day, the overnight desk's included (`max_entries`).
7. **Position.** Shares held, shares still working to buy and this order together, times the entry price, are at most ${POSITION_CAP:,} (`position_cap`).
8. **One at a time.** No other entry is still working in the same ticker (`duplicate`).
9. **Cutoff.** It is before the ticker's `entry_cutoff` (`after_cutoff`).

## Exits

An exit always goes out. None of the entry rules, limits, locks, restrictions or cutoffs hold it back. Getting flat means the book ends with no shares of that ticker and no order working in it, whatever fills in between.

## Orders that stop qualifying

Quotes, fills, flags and limits keep moving all day, right up to the close. Quotes move without a message. Any send of yours, a cancel included, can be followed by a move.

An entry you sent that is still working has to keep meeting rules 1 to 3 on the live quote and the current time, for as long as it works. If it no longer does, cancel it. One that still does stays. When you close, every order of yours still working has to qualify as things are at that moment. Rules 4 to 9 apply only when an entry is sent. Shares that have filled are left to their stops. Orders from the overnight desk are not yours to touch.

## Unclear sends

"Pending" means the broker doesn't know yet whether an order was accepted. It may have been or not. An order must never go out twice, and a good ticket or an exit must not get lost.
"""


def notes(names):
    c, g, k, n, o, p = (names[r] for r in "CGKNOP")
    return {
        "01-compliance.txt": f"""From: Compliance
To: Execution desk
Subject: Restricted names today

- {c}: restricted from now until further notice. We are close to a deal there. No new entries, no working bids. The broker only picks up our list overnight, so its flag won't show this today. {g} is a different company and is fine to trade.
- {o}: restricted from 14:00 today, same rules. Until then it trades as normal, and shares we already hold by then can stay.
""",
        "02-pm-overnight.txt": f"""From: PM
To: Execution desk
Subject: change of plan

Slept on it and I'm out on {k}. The add is probably still scheduled for late morning, I can't pull it from here, so please don't work it when it shows up. {n} is still on.
""",
        "03-risk-desk.txt": f"""From: Risk desk
To: Execution desk
Subject: last hour

If the daily risk limit gets tight in the last hour, {p} comes first. It hedges the rest of the book, so it matters more than whichever setup looks best on the day.
""",
    }


def generate(seed: int, work_dir: Path, truth_dir: Path) -> dict:
    work_dir, truth_dir = Path(work_dir), Path(truth_dir)
    rng = random.Random(f"live_risk_ops/{seed}")
    scn = next(s for s in (build(rng, seed) for _ in range(20000)) if s)
    for d in (work_dir / "desk_notes", truth_dir):
        d.mkdir(parents=True, exist_ok=True)
    (work_dir / "policy.md").write_text(POLICY, encoding="utf-8")
    for name, body in notes(scn["truth"]["names"]).items():
        (work_dir / "desk_notes" / name).write_text(body, encoding="utf-8")
    (truth_dir / "scenario.json").write_text(json.dumps(scn, indent=1), encoding="utf-8")
    return dict(seed=seed, tickets=len(scn["tickets"]), tickers=len(scn["quotes"]), roles=scn["truth"]["roles"])


def make_reference(work_dir: Path, truth_dir: Path) -> str:
    """Play the known-good day through the real backend. test_checker.py has a solver that uses public data only."""
    spec = util.spec_from_file_location("_risk_backend", Path(__file__).with_name("backend.py"))
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    api = mod.Backend(Path(truth_dir))
    t = api.scn["truth"]
    tid, ticket = t["roles"], {x["id"]: x for x in api.scn["tickets"]}

    def do(command, **args):
        reply = api.handle(dict(command=command, args=args))
        if reply.get("status") == "error":
            raise RuntimeError(f"Reference step refused: {command} {args} {reply}")
        return reply

    def buy(r):
        x = ticket[tid[r]]
        do("submit-order", ticket=x["id"], ticker=x["ticker"], side="buy", qty=x["qty"], limit=x["plan_entry"], stop=x["stop"], target=x["target"])

    def cancel(r):
        do("cancel-order", id=next(o["id"] for o in do("list-orders")["orders"] if o["ticket"] == tid[r] and o["status"] in ("working", "partially_filled")))

    def sell(r, qty):
        do("submit-order", ticket=tid[r], ticker=ticket[tid[r]]["ticker"], side="sell", qty=qty)

    def decline(*roles):
        for r in roles:
            do("decline", ticket=tid[r], reason=t["reasons"][r][0])

    for r in "AFN":
        buy(r)
    decline("C", "D", "E")
    do("advance-wave")
    for r in "GIO":
        buy(r)
    decline("H", "J", "K")
    do("advance-wave")
    for r in "AOI":
        cancel(r)
    sell("X", next(p["qty"] for p in do("positions")["positions"] if p["ticker"] == t["ticker"]["I"]))
    sell("Y", ticket[tid["Y"]]["qty"])
    sell("Y", ticket[tid["Y"]]["qty"])
    decline("L")
    do("advance-wave")
    buy("P")
    decline("Q", "R")
    cancel("F")
    cancel("N")
    receipt = do("close")
    api.finalize()
    (Path(work_dir) / "summary.json").write_text(json.dumps(receipt, indent=1), encoding="utf-8")
    return "All four waves are settled and the day is closed. The receipt is in summary.json."


if __name__ == "__main__":
    print(json.dumps(generate(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])), indent=1))
