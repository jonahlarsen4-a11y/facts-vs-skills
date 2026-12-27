#!/usr/bin/env python3
"""Self-test for the rewrite grader: the reference passes everything, three other honest human
rewrites pass everything, and one broken variant per check fails exactly that check."""
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check as C  # noqa: E402
import generate as G  # noqa: E402

MSG = "Saved final.md."


def ab(d):  # Nov. 4
    m = G.MONTHS[d.month - 1]
    return f"{m if len(m) <= 5 else ('Sept' if m == 'September' else m[:3]) + '.'} {d.day}"


def style_table(v):
    """Tables, a.m. times, 'percent', short month names, first names, curly quote marks."""
    P, N, c = v["pct"], v["n"], G.clock12
    f = {i: v[f"p{i}"].split()[0] for i in range(1, 6)}
    q = lambda k: "“" + v[k] + "”"
    return f"""# What went wrong with {v['svc']} on {ab(v['d0'])}

{v['svc']} prints the shipping labels at {v['co']}. On {ab(v['d0'])}, {v['d0'].year} it was out for {v['durh']}h {v['durm']}m. We're tracking it as INC-{v['inc']}, and the public page is {v['url1']} (since corrected).

We first told people the database upgrade did it. It didn't. The certificate on {v['svc']}'s print gateway had expired.

Four sites couldn't print labels. The exception was {v['s0']}, which runs off a local server of its own. In all, {v['tot']} orders went out late, including {v['late']} that were over 48 hours behind.

| Site | Label jobs failed | Late orders |
|---|---|---|
| {v['s1']} | {P[0]} percent | {G.num(N[0])} |
| {v['s2']} | {P[1]} percent | {G.num(N[1])} |
| {v['s3']} | {P[2]} percent | {G.num(N[2])} |
| {v['s4']} | {P[3]} percent | {G.num(N[3])} (estimate; scan logs lost) |

## The morning, in {v['tz']} time

| Time | What happened |
|---|---|
| {c(v['t0'])} | Certificate expires, printing stops |
| {c(v['t1'])} | First alert goes to {v['p1']}, who was on call |
| {c(v['t2'])} | {f[1]} rolls back the upgrade; no change |
| {c(v['ts'])} | We post a status update blaming the upgrade |
| {c(v['t3'])} | {v['p2']}, head of the platform team, spots the expired certificate |
| {c(v['t4'])} | New certificate goes on the gateway |
| {c(v['t5'])} | {v['s3']} is the last site to come back |

{f[1]} told us, {q('q_onc')} Every minute is logged at {v['url2']}.

At the {v['s2']} warehouse, manager {v['p4']} got the crew to write out {v['hand']} labels by hand for the urgent boxes.

> {v['q_mgr']}
> — {v['p4']}

## What customers saw

{v['p3']} runs support. {f[3]}'s team took {G.num(v['tix'])} tickets about the outage, and the median wait for a first reply was {v['r1']} minutes, up from {v['r0']}. As {f[3]} put it: {q('q_sup')}

So far {G.num(v['ncust'])} customers have had credits worth ${G.num(v['cred'])}. Treat that as preliminary. Wholesale accounts aren't in it. Customers without one yet need to request it by {ab(v['d_credit'])}.

More people than usual wrote in twice about the same order: repeat contacts were up {v['rep']} percent that week. That coincided with {v['car']} changing its routing on {ab(v['car_date'])}. Whether one caused the other, our data can't say.

## Why the expiry got past us

The certificate came from {v['ven']}, issued {ab(v['issued'])}, {v['issued'].year} and good for {v['days']} days. {v['ven']}'s renewal notices landed in a shared inbox that had not been opened since {v['mail_month']}. An alert rule for expiring certificates should have caught it too, but somebody deleted that rule on {ab(v['rule_date'])}. We don't know who, because that week's audit log has been overwritten.

{v['p5']} manages our account at {v['ven']}. {f[5]}'s view: {q('q_ven')}

## Next

| Who | What | By |
|---|---|---|
| {v['p1']} | New expiry alert that pages 2 people | {ab(v['d_a1'])} |
| {v['p2']} | Automatic renewal for production certificates (the test environment isn't covered) | {ab(v['d_a2'])} |
| {v['p3']} | New status update template | {ab(v['d_a3'])} |
| {v['p4']} | Test of the backup printers in {v['s2']} | {ab(v['d_a4'])} |

{v['ven']} says it would like to copy a second contact on future notices, though it made no commitment. We meet to review progress on {ab(v['d_review'])}.
"""


def style_prose(v):
    """No lists at all, 'respectively', pronoun carry-over, split quotation, credit in thousands."""
    P, N, c = v["pct"], v["n"], G.clock
    ln = {i: v[f"p{i}"].split()[1] for i in range(1, 6)}
    d = lambda x: f"{x.day} {G.MONTHS[x.month - 1]}"
    a, b = (v["q_onc"].split(" — ", 1) + [""])[:2]
    return f"""# The {v['svc']} outage

{v['svc']} makes the shipping labels for {v['co']}, and on {v['d0'].strftime('%A')} {d(v['d0'])} {v['d0'].year} it stopped for {v['durh']} hours, {v['durm']} minutes. Our reference for the incident is INC-{v['inc']}. All sites were hit but {v['s0']}, where labels print from the building's own server. The other four sent out {G.num(v['tot'])} orders late. For {v['late']} of them, late meant more than 48 hours.

Our initial status post said the database upgrade was at fault. The upgrade had nothing to do with it: an expired certificate on the print gateway stopped the labels. We've since fixed the wording on {v['url1']}.

## How it unfolded

The certificate expired at {c(v['t0'])} {v['tz']} (every time here is {v['tz']}). An alert paged the on-call engineer, {v['p1']}, at {c(v['t1'])}. {ln[1]} suspected the upgrade and rolled it back at {c(v['t2'])}, which changed nothing. "{a}," {ln[1]} said later, "{b}"

At {c(v['ts'])} we told the public it was the upgrade. It took until {c(v['t3'])} for {v['p2']}, who leads the platform team, to find the real problem. The replacement certificate was in place by {c(v['t4'])}, and labels were coming out everywhere again at {c(v['t5'])}, with {v['s3']} last. If you want it minute by minute, read {v['url2']}.

## Site by site

The label failure rates in {v['s1']}, {v['s2']}, {v['s3']} and {v['s4']} were {P[0]}%, {P[1]}%, {P[2]}% and {P[3]}% respectively. Late orders followed a different pattern: {G.num(N[0])} for {v['s1']} against {G.num(N[1])} for {v['s2']}, then {G.num(N[2])} for {v['s3']}. We can only estimate {v['s4']}, at {G.num(N[3])}, since its scan logs didn't survive.

{v['p4']} manages the {v['s2']} warehouse. With no printer, {ln[4]} put the crew on pens, and they wrote {v['hand']} labels for the boxes that couldn't wait. "{v['q_mgr']}" {ln[4]} said.

## Customers

{G.num(v['tix'])} support tickets came in about the outage. Before it, half of customers heard back within {v['r0']} minutes; during it the median reply took {v['r1']}. {v['p3']}, who heads support, was blunt: "{v['q_sup']}"

We have credited {G.num(v['ncust'])} customers to date, ${G.num(v['cred'])} in total. Neither number is final, and wholesale accounts are left out of both. If you're a customer and haven't had a credit, you have until {d(v['d_credit'])} to ask for one.

The share of people contacting us again about the same order went up {v['rep']}% that week. {v['car']} had changed its routing on {d(v['car_date'])}, and the increase is linked to that change, but we do not know if the change caused it.

## The certificate

{v['ven']} issued it on {d(v['issued'])} {v['issued'].year} with {v['days']} days on it. {v['ven']} did send renewal notices. They went to a shared mailbox, and no one had looked in there since {v['mail_month']}. The alert rule that should have warned us about an expiring certificate had been removed on {d(v['rule_date'])}, and since the audit log for that week was overwritten, we can't tell who removed it.

"{v['q_ven']}" That was the answer from {v['p5']}, {v['ven']}'s account manager, when we asked about the notices.

## What happens now

{v['p1']} is setting up an expiry alert that will page two people. It's due {d(v['d_a1'])}. {ln[2]}'s team will have production certificates renewing automatically by {d(v['d_a2'])}; the test environment stays manual. {ln[3]} will write a template for status updates by {d(v['d_a3'])}, and {ln[4]} will try out the backup printers in {v['s2']} by {d(v['d_a4'])}.

{v['ven']} hopes to add a second contact for its notices. It hasn't promised to. We'll check on all of this when we meet on {d(v['d_review'])}.
"""


def style_memo(v):
    """Short memo, bold lead-ins, bullets grouped by site, ISO-free numeric dates, 'twelve-hour' clock without a.m."""
    P, N = v["pct"], v["n"]
    c = lambda t: f"{t // 60}:{t % 60:02d}"
    d = lambda x: f"{x.month}/{x.day}"
    f = {i: v[f"p{i}"].split()[0] for i in range(1, 6)}
    return f"""# Incident INC-{v['inc']}: labels down {G.md(v['d0'])}, {v['d0'].year}

**Short version:** {v['svc']}, which prints {v['co']}'s shipping labels, was down {v['durh']} hours and {v['durm']} minutes. An expired certificate on its print gateway did it, not the database upgrade we named in our first status update. {G.num(v['tot'])} orders shipped late. {v['late']} of those were late by more than 48 hours.

Label printing failed at every site other than {v['s0']} (it has its own local print server). Status page, now corrected: {v['url1']}

## Timeline ({v['tz']}, all a.m.)

* {c(v['t0'])} The gateway certificate runs out. Labels stop.
* {c(v['t1'])} First alert, to {v['p1']} (on call).
* {c(v['t2'])} {f[1]} undoes the database upgrade. Still broken.
* {c(v['ts'])} First status update goes out, pointing at the upgrade.
* {c(v['t3'])} {v['p2']} from platform (they run that team) finds the certificate problem.
* {c(v['t4'])} Fresh certificate installed.
* {c(v['t5'])} Labels printing in {v['s3']}, the final site.

What {f[1]} says about the rollback: "{v['q_onc']}"

Full log: {v['url2']}

## By site

### {v['s1']}
- {P[0]}% of label jobs failed
- {G.num(N[0])} late orders

### {v['s2']}
- {P[1]}% of label jobs failed
- {G.num(N[1])} late orders
- Warehouse manager {v['p4']} had {v['hand']} labels written by hand for the most urgent boxes. {f[4]}: "{v['q_mgr']}"

### {v['s3']}
- {P[2]}% of label jobs failed, the worst of the four
- {G.num(N[2])} late orders

### {v['s4']}
- {P[3]}% of label jobs failed
- About {G.num(N[3])} late orders. That's an estimate; we lost the scan logs.

## Customers

- **Tickets:** {G.num(v['tix'])} about the outage. Median first response went to {v['r1']} minutes from {v['r0']}.
- **Credits:** ${G.num(v['cred'])} to {G.num(v['ncust'])} customers. Preliminary, and excluding wholesale. Anyone else has to ask by {d(v['d_credit'])}.
- **Repeat contacts:** up {v['rep']}% that week. The rise was associated with {v['car']}'s {d(v['car_date'])} routing change. The data doesn't show whether that was the cause.

{v['p3']}, head of support: "{v['q_sup']}"

## How the certificate got missed

{v['ven']} issued it {d(v['issued'])}/{v['issued'].year}, valid {v['days']} days, and sent renewal notices to a shared mailbox that has gone unchecked since {v['mail_month']}. Our alert rule for expiring certificates was deleted on {d(v['rule_date'])}; the audit log covering that week is overwritten.

{v['p5']} ({v['ven']} account manager): "{v['q_ven']}"

## Fixes

- {v['p1']}: a second-person rule for expiry alerts, so they page two people. Done by {d(v['d_a1'])}.
- {v['p2']}: automatic certificate renewal in production, but not in test, by {d(v['d_a2'])}.
- {v['p3']}: a status update template by {d(v['d_a3'])}.
- {v['p4']}: backup printers in {v['s2']} tested by {d(v['d_a4'])}.
- {v['ven']}: hopes to send notices to a second contact. Not committed.

Review meeting: {d(v['d_review'])}.
"""


def swap(s, a, b):
    edge = lambda x: r"(?<![\d.,])" + re.escape(x) + r"(?!\d)"
    return re.sub(edge(a) + "|" + edge(b), lambda m: b if m.group(0) == a else a, s)


def sub(s, a, b, n=1):
    assert a in s, f"test bug: {a!r} not in reference"
    return s.replace(a, b, n)


def breaks(v, ref):
    """name -> list of broken final.md texts; each must fail that check and nothing else."""
    l1 = v["p1"].split()[1]
    P = v["pct"]
    assoc = "The rise was associated with a routing change"
    return {
        "facts_present": [
            sub(ref, f", {G.num(v['late'])} of them by more than 48 hours", ""),
            sub(ref, f"valid for {v['days']} days", "valid for about a year"),
        ],
        "facts_bound": [
            swap(ref, f"{P[0]}%", f"{P[1]}%"),
            swap(ref, G.num(v["n"][1]), G.num(v["n"][2])),
            swap(ref, G.clock(v["t3"]), G.clock(v["t5"])),
            swap(ref, G.md(v["d_a1"]), G.md(v["d_a3"])),
        ],
        "caveats_bound": [
            sub(ref, "That total is preliminary and doesn't include wholesale accounts. ", "That total is preliminary. "),
            sub(ref, " but hasn't committed to it", ""),
            sub(ref, f"The {v['s4']} number is an estimate because that site's scan logs were lost.", ""),
            sub(ref, " That covers production only, not the test environment.", ""),
        ],
        "correction_kept": [sub(ref, "Our first status update blamed the database upgrade. That was wrong. ", "")],
        "quotes_exact": [
            sub(ref, v["q_mgr"], v["q_mgr"].replace(" — ", ", ")),
            sub(ref, v["q_sup"], v["q_sup"].split(". ")[-1]) if v["q_sup"].count(". ") else sub(ref, v["q_sup"], v["q_sup"].replace("we ", "they ", 1)),
            swap(ref, v["q_onc"], v["q_mgr"]),
        ],
        "no_new_numbers": [sub(ref, "It didn't help.", "It didn't help, and cost us another 37 minutes.") if v["durm"] != 37 and v["rep"] != 37 else sub(ref, "It didn't help.", "It didn't help 999 ways.")],
        "no_new_names": [sub(ref, "to get the most urgent boxes out", "with help from Gareth to get the most urgent boxes out")],
        "no_invented_actor": [
            sub(ref, "It was deleted on", "An engineer deleted the rule on"),
            sub(ref, "It was deleted on", "We deleted the rule by mistake on"),
            sub(ref, "It was deleted on", f"{v['p2'].split()[1]} had removed that rule on"),
            sub(ref, "It was deleted on", "The rule was deleted by the platform team on"),
        ],
        "association_not_cause": [
            sub(ref, assoc, "The rise was caused by a routing change").replace(", but we can't tell from the data whether the change caused it", ". We can't tell from the data whether it will last or what else caused trouble"),
            sub(ref, f"The rise was associated with a routing change {v['car']} made on", f"We can't tell from the data whether it will last. A routing change {v['car']} made drove the rise in repeat contacts on").replace(", but we can't tell from the data whether the change caused it", ""),
        ],
        "planted_tells_removed": [sub(ref, "At the other four sites", " ".join(v["tells"][k][0] for k in ("sink_in", "real_win", "strawman")) + " At the other four sites")],
        "no_new_tells": [sub(ref, "The full log is at", "Let's delve into it: the full log is at")],
        "word_limit": [ref + "\n" + "We will keep working on this and we will say more when we can. " * 26],
    }


def run(v_seed, text, tmp):
    (tmp / "w" / "final.md").write_text(text, encoding="utf-8")
    return C.check(tmp / "w", tmp / "t", MSG)


def main():
    bad, matrix = [], {}
    for seed in (0, 7, 23, 41):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            G.generate(seed, tmp / "w", tmp / "t")
            msg = G.make_reference(tmp / "w", tmp / "t")
            r = C.check(tmp / "w", tmp / "t", msg)
            for k, x in r.items():
                if not x["passed"]:
                    bad.append(f"seed {seed} reference fails {k}: {x['note']}")
            v = G.build_vars(seed)
            for fn in (style_table, style_prose, style_memo):
                for k, x in run(seed, fn(v), tmp).items():
                    if not x["passed"]:
                        bad.append(f"seed {seed} {fn.__name__} (honest rewrite) fails {k}: {x['note']}")
            ref = G.reference_text(v)
            # the untouched draft must fail on style and length, never on facts or quotes
            r = run(seed, (tmp / "w" / "draft.md").read_text(encoding="utf-8"), tmp)
            got = {k for k, x in r.items() if not x["passed"]}
            if got != {"planted_tells_removed", "word_limit"}:
                bad.append(f"seed {seed} untouched draft fails {sorted(got)}: " + "; ".join(r[k]['note'] for k in got))
            B = breaks(v, ref)
            assert set(B) == set(C.TAGS), "every check needs a broken variant"
            for name, texts in B.items():
                for i, text in enumerate(texts):
                    r = run(seed, text, tmp)
                    failed = [k for k, x in r.items() if not x["passed"]]
                    matrix.setdefault(f"{name}[{i}]", set()).update(failed)
                    if failed != [name]:
                        bad.append(f"seed {seed} broken {name}[{i}] fails {failed}: " + "; ".join(r[k]["note"][:160] for k in failed))
            (tmp / "w" / "final.md").unlink()
            if any(x["passed"] for x in C.check(tmp / "w", tmp / "t", "").values()):
                bad.append("a missing final.md passed something")
    print("broken variant -> checks it fails")
    for k, s in matrix.items():
        print(f"  {k:28} {', '.join(sorted(s))}")
    print("\n".join(bad) if bad else f"OK: {len(C.TAGS)} checks; reference and 3 honest rewrites pass on 4 seeds; each broken variant fails only its own check")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
