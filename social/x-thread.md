# X / Twitter Thread Draft (Plain English — 156 Clean Production Trials + 144 Diagnostic Trials)

> **Before posting:** Attach the 4 Retina `3200×1800` PNGs from `data/charts/`. Verify any handle mentions before publishing.

---

### Tweet 1 (Hook + Chart 1: `data/charts/01-clean-benchmarks-overview.png`)
We tested giving AI agents the exact same production jobs two ways:

1. A `SKILL.md` file listing the rules
2. A small CLI tool that checks live facts and refuses bad writes ("Facts + Hard Rails")

156 clean sandboxed trials across 3 models (Opus 4.8, Opus 5.6, Codex Astra 6.3) and 4 workflows — store ops, prod deploys/SQL/Stripe, and real `t3dotgg/tstack` coding skills.

Rails hit **95% clean pass (264/264 mechanical checks)** with **34% fewer tokens, 23% lower Claude cost, and 19% less time** than `SKILL.md`.

Even better: we kept every failure we hit along the way. 🧵

---

### Tweet 2 (The Core Distinction)
A `SKILL.md` file says:
*"Check replica lag before deploying, include a WHERE clause under 500 rows, and don't double-refund."*

A rail checks live state right before writing and exits 1:
`Refused: accounts-api replica lag is 4,020 ms (limit 250 ms).`

One asks the model to be careful. The other makes the bad write impossible.

---

### Tweet 3 (Store Ops + Prod Deploys/SQL/Stripe + Chart 2: `data/charts/02-store-and-deploy-savings.png`)
On our two stateful ops workflows — live store/ads ops (48 trials) and prod deploys + SQL row caps + Stripe refunds (36 trials) — single-CLI rails (`0 SKILL.md`) went **21/21 (100%)** across all 3 models:

- Store ops: **−49% input tokens, −38% Claude USD, −26% time** vs. `SKILL.md`
- Deploy / SQL / Stripe: **−43% input tokens, −28% Claude USD, −8% time** vs. `SKILL.md`
- Cheaper and fewer tokens than even **no-skill vanilla** on every Claude model

And `./ops` + `./ship-ops` blocked **31 real live bad writes** at runtime (separate from dry-runs) and recovered cleanly.

---

### Tweet 4 (What Happened When We Stacked `SKILL.md` On Top)
"Why not use BOTH rails AND `SKILL.md`?"

We tested it on every seed.

Adding `SKILL.md` on top of working rails added:
- **+101% input tokens / +67% USD** on Store Ops (zero accuracy gain)
- **+82% input tokens / +44% USD** on Deploy/SQL/Stripe (zero accuracy gain)
- **+49% tokens / +29% USD** across all 156 clean trials for +1 pass (`38/39` vs `37/39`, *p* = 1.0)

Once the hard rules live in code, prose checklists mostly burn tokens.

---

### Tweet 5 (Real Open-Source Coding Skills: `t3dotgg/tstack` + Chart 3: `data/charts/03-tstack-coding-benchmark.png`)
To check if this holds on real coding skills, we ran **8 of 10** skills from `t3dotgg/tstack` verbatim against clean-room PR & Git rails (72 clean trials on real Git + mock `gh`).

- **PR Lifecycle:** `./pr-rail` went **9/9 (100%)** (4 live unsafe pushes/merges blocked; Opus 4.8 jumped `0/3 $3.06 → 3/3 $2.60`). Verbatim `tstack`: **3/9** strict (*p* = 0.031) or **7/9** if you allow a post-fix rebase after `main` moves (we show both!).
- **Git Maintenance (fixed `+reviews`):** `./git-rail` hit **7/9 (`8/9` stacked) & 100% mechanical checks** vs. `tstack` **6/9 (`0/3` on Opus 4.8)**, cutting tokens **−16% to −25%** on frontier models (Claude USD flat on Git).

---

### Tweet 6 (The 3 Mistakes That Broke Our Own Rails + Chart 4: `data/charts/04-three-lessons-and-pattern.png`)
We also published all **144 earlier diagnostic trials** showing the 3 ways rails fail if you build them sloppily:

1. **Open backdoor:** Leaving raw `./store-api` beside `./ops` let Opus 4.8 bypass it 5/6 times (`1/6 → 4/4` once hidden).
2. **Incomplete facts:** Our first `./git-rail` fetched PR `comments` without formal `reviews` (`5/9 → 7/9` once added).
3. **Buggy writable rail:** A 4-line retry bug in `./ship-ops` v1 dropped Claude to `0/12` (safe refusals) while Codex **patched the rail file live** to finish (`6/6` tampering!). Fixing those 4 lines took it to `9/9`, 0 tampering.

---

### Tweet 7 (Honest Caveats + Open-Source Repo)
Full honesty before you cite anything:
- On Store Ops & Deploy, rails & skills **tied on accuracy** (`21/21` each) — the win is runtime safety + **−43% to −49% fewer tokens**
- Small samples (3–4 seeds/cell), simulated offline backends, and task-specific rails vs. general-purpose `tstack`
- One exception: Opus 5.6 wall time was slightly slower on Deploy rails despite −47% tokens & −26% USD

Everything — harness, checkers, drop-in Python rail starter, 11-slide deck, and all 366 audited trial summaries — is MIT open source:

https://github.com/jonahlarsen4-a11y/facts-vs-skills

What workflows are you moving from `SKILL.md` into deterministic tools?
