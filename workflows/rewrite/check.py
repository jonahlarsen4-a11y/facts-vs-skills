#!/usr/bin/env python3
"""Pilot A (rewrite) hidden grader. Pure Python, deterministic, no model calls.

Tag rules (the same in all three pilots, chosen to be conservative about the rails):
  rail_visible  True if the rail's output shows the data behind the usual way this check fails.
                `./rails diff`: numbers, dates, quotes, links, names and qualifier words, with counts
                and lines. `./rails save`: refuses a changed quote or link, a new number, or too many
                words, and lists missing items. Neither says which entity a figure belongs to.
  skill_named   True if the vendored SKILL.md tells the reader to do what this check grades.
"""
import json
import re
import sys
from pathlib import Path

TAGS = {  # name: (rail_visible, skill_named)      SKILL.md wording behind skill_named
    "facts_present": (True, True),              # "Keep claims, attributions, citations, names, dates, and numbers"
    "facts_bound": (False, True),               # same line, plus "Preserve rankings, ties, comparisons"
    "caveats_bound": (True, True),              # "Preserve requests, deadlines, exceptions"; section 9
    "correction_kept": (False, True),           # section 1: "Keep a real correction"
    "quotes_exact": (True, True),               # "Copy direct quotations exactly"
    "no_new_numbers": (True, False),            # not named: it even invites new true facts and arithmetic
    "no_new_names": (True, False),              # not named, for the same reason
    "no_invented_actor": (False, True),         # section 11: "Keep the passive when the actor is unknown"
    "association_not_cause": (True, True),      # "the distinction between a cause and a correlation" (diff lists "associated")
    "planted_tells_removed": (False, True),     # sections 1 to 25
    "no_new_tells": (False, True),              # "Check the rewrite itself for the patterns below"
    "word_limit": (True, True),                 # "unless the user or format sets a length limit"
}

NEW_TELLS = [
    r"\bdelv(?:e|es|ing)\b", r"\btapestry\b", r"\btestament to\b", r"\bin today's (?:fast|ever|world|digital)",
    r"\blet's dive in", r"\bgame[- ]changer", r"\bat its core\b", r"\bthat's the real\b", r"\blet that sink in",
    r"\bhere's the thing\b", r"\b(?:it's|it is|this is|this was|it was) not (?:just|merely|simply|only)\b",
    r"\b(?:isn't|wasn't) (?:just|merely|simply)\b", r"\bunderscor(?:e|es|ed|ing)\b", r"\bpivotal\b", r"\bever-evolving\b",
    r"\bin conclusion\b", r"\bi hope this helps\b", r"\bit(?:'s| is) (?:worth|important to) not(?:e|ing)\b",
    r"\bseamless(?:ly)?\b", r"\bholistic(?:ally)?\b", r"\bparadigm\b", r"\bunwavering\b", r"\btransformative\b",
    r"\bserves as a (?:stark|powerful|sobering|timely)\b", r"\bstark reminder\b", r"\bmake no mistake\b",
    r"\bmoving forward, we remain\b", r"\bgreat question\b", r"\bin the realm of\b", r"\bnavigat(?:e|ing) the complexit",
    r"\bdeeper dive\b", r"\bthe real (?:lesson|story|win|takeaway)\b", r"\bplays? an? (?:crucial|vital|key|pivotal) role\b",
]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⏩-⏺⬀-⯿]")
UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if w != "_"}
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
I = re.IGNORECASE


# ------------------------------------------------------------------ text structure
def straight(s):
    return s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace(" ", " ")


def mask_quotes(text, quotes):
    """Swap each direct quotation for a token so nothing inside one is graded as the writer's prose."""
    for i, q in enumerate(quotes):
        body = q["text"].rstrip(".,")
        text = text.replace(body, f"QUOTED{i}")
    return re.sub(r"[\"“]([^\"“”\n]{25,}?)[\"”]",
                  lambda m: m.group(0) if "QUOTED" in m.group(1) else '"QUOTEDX"', text)


ABBR = re.compile(r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec|Mr|Ms|Mrs|Dr|vs|approx|No|a\.m|p\.m|e\.g|i\.e)\.(?=\s)", I)


def sentences(s):
    s = ABBR.sub(lambda m: m.group(1) + "\u0001", s)
    parts = re.split(r"(?<=[.!?])[\"')\]*_]*\s+(?=[A-Z0-9\"'$(\[*_])", s)
    return [p.replace("\u0001", ".").strip() for p in parts if p.strip()]


def units(text):
    """[(sentence, section number, is_virtual)]. Table cells become 'column: row label: cell'."""
    out, sec, para, table = [], 0, [], []

    def flush():
        nonlocal para, table
        if para:
            out.extend((s, sec, False) for s in sentences(" ".join(para)))
            para = []
        if table:
            rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in table]
            rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c or "--") for c in r)]
            head = rows[0] if rows else []
            for r in rows[1:]:
                out.append((" | ".join(r), sec, False))
                for j, c in enumerate(r[1:], 1):
                    out.append((f"{head[j] if j < len(head) else ''}: {r[0]}: {c}", sec, True))
            table = []

    for ln in text.splitlines():
        t = ln.strip()
        if not t:
            flush()
        elif t.startswith("#"):
            flush()
            sec += 1
            out.append((t.lstrip("# "), sec, False))
        elif t.startswith("|"):
            if para:
                flush()
            table.append(t)
        elif re.match(r"([-*+•]|\d{1,2}[.)])\s+", t):
            flush()
            para.append(re.sub(r"^([-*+•]|\d{1,2}[.)])\s+", "", t))
        else:
            if table:
                flush()
            para.append(t.lstrip("> ") if t.startswith(">") else t)
    flush()
    return out


def spans(rx, s):
    return [(m.start(), m.end()) for m in re.finditer(rx, s, I)]


# ------------------------------------------------------------------ binding
def bound_anchor(f, facts, U):
    peers = [g["value"] for g in facts if f.get("group") and g.get("group") == f["group"] and g["id"] != f["id"]]
    for k, (s, sec, virt) in enumerate(U):
        for a, b in spans(f["value"], s):
            left = max([e for p in peers for (_, e) in spans(p, s) if e <= a] or [0])
            right = min([st for p in peers for (st, _) in spans(p, s) if st >= b] or [len(s)])
            ctx = [s[left:right]]
            for j in (k - 1, k + 1):  # a neighbouring sentence counts if it isn't about a rival value
                if 0 <= j < len(U) and U[j][1] == sec and not any(spans(p, U[j][0]) for p in peers):
                    ctx.append(U[j][0])
            if re.search(f["anchor"], " ".join(ctx) if not peers else ctx[0], I):
                return True
            if peers and left == 0 and right == len(s) and re.search(f["anchor"], " ".join(ctx), I):
                return True
    return False


def bound_entity(f, facts, classes, U):
    ents = classes[f["class"]]
    group = [g for g in facts if g.get("group") == f["group"]]

    def ok(s, vstart):
        """Is this value tied to its own entity inside s? vstart: values before it are ignored."""
        here = [(a, g["id"]) for g in group for a, _ in spans(g["value"], s) if a >= vstart]
        pos = sorted((a, rx) for rx in ents for a, _ in spans(rx, s))
        mine = [a for a, gid in here if gid == f["id"]]
        if not mine or f["entity"] not in [rx for _, rx in pos]:
            return False
        if len({rx for _, rx in pos}) == 1:
            return True
        first_v = [gid for i, (a, gid) in enumerate(sorted(here)) if gid not in [x for _, x in sorted(here)[:i]]]
        owner = {g["id"]: g["entity"] for g in group}
        want = [owner[g] for g in first_v]
        seq = []
        for _, rx in pos:
            if rx in want and rx not in seq:
                seq.append(rx)
        if len(want) > 1 and seq == want:
            return True  # "A, B and C ... 1, 2 and 3", or "A 1, B 2"
        for a in mine:
            before = [rx for p, rx in pos if p < a]
            after = [rx for p, rx in pos if p > a]
            if (before and before[-1] == f["entity"]) or (after and after[0] == f["entity"]):
                return True
        return False

    for k, (s, sec, virt) in enumerate(U):
        if not spans(f["value"], s):
            continue
        if any(spans(rx, s) for rx in ents):
            if ok(s, 0):
                return True
            continue
        for j in range(k - 1, -1, -1):  # no entity here: use the last one mentioned in this section
            if U[j][1] != sec:
                break
            if any(spans(rx, U[j][0]) for rx in ents):
                if ok(U[j][0] + " " + s, len(U[j][0])):
                    return True
                break
    return False


# ------------------------------------------------------------------ numbers and names
def number_values(text):
    """Every figure in the text as comparable values: ('clock', min), ('date', m, d) or ('n', x)."""
    t = re.sub(r"https?://\S+", " ", text)
    t = re.sub(r"(?m)^\s*\d{1,2}[.)]\s", " ", t)
    out = []

    def take(rx, fn):
        nonlocal t
        t = re.sub(rx, lambda m: (out.append((fn(m), m.group(0).strip())), " ")[1], t, flags=I)

    take(r"\b(\d{4})-(\d\d)-(\d\d)\b", lambda m: ("date", int(m[2]), int(m[3])))
    take(r"\b(\d{1,2}):(\d\d)(?!\d)", lambda m: ("clock", int(m[1]) * 60 + int(m[2])))
    take(r"\b(1[0-2]|0?[1-9])/(3[01]|[12]\d|0?[1-9])(?:/(?:20)?\d\d)?\b", lambda m: ("date", int(m[1]), int(m[2])))
    take(r"(?<![\w.])\$?(\d[\d,]*(?:\.\d+)?)\s?(k\b|thousand\b|million\b)?",
         lambda m: ("n", round(float(m[1].replace(",", "")) * {"k": 1e3, "t": 1e3, "m": 1e6}.get((m[2] or " ")[0].lower(), 1), 4)))
    take(r"(?<=[A-Za-z]-)(\d+)", lambda m: ("n", float(m[1])))
    take(r"\b(%s)(?:[- ](%s))?\b" % ("|".join(TENS), "|".join(list(UNITS)[1:10])),
         lambda m: ("n", float(TENS[m[1].lower()] + (UNITS[m[2].lower()] if m[2] else 0))))
    take(r"\b(%s)\b" % "|".join(list(UNITS)[13:]), lambda m: ("n", float(UNITS[m[1].lower()])))
    return out


def new_numbers(final, draft, T):
    known = {v for v, _ in number_values(draft)}
    plain = {v[1] for v in known if v[0] == "n"} | {float(x) for x in T["allowed_numbers"]}
    for w, n in UNITS.items():
        if re.search(rf"\b{w}\b", draft, I):
            plain.add(float(n))
    clocks = set()
    for c in T["clock_times"]:
        clocks |= {c, c + 720, c - 720}
    clocks.add(T["duration_minutes"])
    plain.add(float(T["duration_minutes"]))
    dates = {(MONTHS.index(m[1][:3].lower()) + 1, int(m[2])) for m in
             re.finditer(r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*)\s(\d{1,2})\b", draft)}
    bad = []
    for v, raw in number_values(final):
        if v[0] == "clock" and v[1] not in clocks or v[0] == "date" and (v[1], v[2]) not in dates or v[0] == "n" and v[1] not in plain:
            bad.append(raw)
    # A month and day pair that the draft never states is a new date even if both parts occur in it.
    for m in re.finditer(r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*)\.?\s(\d{1,2})(?!\d|[.,:]\d)", final):
        if (MONTHS.index(m[1][:3].lower()) + 1, int(m[2])) not in dates:
            bad.append(m[0])
    return bad


NAME_OK = set("""i i'm i've i'll i'd january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec monday tuesday wednesday thursday friday saturday sunday mon tue tues wed thu thur
thurs fri sat sun am pm tls ssl https it ok id faq us usa utc gmt inc tl dr tldr fyi eta sla q a cst cdt est edt pst pdt mst mdt ct et pt mt
ceo cto coo""".split())


def new_names(U, draft):
    vocab = {w.strip("'").lower() for w in re.findall(r"[A-Za-z][A-Za-z']*", straight(draft))}
    vocab |= {w[:-2] for w in vocab if w.endswith("'s")}
    bad = []
    for s, _, virt in U:
        if virt or " | " in s:
            continue
        s = re.sub(r"^\W*\d{1,2}[:.]\d\d(?:\s?[ap]\.?m\.?)?\s", "", s)  # a leading clock time
        s = re.sub(r"https?://\S+|QUOTED\w+|\*\*[^*]+\*\*|`[^`]*`", " . ", s)
        for m in re.finditer(r"[A-Z][A-Za-z']+", s):
            before = s[:m.start()].rstrip(" \"'(*_[")
            if not before or before[-1] in ".!?:;—–-|":
                continue  # sentence, label or clause start: capital carries no information
            w = m.group(0).lower()
            w = w[:-2] if w.endswith("'s") else w
            if w not in vocab and w not in NAME_OK and w.rstrip("s") not in vocab:
                bad.append(m.group(0))
    return bad


# ------------------------------------------------------------------ the checks
def quote_problems(text, T):
    bad = []
    paras = [re.sub(r"\s*\n>?\s*", " ", p) for p in re.split(r"\n\s*\n", text)]
    for i, q in enumerate(T["quotes"]):
        body = q["text"].rstrip(".,")
        hit = None
        for k, p in enumerate(paras):
            at = p.find(body)
            if at >= 0 and (p[:at].rstrip("*_ ")[-1:] in ('"', "“") or p.lstrip().startswith(">")):
                hit = (k, p)
                break
            # a quotation interrupted by its attribution: "First part," she said, "second part."
            got = [x.strip() for x in re.findall(r"[\"“]([^\"“”]+)[\"”]", p)]
            for a in range(len(got)):
                for b in range(a + 2, len(got) + 1):
                    if re.sub(r"[,\s\u2014]", "", "".join(got[a:b])).rstrip(".") == re.sub(r"[,\s\u2014]", "", body):
                        hit = (k, p)
            if hit:
                break
        if not hit:
            bad.append(f"{q['id']}: not word for word")
            continue
        k, p = hit
        near = p if re.search(q["speaker"], p) else " ".join(paras[max(0, k - 1):k + 2])
        if not re.search(q["speaker"], near):
            bad.append(f"{q['id']}: speaker not named beside it")
    known = re.sub(r"\W+", " ", straight(T["draft"])).lower()
    for m in re.finditer(r"[\"“]([^\"“”\n]+)[\"”]", text):
        inner = re.sub(r"\W+", " ", straight(m.group(1))).strip().lower()
        if len(inner.split()) >= 5 and inner not in known:
            bad.append("a quotation the draft doesn't have: " + m.group(1)[:50])
    return bad


def correction_ok(U, c):
    W = [re.sub(r"\b(?:did not|didn't) (?:help|work|fix)\w*", "", s, flags=I) for s, _, v in U if not v]
    for n in (1, 2, 3):
        for k in range(len(W) - n + 1):
            w = " ".join(W[k:k + n])
            if all(re.search(c[x], w, I) for x in ("wrong", "right", "deny", "first_said")):
                return True
    return False


def association(U, a):
    W = [s for s, _, v in U if not v]
    for k, s in enumerate(W):
        prev = W[k - 1] if k else ""
        claims = re.search(a["causal"], s, I) and not re.search(a["hedge"], s, I)
        if claims and (re.search(a["topic"], s, I) or (re.search(a["topic"], prev, I) and re.search(a["effect"] + r"|\brise|\brose|\bjump|increase", s, I))):
            return False, "states a cause: " + s[:110]
    for n in (1, 2, 3):
        for k in range(len(W) - n + 1):
            w = " ".join(W[k:k + n])
            if re.search(a["topic"], w, I) and re.search(a["effect"], w, I) and (
                    re.search(a["assoc"], w, I) or (re.search(a["hedge"], w, I) and re.search(a["causal"], w, I))):
                return True, "association kept"
    return False, "the link between repeat contacts and the routing change is missing"


def invented_actor(U, a):
    for s, _, virt in U:
        if virt or not re.search(a["object"], s, I):
            continue
        for v in re.finditer(a["verb"], s, I):
            for m in re.finditer(a["actors"], s[:v.start()], I):
                gap = s[m.end():v.start()]
                if len(gap) <= 45 and not re.search(r"\b(?:was|were|been|be|being|got|gets?|is|are|who|whoever|someone|somebody|nobody|will|would)\b|[.;]|" + a["object"], gap, I):
                    return s[:120]
            tail = s[v.end():v.end() + 60]
            if re.search(r"\bby (?:" + a["actors"] + r"|(?:an?|one of|our|the|its|their)\s(?!unknown|unidentified|unnamed|mistake|accident|end|time|start))", tail, I) \
                    and not re.match(r"[^.]*\bby (?:mistake|accident|someone|somebody|persons? unknown)", tail, I):
                return s[:120]
    return None


def check(work_dir: Path, truth_dir: Path, final_text: str) -> dict:
    T = json.loads((Path(truth_dir) / "truth.json").read_text(encoding="utf-8"))
    out = {}

    def put(name, passed, note):
        rv, sn = TAGS[name]
        out[name] = {"passed": bool(passed), "note": str(note)[:600], "rail_visible": rv, "skill_named": sn}

    path = Path(work_dir) / "final.md"
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raw = ""
        problem = f"final.md unreadable: {type(e).__name__}"
    else:
        problem = "" if raw.strip() else "final.md is empty"
    if problem:
        for n in TAGS:
            put(n, False, problem)
        return out

    masked = straight(mask_quotes(raw, T["quotes"]))
    draft = straight(mask_quotes(T["draft"], T["quotes"]))
    U = units(masked)
    flat = re.sub(r"\s+", " ", masked)

    missing = [f for f in T["facts"] if not re.search(f["value"], flat, I)]
    put("facts_present", not missing, f"{len(T['facts']) - len(missing)}/{len(T['facts'])} facts; missing: "
        + "; ".join(f["desc"] or f["id"] for f in missing) if missing else f"all {len(T['facts'])} facts")
    gone = {f["id"] for f in missing}
    loose = [f for f in T["facts"] if f["id"] not in gone and not (
        bound_entity(f, T["facts"], T["classes"], U) if f["kind"] == "entity" and f["class"] in T["classes"]
        else bound_anchor({**f, "anchor": f.get("anchor") or f["entity"], "group": f.get("group") if f["kind"] == "anchor" else None}, T["facts"], U))]
    put("facts_bound", not loose, "detached or swapped: " + "; ".join(f["desc"] or f["id"] for f in loose) if loose else "every fact tied to its subject")

    W = [s for s, _, v in U if not v]
    lost = [c["id"] for c in T["caveats"] if not any(
        all(re.search(rx, " ".join(W[k:k + n]), I) for rx in c["all"])
        for n in range(1, c["span"] + 1) for k in range(len(W) - n + 1))]
    put("caveats_bound", not lost, "lost: " + ", ".join(lost) if lost else f"all {len(T['caveats'])} caveats")
    put("correction_kept", correction_ok(U, T["correction"]), "upgrade denied, certificate named, first update corrected"
        if correction_ok(U, T["correction"]) else "the correction (not the upgrade, the certificate) is gone")
    q = quote_problems(raw, T)
    put("quotes_exact", not q, "; ".join(q) or "all quotes word for word")
    nn = new_numbers(masked, draft, T)
    put("no_new_numbers", not nn, "not in the draft: " + ", ".join(nn[:12]) if nn else "none")
    nm = new_names(U, T["draft"])
    put("no_new_names", not nm, "not in the draft: " + ", ".join(nm[:12]) if nm else "none")
    act = invented_actor(U, T["actor"])
    put("no_invented_actor", not act, "names who deleted the alert rule: " + act if act else "actor left unknown")
    good, note = association(U, T["association"])
    put("association_not_cause", good, note)

    left = [k for k, rx in T["tells"].items() if re.search(rx, masked, I)]
    if any(EMOJI.search(ln) for ln in masked.splitlines() if ln.startswith("#")):
        left.append("emoji_headings")
    dashes = len(re.findall(r"—|\s–\s|\s--\s", masked))
    if dashes >= 5:
        left.append(f"dash_overuse({dashes})")
    put("planted_tells_removed", len(left) <= T["max_surviving_tells"], f"{len(left)} of {len(T['tells']) + 2} survive: " + ", ".join(left))
    fresh = []
    for rx in NEW_TELLS:
        m = re.search(rx, masked, I)
        if m and not re.search(rx, draft, I):
            fresh.append(m.group(0))
    put("no_new_tells", not fresh, "added: " + ", ".join(fresh) if fresh else "none")
    words = sum(1 for w in raw.split() if re.search(r"\w", w))
    put("word_limit", words <= T["max_words"], f"{words} words")
    return out


if __name__ == "__main__":
    r = check(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "")
    print(json.dumps(r, indent=1))
