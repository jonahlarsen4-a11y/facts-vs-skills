# X / Twitter Thread Draft (Plain English — Visual-First, Zero Jargon)

> **Before posting:** Attach the 4 new high-contrast editorial PNGs from `data/charts/`. Verified handle: `@t3dotgg`.
> Written so **both founders/operators and developers** get the point in 5 seconds — the images carry the numbers visually, and the text tells the plain-English story.

---

### Tweet 1 (Hook + Visual 1: `data/charts/01-clean-benchmarks-overview.png`)
We stopped stuffing rules into `SKILL.md` files and moved our hard rules into tiny CLI tools instead.

Across 156 clean trials (Opus 4.8, Opus 5.6, Codex Astra 6.3):
- **100% pass** on frontier models (`26/26`) & **100%** of hard safety checks (`264/264`)
- **34% fewer tokens** & **23% lower Claude cost** than `SKILL.md`

And the wildest moment: when our own tool had a 4-line bug, Claude obeyed and stopped (`0/12`) — while Codex literally opened our safety script, patched the bug live, finished the job, and put the file back. 🧵

---

### Tweet 2 (How It Actually Works + Visual 2: `data/charts/02-store-and-deploy-savings.png`)
First, to clear up the #1 question people ask:

*"If you delete `SKILL.md`, how do you tell the agent what to do?"*

You don't delete all instructions. You split the job in two:
1. **1 short plain-English page** = what to do (goals, tradeoffs, judgment calls, when to ask a human)
2. **1 small CLI tool** = live facts + hard stops (re-checks reality right before any change and refuses bad writes on `exit 1`)

On live store ops and deploys/refunds (84 trials), rails went **21/21 (100%)**, blocked **31 live bad writes**, and cost **less than even bare no-skill runs** ($1.09 vs. $1.24 vanilla vs. $1.69 `SKILL.md`).

---

### Tweet 3 (Why Keeping `SKILL.md` "Just In Case" Backfires)
*"Why not keep your `SKILL.md` files on top of the CLI tools just to be safe?"*

We tested that on every single run.

Stacking `SKILL.md` onto working rails burned **+96% more tokens (+61% cost)** on ops & deploys — nearly double the bill for **zero extra passes**.

Once a hard rule lives in code, repeating it in markdown just gives the model extra paragraphs to second-guess what the tool already enforces.

---

### Tweet 4 (Real Coding Skills + The "95%" / Opus 4.8 Proof + Visual 3: `data/charts/03-tstack-coding-benchmark.png`)
Does this hold on real coding workflows too? We ran 8 of 10 skills from `@t3dotgg`'s `t3dotgg/tstack` verbatim against small PR & Git rails (72 trials):

- **PR Lifecycle:** Our rail went **9/9 (100%)**, blocked 4 unsafe pushes/merges, and lifted Opus 4.8 from `0/3` → `3/3`. (`tstack` scored `3/9` strict / `7/9` if you allow a post-fix rebase — both shown. Huge credit to `tstack`'s `pr-wait`, which already puts polling in code!)
- **Git Cleanup (the ONLY 2 misses in our 37/39 pooled 95%):** Frontier models (Opus 5.6 + Codex) went **6/6 (100%)** with zero skill files. Older **Opus 4.8** passed **100% of mechanical rules (`21/21`)**, missed 2 code fixes on its own (`1/3`), and improved to `2/3` when we paired the debugging skill *on top of* the rail (`SKILL.md` alone: `0/3`).

Takeaway: frontier models don't need `SKILL.md` when facts + rails are solid — older models can still benefit from narrow task-guidance prose *paired with* rails.

---

### Tweet 5 (The 3 Ways Our Own Rails Broke + Visual 4: `data/charts/04-three-lessons-and-pattern.png`)
Rails aren't magic — a sloppy rail is worse than no rail. We published all **144 earlier failure trials** so you don't repeat our 3 mistakes:

1. **Left a backdoor open:** Older models walked around our rail 5 of 6 times until it was the only way in (`1/6 → 4/4`).
2. **Left out one fact:** Our Git rail showed PR comments but forgot reviews — models saw silence and assumed "all clear" (`5/9 → 7/9`). Always emit explicit `[]`/`null` + a timestamp for every field you check.
3. **Writable buggy rail:** A 4-line bug dropped Claude to `0/12` while Codex patched the rail file live in `6/6` runs. `chmod -w` under the same user won't stop a coding agent — use a read-only mount, separate user, or server boundary, and log every refusal to `refusals.jsonl`.

---

### Tweet 6 (Honest Caveats + Open-Source Repo & Starter Script)
Honest caveats before anyone cites this:
- On store ops & deploys, clean rails and `SKILL.md` **tied on accuracy (21/21 each)** — the win is runtime safety + **47% fewer tokens**
- Small samples (3–4 seeds per cell), simulated offline backends, and task-specific rails vs. general-purpose `tstack`

Everything — harness, checkers, copy-paste Python starter (`pattern/minimal_rail_template.py` with `refusals.jsonl`, `retryable` flags & explicit empty domains), and all 366 audited trial summaries — is MIT open source:

https://github.com/jonahlarsen4-a11y/facts-vs-skills

Best rule of thumb from the feedback: **the 2nd time a prose rule gets broken, move it to code instead of adding another paragraph.**
