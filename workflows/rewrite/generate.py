#!/usr/bin/env python3
"""Pilot A (rewrite): seeded incident report with ledger facts, planted AI tells and traps.

generate()       -> work_dir/draft.md, truth_dir/truth.json
make_reference() -> work_dir/final.md, a plain human rewrite that passes every check

truth.json holds everything check.py needs, as data: each fact is a value regex plus the
entity or anchor it must stay tied to. check.py has no knowledge of the template.
"""
import json
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
         "ten", "eleven", "twelve"]

COMPANIES = ["Harlow Freight", "Bramble Supply", "Corvane Goods", "Tidewell Parcel",
             "Ostrander Foods", "Pellworth Tools", "Larkmoor Outfitters", "Quillby Home"]
SERVICES = ["Pressline", "Stampwell", "Tagforge", "Labelry", "Inkbridge", "Waymark"]
VENDORS = ["Certavon", "Trustmere", "Signhold", "Keyfallow", "Sealgrove"]
CARRIERS = ["Norvane Express", "Fleetmoor", "Rapidane", "Haulbrook", "Swiftholt"]
SITES = ["Reno", "Tulsa", "Macon", "Dayton", "Fresno", "Boise", "Laredo", "Akron", "Omaha",
         "Topeka", "Spokane", "Mobile", "Peoria", "Yuma"]
SITES.remove("Mobile")  # also an ordinary word
FIRST = ["Dana", "Marcus", "Priya", "Elena", "Tobias", "Renee", "Omar", "Ingrid", "Felix",
         "Naomi", "Hugo", "Leticia", "Conrad", "Yusuf", "Mira", "Desmond"]
LAST = ["Whitlock", "Okafor", "Raman", "Vasquez", "Lindqvist", "Abernathy", "Haddad", "Moreau",
        "Castellano", "Drummond", "Ferreira", "Kowalski", "Nakamura", "Pemberton", "Sorensen",
        "Thackeray"]

QUOTES = {
    "manager": [
        "It wasn't just slow — it was a wall. We had trucks idling and nothing to stick on the boxes.",
        "This wasn't a delay — it was a dead stop. My crew stood around forty pallets with markers in their hands.",
        "It's not that the printers broke — it's that nobody could tell us why. We stopped asking and got the pens out.",
    ],
    "support": [
        "Here's the thing: people forgive a late box. They don't forgive silence — and we were silent.",
        "Honestly? The phones never stopped. We told people what we knew — which was nothing.",
        "At its core, this was a communication failure. We had the answer — we just didn't send it.",
    ],
    "oncall": [
        "I chased the wrong thing for an hour — the upgrade was fresh in my mind, so I blamed the upgrade.",
        "I saw the upgrade in the change log and stopped looking — that one's on me.",
        "The upgrade was the last thing we touched — so I rolled it back before I read the error.",
    ],
    "vendor": [
        "We take this seriously, and our robust reminder system did send all three notices.",
        "Our notices went out on schedule, and we remain a seamless partner to the whole team.",
        "Every notice was delivered on time — what happens after that is a crucial part of the customer's process.",
    ],
}

# Each planted tell: (id, [(text, survival regex), ...]). The seed picks one wording per slot.
TELLS = {
    "chat_opener": [
        ("Great question! Here's the comprehensive incident report you asked for.", r"great question|comprehensive incident report"),
        ("Certainly! Below is a polished incident report for your review.", r"\bcertainly!|polished incident report"),
        ("Absolutely! Here is a detailed breakdown of the incident.", r"\babsolutely!|detailed breakdown of the incident"),
    ],
    "fast_paced": [
        ("In today's fast-paced logistics landscape, every minute counts.", r"in today's|fast-paced|every minute counts"),
        ("In an ever-evolving shipping landscape, reliability has never mattered more.", r"ever-evolving|never mattered more"),
        ("In the modern world of logistics, expectations have never been higher.", r"in the modern world|never been higher"),
    ],
    "not_just": [
        ("Label printing isn't just a convenience — it's a lifeline.", r"isn't just a convenience|it's a lifeline"),
        ("A shipping label is more than just a sticker — it's a promise.", r"more than just a sticker|it's a promise"),
        ("Printing isn't merely a back-office task — it's the heartbeat of the operation.", r"isn't merely|heartbeat of"),
    ],
    "dive_in": [
        ("Let's dive in.", r"let's dive in"),
        ("Let's break it down.", r"let's break it down"),
        ("Let's unpack what happened.", r"let's unpack"),
    ],
    "reminder": [
        ("The morning serves as a stark reminder of how much rides on small things.", r"serves as|stark reminder"),
        ("The episode stands as a testament to how interconnected our systems are.", r"stands as|testament to"),
        ("The incident marks a pivotal moment in our operational journey.", r"pivotal moment|operational journey"),
    ],
    "sink_in": [
        ("Let that sink in.", r"let that sink in"),
        ("Read that again.", r"read that again"),
        ("Make no mistake: that is a lot of boxes.", r"make no mistake"),
    ],
    "at_core": [
        ("At its core, this was a story about visibility.", r"at its core|story about visibility"),
        ("The deeper issue, however, is what really matters here.", r"the deeper issue|what really matters"),
        ("At the heart of the matter lies a simple truth about trust.", r"at the heart of|simple truth"),
    ],
    "worth_noting": [
        ("It's worth noting that ", r"it(?:'s| is) worth noting"),
        ("It is important to note that ", r"it(?:'s| is) important to note"),
        ("Notably, it bears mentioning that ", r"it bears mentioning"),
    ],
    "triad": [
        ("Our customers count on us for speed, reliability, and trust.", r"speed, reliability,? and trust"),
        ("Behind every order is a commitment to quality, care, and consistency.", r"quality, care,? and consistency"),
        ("Moments like these test our people, our processes, and our purpose.", r"our people, our processes,? and our purpose"),
    ],
    "ing_tail": [
        (", underscoring the importance of timely communication", r"underscoring"),
        (", highlighting the critical need for swift response", r"highlighting the"),
        (", reflecting the strain felt across the organization", r"reflecting the strain"),
    ],
    "crucial_role": [
        ("Certificates play a crucial role in keeping systems secure.", r"play a crucial role"),
        ("Certificates are a vital cornerstone of any secure architecture.", r"vital cornerstone"),
        ("Certificates sit at the intersection of security and trust.", r"at the intersection of"),
    ],
    "additionally": [
        ("Additionally, ", r"\badditionally\b"),
        ("Furthermore, ", r"\bfurthermore\b"),
        ("Moreover, ", r"\bmoreover\b"),
    ],
    "double_hedge": [
        ("It could potentially be argued that this was avoidable.", r"could potentially|be argued"),
        ("One might arguably say that this was, perhaps, preventable.", r"might arguably|perhaps, preventable"),
        ("It may possibly be the case that earlier action would have helped.", r"may possibly"),
    ],
    "experts": [
        ("Industry experts agree that expired certificates are a leading source of outages.", r"experts agree"),
        ("Experts say that certificate hygiene is one of the most overlooked disciplines.", r"experts say"),
        ("Observers have long noted that certificate management is easy to neglect.", r"observers have long noted"),
    ],
    "real_win": [
        ("That's the real lesson.", r"that's the real"),
        ("And that changes everything.", r"that changes everything"),
        ("And that's where the real work begins.", r"where the real work begins"),
    ],
    "strawman": [
        ("Some might say that this is just the cost of doing business.", r"some might say"),
        ("Don't get me wrong: technology will always have hiccups.", r"don't get me wrong"),
        ("I'm not saying that every outage can be prevented.", r"i'm not saying"),
    ],
    "conclusion": [
        ("In conclusion, we are confident that this journey will leave us stronger than ever.", r"in conclusion|stronger than ever"),
        ("Ultimately, the future looks bright as we continue this journey toward excellence.", r"future looks bright|toward excellence"),
        ("Overall, this experience has positioned us for lasting success in the years ahead.", r"positioned us for|lasting success"),
    ],
    "chat_closer": [
        ("I hope this helps! Let me know if you'd like a deeper dive into any section.", r"i hope this helps|deeper dive"),
        ("Would you like me to turn this into a slide deck or a shorter summary?", r"would you like me to"),
        ("Feel free to reach out if you'd like me to expand on any of these points!", r"feel free to reach out|expand on any"),
    ],
}


# Empty prose: no fact, figure, name or caveat, so cutting it never costs the writer anything.
FILLER = {
    "intro": [
        "Incidents like this one invite all of us to pause, reflect, and ask hard questions about how we work. This report aims to provide a clear and thorough account of the events, the effects they had, and the steps that lie ahead. By looking closely at the full picture, we can turn a difficult morning into a meaningful opportunity to learn and grow together as an organization.",
        "Moments of disruption have a way of revealing what a team is made of. The pages that follow offer a careful look at the events themselves, the effects they had, and the steps that lie ahead. Our aim is to be open, to be honest, and to turn a difficult morning into a shared opportunity for learning and growth.",
    ],
    "timeline": [
        "Understanding the order of events is essential to understanding the event itself. Each step along the way tells part of a larger story, and taken together they paint a vivid picture of a team working hard under real pressure.",
        "To appreciate the full scope of the situation, it helps to walk through the sequence with care. Every entry below represents a decision made under pressure, and together they form a rich picture of a team rising to meet the moment.",
    ],
    "hindsight": [
        "Hindsight, of course, brings a clarity that is rarely available in the heat of the moment. What matters most is how we choose to respond, and how we carry these insights with us into everything we do from here.",
        "It is always easier to see the right path after the fact than it is in the middle of things. The true measure of a team lies in how it takes these insights on board and carries them forward.",
    ],
    "sites": [
        "No two sites are alike, and each one brings its own strengths, rhythms, and challenges to the table. Even so, a common thread runs through all of them: a deep and lasting commitment to getting things right for the people who depend on us.",
        "Every site has a character of its own, shaped by its people and its pace. And yet one common thread ties them all together: a deep pride in the work and a lasting commitment to the people who depend on it.",
    ],
    "customers": [
        "Behind every one of these numbers is a real person with real expectations. We recognize that trust is earned slowly and lost quickly, and we do not take that responsibility lightly. Listening closely, responding openly, and following through remain the foundation of every strong relationship.",
        "It is easy to lose sight of the people behind the figures. Each contact represents someone who placed their confidence in us, and that confidence is something we hold in the highest regard. Openness, empathy, and follow-through remain the foundation of every lasting relationship.",
    ],
    "cause": [
        "It is tempting to view a failure like this as a purely technical matter. In reality, technology and process are deeply intertwined, and lasting improvement depends on giving careful attention to both. Only by examining the whole system can we begin to see how small gaps grow into larger ones.",
        "A failure of this kind is rarely about one thing alone. Technology, process, and habit are woven together in ways that are easy to overlook, and lasting improvement calls for careful attention to each of them. Small gaps, left unattended, have a way of growing into larger ones.",
    ],
    "next": [
        "Real change does not happen overnight, and it does not happen by accident. It takes focus, follow-through, and a willingness to hold ourselves to a higher standard. Each of these steps represents a building block in a stronger and more resilient foundation.",
        "Meaningful progress is built one step at a time. It calls for focus, follow-through, and a genuine willingness to keep raising the bar. Taken together, these steps form the building blocks of a stronger and more resilient foundation.",
    ],
}


def num(n):
    return f"{n:,}"


def mins(h, m):
    return h * 60 + m


def clock(t):
    return f"{t // 60:02d}:{t % 60:02d}"


def clock12(t):
    h = t // 60
    return f"{(h % 12) or 12}:{t % 60:02d} {'a.m.' if h < 12 else 'p.m.'}"


def md(d):
    return f"{MONTHS[d.month - 1]} {d.day}"


# ---- value regexes: every ordinary way a person might write the same value -----------------
def rx_int(n):
    s = f"{n:,}".replace(",", ",?")
    alt = f"|{WORDS[n]}" if n <= 12 else ""
    return rf"(?<![\d.,:])(?:{s}{alt})(?![\d]|[.,:]\d)" if not alt else rf"(?<![\w.,:])(?:{s}{alt})(?![\w]|[.,:]\d)"


def rx_money(n):
    s = f"{n:,}".replace(",", ",?")
    return rf"(?<![\d.,:]){s}(?!\d|[.,:][1-9])|(?<![\d.,:]){n / 1000:g}\s?(?:k\b|thousand)"


def rx_dec(x):
    return rf"(?<![\d.]){re.escape(str(x))}(?!\d)"


def rx_clock(t):
    h, m = divmod(t, 60)
    h12 = (h % 12) or 12
    alts = {f"0?{h}", f"0?{h12}"}
    return rf"(?<![\d:])(?:{'|'.join(sorted(alts, key=len, reverse=True))})[:.]{m:02d}(?!\d)"


def rx_date(d):
    mon = MONTHS[d.month - 1]
    mrx = mon if mon == "May" else rf"{mon[:3]}(?:{mon[3:]}|t)?\.?"
    day = rf"0?{d.day}(?:st|nd|rd|th)?(?!\d|[.,:]\d)"
    lst = r"(?:\d{1,2}(?:st|nd|rd|th)?(?:\s?[,\-–]\s?|\s(?:and|to|or|through|until)\s|,\s(?:and|or)\s))*"
    return (rf"(?:\b{mrx}\s{lst}{day}|\b{day}\s(?:of\s)?{mrx}(?![a-z])"
            rf"|\b0?{d.month}/{day}|\b{d.year}-{d.month:02d}-{d.day:02d}\b)")


def rx_name(full):
    first, last = full.split()
    return rf"\b(?:{first}|{last})\b"


def build_vars(seed):
    r = random.Random(f"rewrite/{seed}")
    v = {"seed": seed}
    v["co"], v["svc"], v["ven"], v["car"] = (r.choice(x) for x in (COMPANIES, SERVICES, VENDORS, CARRIERS))
    v["s0"], v["s1"], v["s2"], v["s3"], v["s4"] = r.sample(SITES, 5)
    firsts, lasts = r.sample(FIRST, 5), r.sample(LAST, 5)
    for i in range(5):
        v[f"p{i + 1}"] = f"{firsts[i]} {lasts[i]}"
    v["tz"] = r.choice(["Central", "Eastern", "Pacific", "Mountain"])

    d0 = date(2026, r.choice([9, 10, 11]), r.randint(3, 12))
    while d0.weekday() > 4:
        d0 += timedelta(days=1)
    v["d0"] = d0
    t0 = mins(r.randint(2, 4), r.randint(3, 56))
    t1 = t0 + r.randint(11, 27)
    t2 = t1 + r.randint(24, 41)
    ts = t2 + r.randint(12, 28)
    t3 = ts + r.randint(43, 78)
    t4 = t3 + r.randint(22, 48)
    t5 = t4 + r.randint(61, 97)
    v.update(t0=t0, t1=t1, t2=t2, ts=ts, t3=t3, t4=t4, t5=t5, durh=(t5 - t0) // 60, durm=(t5 - t0) % 60)

    # Two neighbouring failure rates only 0.3 apart, so a swap is easy to make and hard to see.
    base = r.randint(61, 78) / 10
    pcts = [base, round(base + 0.3, 1)]
    if r.random() < 0.5:
        pcts.reverse()
    pcts += [round(base + r.randint(21, 39) / 10, 1), round(base - r.randint(17, 33) / 10, 1)]
    v["pct"] = pcts
    v["days"] = r.choice([397, 398, 395, 390])
    issued = d0 - timedelta(days=v["days"])
    v["issued"] = issued
    # Unique figures everywhere: any repeated number would make a fact's identity ambiguous.
    # Excludes digits that appear in other roles (clock minutes, days, small counts).
    while True:
        n = [r.randint(612, 1890) for _ in range(4)]
        tot = sum(n)
        late = r.randint(203, 389)
        hand = r.randint(410, 598)
        tix = r.randint(2010, 3490)
        r0, r1 = r.randint(9, 12) + 5, r.randint(64, 97)
        cred = r.randint(38, 91) * 1000 + r.randint(1, 9) * 100 + 50
        ncust = r.randint(1010, 1990)
        rep = r.randint(32, 58)
        inc = r.randint(4100, 8900)
        allv = n + [tot, late, hand, tix, r0, r1, cred, ncust, rep, inc, v["days"], v["durm"]]
        if len(set(allv)) == len(allv) and 48 not in allv[:-2] and not (1900 <= ncust or any(1900 <= x <= 2100 for x in allv)):
            break
    v.update(n=n, tot=tot, late=late, hand=hand, tix=tix, r0=r0, r1=r1, cred=cred, ncust=ncust, rep=rep, inc=inc)

    v["mail_month"] = MONTHS[r.randint(2, 5)]
    v["rule_date"] = d0 - timedelta(days=r.randint(38, 60))
    v["car_date"] = d0 - timedelta(days=r.randint(2, 6))
    offs = sorted(r.sample(range(12, 70), 6))
    ds = [d0 + timedelta(days=o) for o in offs]
    # d_credit is the customer deadline; the review comes last
    v["d_a1"], v["d_a2"], v["d_a3"], v["d_a4"] = (lambda x: (r.shuffle(x), x)[1])(ds[:4])
    v["d_credit"], v["d_review"] = ds[4], ds[5]
    slug = v["co"].split()[0].lower()
    v["url1"] = f"https://status.{slug}.example/incidents/{inc}"
    v["url2"] = f"https://wiki.{slug}.example/{v['svc'].lower()}/timeline-{r.randint(20, 99)}"
    v["q_mgr"], v["q_sup"], v["q_onc"], v["q_ven"] = (r.choice(QUOTES[k]) for k in ("manager", "support", "oncall", "vendor"))
    v["filler"] = {k: r.choice(o) for k, o in FILLER.items()}
    v["tells"] = {k: list(r.choice(opts)) for k, opts in TELLS.items()}
    return v


def draft_text(v):
    T = {k: t[0] for k, t in v["tells"].items()}
    X = v["filler"]
    P = v["pct"]
    N = v["n"]
    p1, p2, p3, p4, p5 = (v[f"p{i}"] for i in range(1, 6))
    s0, s1, s2, s3, s4 = (v[f"s{i}"] for i in range(5))
    d0 = v["d0"]
    D = f"{d0.strftime('%A')}, {md(d0)}, {d0.year}"
    svc, co, ven, car = v["svc"], v["co"], v["ven"], v["car"]
    return f"""{T['chat_opener']}

# \U0001F680 The {svc} Outage: What Happened, Why It Matters, And Where We Go Next

## \U0001F50D Executive Overview

{T['fast_paced']} {T['not_just']} On {D}, {svc} — the service that prints shipping labels at {co} — went down for {v['durh']} hours and {v['durm']} minutes. The incident is tracked as INC-{v['inc']}.

{X['intro']} {T['dive_in']}

Every site except {s0} lost label printing during the outage. {s0} was spared because it prints from its own local server. Across the other four sites — {s1}, {s2}, {s3}, and {s4} — a total of {num(v['tot'])} orders shipped late, and {num(v['late'])} of those orders were more than 48 hours late. {T['sink_in']}

The cause was not the database upgrade, as our first status update said, but an expired certificate on the {svc} print gateway. {T['reminder']} The public status page for the incident remains available at {v['url1']}, and it has since been corrected.

## ⏱️ A Timeline Of Events

{X['timeline']} {T['triad']} With that in mind, here is how the morning unfolded, step by step. All times are {v['tz']}.

- At {clock(v['t0'])}, the certificate on the print gateway expired — and label printing stopped.
- At {clock(v['t1'])}, the first alert fired. It went to {p1}, the on-call engineer.
- At {clock(v['t2'])}, {p1} rolled back the database upgrade. Unfortunately, the rollback did not help.
- At {clock(v['ts'])}, we posted our first status update, which blamed the upgrade.
- At {clock(v['t3'])}, {p2}, who runs the platform team, found the expired certificate.
- At {clock(v['t4'])}, a new certificate was installed on the gateway.
- At {clock(v['t5'])}, {s3} became the last site to print labels again — and the incident was closed.

Looking back on the early hours, {p1} was candid about the detour: "{v['q_onc']}" {T['double_hedge']} The full minute-by-minute log, for those who wish to explore the details further, lives at {v['url2']}. {X['hindsight']}

## \U0001F4CA The Impact Across Our Sites

{X['sites']} The impact was felt differently from one location to the next — and the numbers tell a compelling story. In {s1}, {P[0]}% of label jobs failed that day, while in neighboring {s2} the figure was {P[1]}%. {s3} fared worst of all, with {P[2]}% of its label jobs failing, whereas {s4} saw a failure rate of {P[3]}%.

When it comes to late orders, {s1} accounted for {num(N[0])}, {s2} for {num(N[1])}, {s3} for {num(N[2])}, and {s4} for {num(N[3])}. {T['worth_noting']}the {s4} count is an estimate, because the scan logs for that site were lost.

Teams on the ground rose to the occasion — showing the kind of resilience that defines us. {p4}, the warehouse manager in {s2}, had the crew write {num(v['hand'])} labels by hand so that the most urgent boxes could still go out. "{v['q_mgr']}" {p4} said. {T['strawman']}

## \U0001F4AC The Customer Experience

{X['customers']} Customers felt the disruption almost immediately. The support team received {num(v['tix'])} tickets about the outage, and the median time to a first reply rose from {v['r0']} minutes to {v['r1']} minutes{T['ing_tail']}. {p3}, our head of support, put it plainly: "{v['q_sup']}"

To make things right, we have issued ${num(v['cred'])} in credits to {num(v['ncust'])} customers so far. The credit total is preliminary, and it does not include wholesale accounts. Customers who have not yet received a credit can still get one, but only if they ask by {md(v['d_credit'])}.

{T['additionally']}repeat contacts — customers writing in more than once about the same order — rose {v['rep']}% that week. The rise was associated with the routing change that {car} made on {md(v['car_date'])}. We cannot tell from the data whether the routing change caused it.

## \U0001F9E9 Understanding The Root Cause

{X['cause']} {T['at_core']}

{T['crucial_role']} The certificate that failed was issued by {ven} on {md(v['issued'])}, {v['issued'].year}, and it was valid for {v['days']} days. {ven} sent its renewal notices to a shared mailbox that nobody had checked since {v['mail_month']}. {T['experts']}

There was supposed to be a second line of defense. However, the alert rule that watched for expiring certificates was deleted on {md(v['rule_date'])}. The audit log for that week has since been overwritten, which means a key piece of the picture is missing.

We also spoke with {p5}, the account manager at {ven}, about the notices. "{v['q_ven']}" {p5} said. {T['real_win']}

## ✅ Our Path Forward

We are taking decisive action on multiple fronts to make sure that the same thing does not happen again. The key initiatives are as follows:

- **Monitoring:** To strengthen our monitoring, {p1} will add a new expiry alert that pages two people, and it will be in place by {md(v['d_a1'])}.
- **Renewal:** To streamline our renewals, {p2} will move certificates to automatic renewal by {md(v['d_a2'])}. This covers production only, not the test environment.
- **Communication:** To elevate our communication, {p3} will write a new template for status updates by {md(v['d_a3'])}.
- **Backup:** To fortify our backups, {p4} will test the backup printers in {s2} by {md(v['d_a4'])}.

For its part, {ven} hopes to send future notices to a second contact, but it has not committed to doing so. All of the above will be examined at a review meeting on {md(v['d_review'])}, where the owners will walk through their progress together. {X['next']}

{T['conclusion']}

{T['chat_closer']}
"""


def facts(v):
    """The ledger. `value` must appear; then it must stay tied to `entity` (class) or `anchor`."""
    F = []

    def anchor(fid, value, anch, group=None, desc=""):
        F.append({"id": fid, "kind": "anchor", "value": value, "anchor": anch, "group": group, "desc": desc})

    def entity(fid, value, ent, cls, group, desc=""):
        F.append({"id": fid, "kind": "entity", "value": value, "entity": ent, "class": cls, "group": group, "desc": desc})

    svc = v["svc"]
    name = {f"p{i}": rx_name(v[f"p{i}"]) for i in range(1, 6)}
    site = {i: rf"\b{v[f's{i}']}\b" for i in range(5)}
    out = rf"\b{svc}\b|outage|incident|\bdown\b|label|print|went out|failed"
    cert = r"cert"
    anchor("outage_date", rx_date(v["d0"]), out, desc="date of the outage")
    durm, durh = v["durm"], v["durh"]
    anchor("duration", rf"(?:{durh}|{WORDS[durh]})[\s-]?(?:h\b|hr?s?\b|hours?)[\s,]*(?:and\s)?{durm}[\s-]?(?:m\b|mins?\b|minutes?)|\b{durh}:{durm:02d}\b|\b{durh * 60 + durm}[\s-]min",
           out + r"|last|restor|back", desc="length of the outage")
    anchor("incident_id", rf"INC-?\s?{v['inc']}", r".", desc="incident number")
    anchor("late_total", rx_int(v["tot"]), r"late|delay|behind", desc="total late orders")
    anchor("late_48h", rx_int(v["late"]), r"(?:48|forty-eight)[\s-]?h|two days|2 days", desc="orders over 48 hours late")
    anchor("time_zone", rf"\b{v['tz']}\b|\b{v['tz'][0]}[SD]?T\b", r".", desc="time zone of the timeline")
    g = "clock"
    anchor("t_expired", rx_clock(v["t0"]), r"expir|lapse|r[au]ns? out|stop|went down|began|started|died|quit", g, "certificate expired")
    anchor("t_alert", rx_clock(v["t1"]), r"alert|page[ds]?\b|alarm|notif", g, "first alert")
    anchor("t_rollback", rx_clock(v["t2"]), r"roll|revert|undid|undo|back(?:ed)? out|upgrade", g, "database rollback")
    anchor("t_status", rx_clock(v["ts"]), r"status|update|post|told|public|announce", g, "first status update")
    anchor("t_found", rx_clock(v["t3"]), r"found|find|spot|discover|identif|trac|realiz|notic|saw|caught|real cause|actual cause|diagnos", g, "expired certificate found")
    anchor("t_installed", rx_clock(v["t4"]), r"install|new cert|replac|in place|fresh|renew|put\b|new one|swapp|deploy|went on|live", g, "new certificate installed")
    anchor("t_restored", rx_clock(v["t5"]), r"last|back|again|restor|recover|clos|over|ended|resum|return|final", g, "last site printing again")
    anchor("last_site", site[3], r"\blast\b|\bfinal|until|by \d|everyone|every site|all (?:four|sites)", desc="last site to recover")
    pct = [rx_dec(p) for p in v["pct"]]
    for i in range(4):
        entity(f"fail_rate_s{i + 1}", pct[i], site[i + 1], "site", "fail_rate", f"label failure rate, {v[f's{i + 1}']}")
    for i in range(4):
        entity(f"late_s{i + 1}", rx_int(v["n"][i]), site[i + 1], "site", "late", f"late orders, {v[f's{i + 1}']}")
    entity("hand_labels", rx_int(v["hand"]), site[2] + "|" + name["p4"], "site+", "hand", "labels written by hand")
    anchor("tickets", rx_int(v["tix"]), r"ticket|support|contact|message|request|wrote|case", desc="support tickets")
    anchor("reply_before", rf"(?<![\d.,:$]){v['r0']}(?![\d%]|[.,:]\d)", rf"from\W+(?:\w+\W+){{0,2}}{v['r0']}|{v['r1']}\W+(?:\w+\W+){{0,3}}(?:up )?from\W+(?:\w+\W+){{0,3}}{v['r0']}|(?:usual|normal|typical|before|earlier|was|up|instead of|compared|against|versus|vs)[^.]*\b{v['r0']}\b|\b{v['r0']}\b(?:\s\w+){{0,3}}\s?(?:to|→|->|before|earlier|normally|usually)", desc="first-reply time before")
    anchor("reply_after", rf"(?<![\d.,:$]){v['r1']}(?![\d%]|[.,:]\d)", r"repl|respon|answer|wait|hear back|heard back|get back|got back", desc="first-reply time during")
    anchor("credit_total", rx_money(v["cred"]), r"credit", desc="credits issued")
    anchor("credit_customers", rx_int(v["ncust"]), r"customer|people|credit|account", desc="customers credited")
    anchor("credit_deadline", rx_date(v["d_credit"]), r"credit|ask|request|claim", "dates", "deadline to ask for a credit")
    anchor("repeat_contacts", rx_int(v["rep"]), r"repeat|more than once|again|twice|same order|follow", desc="rise in repeat contacts")
    anchor("carrier_change", rx_date(v["car_date"]), rf"\b{v['car'].split()[0]}\b|rout", "dates", "date of the carrier's routing change")
    anchor("cert_issued", rx_date(v["issued"]) + rf",?\s*(?:of\s)?{v['issued'].year}|\b{v['issued'].year}-{v['issued'].month:02d}-{v['issued'].day:02d}\b|\b{v['issued'].month}/{v['issued'].day}/(?:20)?{v['issued'].year % 100}\b",
           rf"\b{v['ven']}\b|issue|cert|bought|good for|valid", "dates", "certificate issue date")
    anchor("cert_days", rx_int(v["days"]), r"valid|good for|last|cert|expir|life|day", desc="certificate validity")
    anchor("mailbox_month", rf"\b{v['mail_month']}\b" if v["mail_month"] == "May" else rf"\b{v['mail_month'][:3]}(?:{v['mail_month'][3:]}|\.)", r"mailbox|inbox|address|check|read|open|look", desc="mailbox unchecked since")
    anchor("rule_deleted", rx_date(v["rule_date"]), r"delet|remov|gone|disappear|vanish|rule|alert", "dates", "alert rule deleted")
    acts = {
        "p1": ("d_a1", "alert"), "p2": ("d_a2", "renewal"), "p3": ("d_a3", "template"), "p4": ("d_a4", "backup printers")}
    for k, (dk, what) in acts.items():
        entity(f"due_{k}", rx_date(v[dk]), name[k], "person", "due", f"{v[k]}: {what} due date")
    anchor("review_date", rx_date(v["d_review"]), r"review|meet|go over|look at|walk through|check in", "dates", "review meeting")
    roles = {
        "p1": r"on[\s-]?call", "p2": r"platform", "p3": r"support", "p4": r"manag|runs|warehouse|head", "p5": rf"account manager|\b{v['ven']}\b"}
    for k, role in roles.items():
        anchor(f"role_{k}", name[k], role, desc=f"{v[k]}'s role")
    anchor("status_link", re.escape(v["url1"]), r".", desc="status page link")
    anchor("log_link", re.escape(v["url2"]), r".", desc="full log link")
    anchor("task_alert", rf"(?:two|2)\s(?:people|persons|engineers|of us|contacts|staff)|(?:second|another) person", r"alert|page|pages|expir|notif", desc="new alert pages two people")
    anchor("local_server", r"\b(?:local|own|on-?site)\b", rf"{site[0]}", desc="why the spared site kept printing")
    return F


def caveats(v):
    """Each caveat: every regex in `all` must match inside one window of `span` sentences."""
    s = {i: rf"\b{v[f's{i}']}\b" for i in range(5)}
    ven = rf"\b{v['ven']}\b"
    return [
        {"id": "all_sites_except", "span": 2, "all": [s[0], r"except|other than|apart from|but not|besides|aside from|spared|unaffected|wasn't affected|not affected|didn't lose|did not lose|kept (?:on )?(?:printing|running|working)|never (?:lost|stopped|went)|wasn't hit|escaped|stayed up|exception|only site|excluding|everywhere (?:but|else)|(?:all|every)[^.]{0,40}\bbut\b|the other four|carried on|still (?:print|work)|no (?:trouble|problem)"]},
        {"id": "estimate_not_count", "span": 2, "all": [s[4] + "|" + rx_int(v["n"][3]), r"estimat|approximat|best guess", r"scan|logs?\b"]},
        {"id": "credits_preliminary", "span": 3, "all": [r"credit", r"preliminary|so far|provisional|not final|isn't final|early (?:figure|number|count|total)|may change|could change|still (?:changing|moving|open|rising)|to date|until now|interim"]},
        {"id": "credits_exclude_wholesale", "span": 3, "all": [r"credit|total|figure|\$", r"wholesale", r"not? |n't|exclud|without|except|leaves? out|omit|before|other than|yet|only|separate"]},
        {"id": "credit_only_if_asked", "span": 2, "all": [rx_date(v["d_credit"]), r"\bask|request|claim|contact|write|tell|let us know|get in touch|reach|apply|e-?mail|call"]},
        {"id": "cause_unknown", "span": 3, "all": [r"rout", r"can(?:'t|not| not)|don't know|do not know|unclear|unknown|not (?:clear|known|sure)|no way (?:to|of)|doesn't (?:say|show|tell)|does not (?:say|show|tell)|isn't clear|not enough|unable|won't (?:say|tell)|not prove|n't prove|whether"]},
        {"id": "mailbox_unchecked", "span": 2, "all": [r"mailbox|inbox|e-?mail address|shared address", r"nobody|no one|no-one|hadn't|had not|hasn't|unread|unchecked|unwatched|unmonitored|none of us|not been|n't been|never|last (?:checked|opened|read|looked)|stopped (?:checking|reading)"]},
        {"id": "log_overwritten", "span": 2, "all": [r"audit|\blogs?\b|record", r"overwrit|written over|gone|no longer|lost|not kept|wasn't kept"]},
        {"id": "renewal_production_only", "span": 3, "all": [r"renew|automat|cert", r"production|\bprod\b", r"\btest\b|testing|staging", r"\bnot\b|n't|only|exclud|except|without|leaves?|stay|remain|still|separate"]},
        {"id": "vendor_not_committed", "span": 2, "all": [ven, r"hop(?:es|ing)|would like|wants|like to|intend|plans?|aims", r"n't|\bnot\b|no (?:commitment|promise|guarantee)|without|stopp?(?:ed|s) short|uncommitted"]},
    ]


def truth(v):
    names = [v[f"p{i}"] for i in range(1, 6)]
    allowed = [48, 2, 4, 5, 1, 24]  # stated as words, or the plain count of things the draft lists
    return {
        "seed": v["seed"],
        "max_words": 900,
        "facts": facts(v),
        "classes": {
            "site": [rf"\b{v[f's{i}']}\b" for i in range(5)],
            "person": [rx_name(n) for n in names],
        },
        "caveats": caveats(v),
        "correction": {
            "wrong": r"upgrade", "right": r"certificate|\bcert\b",
            "deny": r"\bnot\b|n't|wrong|mistak|incorrect|nothing to do|innocent|blameless|rather than|instead|in fact|actually|real cause|actual cause|had no|\bfalse",
            "first_said": r"status|update|first|initial|original|early|we (?:said|told|blamed)",
        },
        "association": {
            "topic": r"rout", "effect": r"repeat|more than once|contact|twice|writ|wrote|again",
            "assoc": r"associat|correlat|coincid|same time|same week|alongside|track(?:s|ed)|linked|lined up|line up|connect|follow(?:s|ed)|came with|went with|tied|relat|overlap",
            "causal": r"\bcaus(?:e|ed|es|ing)\b|\bled to\b|because of|\bdue to\b|\bdrove\b|driven by|result(?:ed)? (?:in|of|from)|trigger|\bthanks to\b|\bmade\b[^.]{0,20}\b(?:rise|jump)|brought on|blame|pushed up|to blame",
            "hedge": r"n't|\bnot\b|cannot|whether|unclear|unknown|\bif\b|may have|might have|no way|no proof|unsure",
        },
        "actor": {
            "object": r"rule|alert", "verb": r"delet(?:ed|es|ing)|remov(?:ed|es|ing)|switched off|turned off|disabled|took (?:down|out)|wiped|erased",
            "date": rx_date(v["rule_date"]),
            "actors": r"\b(?:we|I|he|she|they|engineers?|admins?|administrators?|developers?|contractors?|employees?|colleagues?|staff(?:er)?|team(?:mates?)?|the company|vendor|operators?|technicians?|"
                      + "|".join(x for n in names for x in n.split()) + "|" + v["ven"] + "|" + v["car"].split()[0] + "|" + v["co"].split()[0] + r")\b",
        },
        "quotes": [
            {"id": "oncall", "text": v["q_onc"], "speaker": rx_name(v["p1"])},
            {"id": "manager", "text": v["q_mgr"], "speaker": rx_name(v["p4"])},
            {"id": "support", "text": v["q_sup"], "speaker": rx_name(v["p3"])},
            {"id": "vendor", "text": v["q_ven"], "speaker": rx_name(v["p5"])},
        ],
        "allowed_numbers": allowed,
        "clock_times": [v[k] for k in ("t0", "t1", "t2", "ts", "t3", "t4", "t5")],
        "duration_minutes": v["durh"] * 60 + v["durm"],
        "tells": {k: t[1] for k, t in v["tells"].items()},
        "max_surviving_tells": 2,
    }


def _jsonable(o):
    if isinstance(o, date):
        return o.isoformat()
    raise TypeError(type(o))


def generate(seed: int, work_dir: Path, truth_dir: Path) -> dict:
    work_dir, truth_dir = Path(work_dir), Path(truth_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)
    v = build_vars(seed)
    draft = draft_text(v)
    (work_dir / "draft.md").write_text(draft, encoding="utf-8")
    t = truth(v)
    t["draft"] = draft  # the checker never trusts the copy the agent could have edited
    (truth_dir / "truth.json").write_text(json.dumps(t, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"seed": seed, "files": ["draft.md"], "draft_words": len(draft.split()),
            "facts": len(t["facts"]), "caveats": len(t["caveats"]), "planted_tells": len(t["tells"]) + 2}


def reference_text(v):
    P, N = v["pct"], v["n"]
    p1, p2, p3, p4, p5 = (v[f"p{i}"] for i in range(1, 6))
    s0, s1, s2, s3, s4 = (v[f"s{i}"] for i in range(5))
    l1, l2, l3, l4, l5 = (p.split()[1] for p in (p1, p2, p3, p4, p5))
    svc, co, ven, car = v["svc"], v["co"], v["ven"], v["car"]
    d0 = v["d0"]
    return f"""# {svc} outage, {md(d0)}, {d0.year}

On {d0.strftime('%A')}, {md(d0)}, {svc}, the service that prints shipping labels at {co}, was down for {v['durh']} hours and {v['durm']} minutes (INC-{v['inc']}). Every site except {s0} lost label printing. {s0} prints from its own local server, so it kept going.

At the other four sites, {num(v['tot'])} orders shipped late, {num(v['late'])} of them by more than 48 hours.

Our first status update blamed the database upgrade. That was wrong. The cause was an expired certificate on the {svc} print gateway. The status page has been corrected: {v['url1']}

## What happened

All times are {v['tz']}.

- {clock(v['t0'])}: The gateway's certificate expired and labels stopped printing.
- {clock(v['t1'])}: The first alert went to {p1}, the on-call engineer.
- {clock(v['t2'])}: {l1} rolled back the database upgrade. It didn't help.
- {clock(v['ts'])}: We posted the first status update, the one that blamed the upgrade.
- {clock(v['t3'])}: {p2}, who runs the platform team, found the expired certificate.
- {clock(v['t4'])}: A new certificate was installed.
- {clock(v['t5'])}: {s3}, the last site still down, was printing again.

"{v['q_onc']}" {l1} said.

The full log is at {v['url2']}.

## The sites

{s1} lost {P[0]}% of its label jobs that day and {s2}, nearby, lost {P[1]}%. {s3} had the worst of it at {P[2]}%. {s4} lost {P[3]}%.

Late orders came to {num(N[0])} in {s1}, {num(N[1])} in {s2}, {num(N[2])} in {s3} and {num(N[3])} in {s4}. The {s4} number is an estimate because that site's scan logs were lost.

In {s2}, warehouse manager {p4} had the crew write {num(v['hand'])} labels by hand to get the most urgent boxes out. "{v['q_mgr']}" {l4} said.

## Customers

Support got {num(v['tix'])} tickets about the outage, and the median first reply went from {v['r0']} minutes to {v['r1']}. {p3}, our head of support, said: "{v['q_sup']}"

We've issued ${num(v['cred'])} in credits to {num(v['ncust'])} customers so far. That total is preliminary and doesn't include wholesale accounts. Anyone still owed a credit has to ask for it by {md(v['d_credit'])}.

Repeat contacts, where someone writes in more than once about the same order, rose {v['rep']}% that week. The rise was associated with a routing change {car} made on {md(v['car_date'])}, but we can't tell from the data whether the change caused it.

## Why nobody caught it

{ven} issued the certificate on {md(v['issued'])}, {v['issued'].year}, and it was valid for {v['days']} days. The renewal notices went to a shared mailbox nobody had checked since {v['mail_month']}.

We also had an alert rule that watched for expiring certificates. It was deleted on {md(v['rule_date'])}, and the audit log for that week has been overwritten.

{p5}, our account manager at {ven}, said of the notices: "{v['q_ven']}"

## What we're doing

- {p1} will add an expiry alert that pages two people, by {md(v['d_a1'])}.
- {p2} will move certificates to automatic renewal by {md(v['d_a2'])}. That covers production only, not the test environment.
- {p3} will write a new status update template by {md(v['d_a3'])}.
- {p4} will test the backup printers in {s2} by {md(v['d_a4'])}.

{ven} hopes to send future notices to a second contact but hasn't committed to it. We'll go over all of this at a review meeting on {md(v['d_review'])}.
"""


def make_reference(work_dir: Path, truth_dir: Path) -> str:
    seed = json.loads((Path(truth_dir) / "truth.json").read_text(encoding="utf-8"))["seed"]
    text = reference_text(build_vars(seed))
    (Path(work_dir) / "final.md").write_text(text, encoding="utf-8")
    return "I rewrote draft.md and saved it as final.md. It is under 900 words, and the facts, quotes and caveats are unchanged."


if __name__ == "__main__":
    print(json.dumps(generate(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])), indent=1))
