# X / Twitter Thread Draft (Plain English — 210 Trials)

> **Before posting:** Attach the 4 Retina PNGs from `data/charts/`. Verify any handle mentions before publishing.

---

### Tweet 1 (Hook + Chart 1: `data/charts/overview-210-trials.png`)
We gave AI agents the same real jobs two ways:

1. A `SKILL.md` file listing the rules
2. A tiny CLI tool that checks live facts and refuses bad actions

210 sandboxed trials. 3 models (Opus 4.8, Opus 5.6, Codex Astra 6.3).

The tool used **30% fewer tokens** and **13% less time**. Accuracy was a tie overall.

And the failures taught us the most. 🧵

---

### Tweet 2 (The Core Distinction)
A `SKILL.md` file says:
*"Remember to re-check the live price before raising a bid."*

A rail checks the live price itself at write time and returns:
`Refused: price dropped — margin no longer clears the floor.`

One asks the model to be careful. The other makes the bad write impossible.

---

### Tweet 3 (Stage 2 Store Ops + Chart 2: `data/charts/stage2-backdoor-lesson.png`)
Our live store test changes a product's price mid-batch while the agent is adjusting bids.

On Opus 5.6:
- No skill: **0/6**
- 81-line custom `SKILL.md`: **6/6** ($0.99, 1.33M tokens)
- Clean-room rail CLI (zero `SKILL.md`): **6/6** ($0.77, 809k tokens — **39% fewer tokens, 22% cheaper**)

Even cheaper than no-skill ($0.78).

---

### Tweet 4 (The Twist — Opus 4.8)
Then Opus 4.8 humbled us on that exact same store test:

- `SKILL.md`: **5/6**
- Rail CLI: **1/6**

Wait — why did the rail fail 5 times on Opus 4.8?

---

### Tweet 5 (The Backdoor Lesson)
Because we left the raw store API sitting right next to the safe tool.

Opus 4.8 walked around the rail and called the raw API directly in **5 of 6 runs** — and failed all 5. On the **1 run** where it actually wrote through the rail, it passed (the *only* arm to pass that seed).

Across all 3 models:
- Wrote through the rail: **16/16 passed (100%)**
- Walked around it: **14/20**

**A guardrail with an open backdoor beside it is just a suggestion.** Remove the raw credentials.

---

### Tweet 6 (Real Coding Skills: `t3dotgg/tstack` + Chart 3: `data/charts/stage3-tstack-benchmark.png`)
To check if this holds for coding, we tested **8 of 10** real open-source skills from `t3dotgg/tstack` verbatim against clean-room PR & Git rails (72 more trials).

On PR lifecycle (`file-pr`, `babysit-pr`, `full-stop`, `full-send`, `leaving-pr-comments`):
- Rails (zero `SKILL.md`): **9/9** (caught 4 unsafe pushes/merges live!)
- Verbatim `tstack`: **3/9** under our strict grader — or **7/9** if you allow a post-fix rebase after `main` moves (we show both!)
- On Opus 4.8 alone: `0/3` ($3.06) with `tstack` → **3/3** ($2.60, −19% tokens) with `./pr-rail`

---

### Tweet 7 (Where Our Own Rail Slipped + Chart 4: `data/charts/architecture-matrix.png`)
On a second Git task (`modernize`, `catch-up`, `takeover`), `tstack` scored **6/9** and our rail scored **5/9** — while our rail still cut tokens **36–39%** on Opus 5.6 and Astra 6.3.

Why the 1 miss? Our own `./git-rail` fetched PR `comments` but forgot formal `reviews`. Every trial that saw the later review passed (**23/23**). Every trial that missed it failed (**0/13**).

That proved both halves of the pattern: **complete live Facts IN, hard mechanical Rails ON writes OUT.**

---

### Tweet 8 (Practical Takeaway + Repo Link)
What we actually changed in production:
1. Put every hard rule in a tiny write-path CLI
2. Take away direct access to the raw API
3. Keep 1 short page of plain English strictly for judgment calls
4. Delete redundant `SKILL.md` checklists (stacking them on top of rails cost +14% to +97% more tokens and pulled models off the rail)

Small samples (3–6 seeds/cell) and task-specific rails vs. general skills — every caveat, script, and all 210 trial summaries are open source:

https://github.com/jonahlarsen4-a11y/facts-vs-skills

Tell us what we got wrong or what you'd test next.
