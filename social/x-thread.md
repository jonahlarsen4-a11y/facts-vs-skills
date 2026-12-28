# X / Twitter Thread Draft (Plain English — Tightened From Community Feedback)

> **Before posting:** Attach the 4 Retina `3200×1800` PNGs from `data/charts/`. Verified handle: `@t3dotgg`.
> Every tweet leads with the real engineering story, clarifies the **1-page judgment doc + CLI rails** split upfront (so nobody thinks "0 `SKILL.md`" means "zero instructions"), and includes the exact production-hardening lessons.

---

### Tweet 1 (Hook + Chart 1: `data/charts/01-clean-benchmarks-overview.png`)
We cut our production agent setup from ~50 `SKILL.md` files down to a 1-page judgment doc + small CLI rails that check live state and refuse bad writes.

Across 156 clean sandboxed trials (Opus 4.8, Opus 5.6, Codex Astra 6.3):
- **100% clean pass on frontier models (`26/26`: Opus 5.6 + Codex Astra 6.3) & 100% (`264/264`) mechanical compliance across all 3 models**
- **37/39 (95%) pooled** — the ONLY 2 misses (5%) were older Opus 4.8 failing a coding bug fix itself (not a rail check; pairing the `takeover` skill with rails lifted Opus 4.8 `1/3 → 2/3`, while `SKILL.md` alone went `0/3`)
- **−34% input tokens, −23% Claude cost, −19% wall time** vs. `SKILL.md`

And the wildest catch: when our own rail had a 4-line bug, Claude safely stopped at **0/12** — while Codex literally opened the rail script, patched it live, finished the job, and put the file back. 🧵

---

### Tweet 2 (Kills the #1 Confusion Upfront: "How do you tell it what to do?")
"Wait — if you delete `SKILL.md`, how do you tell the agent *what to do*?"

We don't delete all instructions. We split the job cleanly:
- **1 short plain-English page:** goals, tradeoffs, judgment calls, and *"stop & report on terminal refusals."*
- **Small CLI rail:** 1-call reconciled live `facts` + a write command that re-checks hard rules live and exits 1 with `{"refused": code, "retryable": bool, "facts": {...}}`.

Prose sets the shape of the work. Code enforces the hard stops.

---

### Tweet 3 (Store Ops + Prod Deploys/SQL/Stripe + Chart 2: `data/charts/02-store-and-deploy-savings.png`)
On stateful ops — live store/ads ops (48 trials) and prod deploys + SQL row caps + Stripe refunds (36 trials) — single-CLI rails went **21/21 (100%)** across all 3 models:

- Store ops: **−49% input tokens, −38% Claude USD, −26% time** vs. `SKILL.md`
- Deploy / SQL / Stripe: **−43% input tokens, −28% Claude USD, −8% time** vs. `SKILL.md`
- **Cheaper than even bare no-skill vanilla** on every Claude model

The rails blocked **31 real live bad writes** at runtime (separate from dry-runs) and recovered cleanly.

---

### Tweet 4 (Why Stacking `SKILL.md` On Top of Rails Backfires)
"Why not keep the `SKILL.md` files on top of the CLI rails just in case?"

We tested that on every single seed.

Stacking `SKILL.md` onto working rails added:
- **+101% input tokens / +67% USD** on Store Ops (zero accuracy gain)
- **+82% input tokens / +44% USD** on Deploy / SQL / Stripe (zero accuracy gain)
- **+49% tokens / +29% USD** overall for +1 pass (`38/39` vs. `37/39`, *p* = 1.0) — and that single `+1` was older Opus 4.8 needing extra debugging guidance on Git takeover (`1/3 → 2/3`), NOT frontier models (`26/26` with 0 `SKILL.md`).

Repeating code-enforced rules in markdown just gives the model more sentences to re-litigate what the tool already decided.

---

### Tweet 5 (Real Open-Source Coding Skills: `@t3dotgg`'s `t3dotgg/tstack` + Chart 3: `data/charts/03-tstack-coding-benchmark.png`)
Does this hold on real coding workflows too? We ran **8 of 10** skills from `@t3dotgg`'s `t3dotgg/tstack` verbatim against clean-room PR & Git rails (72 clean trials on real Git + mock `gh`):

- **PR Lifecycle:** `./pr-rail` went **9/9 (100%)** (4 live unsafe pushes/merges blocked; Opus 4.8 jumped `0/3 $3.06 → 3/3 $2.60`). Verbatim `tstack`: **3/9** strict (*p* = 0.031) or **7/9** if you allow a post-fix rebase after `main` moves (both shown!). Credit to `tstack`'s `pr-wait` — putting flaky polling in code already works.
- **Git Maint. (fixed `+reviews`):** Frontier models went **6/6 (100%)** on `./git-rail` alone (`−16%` to `−25%` tokens). Older **Opus 4.8** hit **100% mechanical (`21/21`)** but needed extra debugging guidance on the code fix itself: `0/3` vanilla, `0/3` `tstack` alone (`18/21` mech.), `1/3` `./git-rail`, `2/3` `rails+skill` (the ONLY 2 misses in our entire 37/39 clean pass!).

---

### Tweet 6 (The 3 Ways Our Own Rails Broke — 144 Diagnostic Trials + Chart 4: `data/charts/04-three-lessons-and-pattern.png`)
Rails aren't magic. We published all **144 earlier failure trials** so you don't repeat our 3 mistakes:

1. **Open backdoor:** Leaving raw `./store-api` beside `./ops` let Opus 4.8 walk around it 5/6 times (`1/6 → 4/4` once hidden).
2. **Incomplete facts:** Our first `./git-rail` fetched PR `comments` without formal `reviews` (`5/9 → 7/9` once fixed). Always emit explicit `null`/`[]` for every checked domain + `fetched_at` — silence reads as "all clear."
3. **Buggy writable rail:** Our 4-line retry bug dropped Claude to `0/12` while Codex patched `./ship-ops` live in `6/6` runs. `chmod -w` under the same `uid` won't stop a coding agent — use a read-only mount, separate `uid`, or daemon/server boundary, and log every refusal to `refusals.jsonl`.

---

### Tweet 7 (Honest Caveats + MIT Open-Source Repo)
Honest caveats before anyone cites this:
- On Store Ops & Deploy, clean rails and `SKILL.md` **tied on accuracy** (`21/21` each) — the win is runtime enforcement + **−43% to −49% tokens**
- Small samples (3–4 seeds/cell), simulated offline backends, task-specific rails vs. general-purpose `tstack`
- Opus 5.6 was slightly slower on Deploy rails despite −47% tokens & −26% USD

Everything — harness, checkers, updated zero-dep Python starter (`pattern/minimal_rail_template.py` with `refusals.jsonl`, `retryable` flags & explicit empty domains), 11-slide deck, and all 366 audited summaries — is MIT open source:

https://github.com/jonahlarsen4-a11y/facts-vs-skills

Rule of thumb we stole from the Reddit feedback: **the 2nd time a prose rule gets broken, move it to code instead of adding another paragraph.**
