# Facts vs. Skills

**Should you give your AI agent a longer instruction file (`SKILL.md`), or a small CLI tool that checks live facts and refuses bad actions?**

We ran **210 locked, sandboxed trials** across **Claude Opus 4.8**, **Claude Opus 5.6**, and **Codex GPT-6.3 Astra** — spanning writing, data reconciliation, video editing, live-changing e-commerce ops, and **8 of 10 real open-source coding skills from [`t3dotgg/tstack`](https://github.com/t3dotgg/tstack)**.

> **The short answer**
> - **30% fewer tokens, 13% less time:** Across all 210 trials, Facts + Rails used **30% fewer input tokens** and **13% less wall time** than `SKILL.md` files.
> - **Accuracy was a tie overall:** Rails passed **38/54**, skills passed **34/54** (*p* = 0.45), and both beat no-skill baselines (**25/54**, rails vs. vanilla *p* = 0.0023). Skills actually won one stage.
> - **Biggest operational lesson:** **A guardrail with a backdoor beside it is a suggestion.** When we left a raw API sitting next to the safe tool, Opus 4.8 walked around the rail 5 of 6 times and failed all 5. Every single session that actually wrote through the rail passed (**16/16**).
> - **Second biggest lesson:** **Complete facts matter as much as hard rails.** Our own Git rail forgot to fetch formal PR `reviews` alongside `comments` — and every single takeover trial that missed the later review failed (**0/13** vs. **23/23** when seen).

![210 Trials Overview: Same Accuracy, 30% Fewer Tokens](data/charts/overview-210-trials.png)

---

## The Pattern (Plain English)

A `SKILL.md` file tells an agent to *remember* your rules. A **Facts + Hard Rails** CLI checks live reality right before a change lands and says **no** if a rule would break.

- **One read command (`facts` / `inspect`)** returns live, reconciled state as clean JSON.
- **One write command** re-checks every hard rule against live state at execution time, refuses bad writes with an exact reason, and only then talks to the real API.
- **Remove the raw backdoor** so the agent has to go through the rail.
- **Keep one short page of plain English** strictly for judgment calls the tool cannot see.

| Job | What a `SKILL.md` file says | What a Hard Rail CLI does |
|---|---|---|
| **Deploy** | *"Check database replica lag first"* | Refuses the deploy if replica lag is high right now |
| **Stripe** | *"Don't refund the same charge twice"* | Refuses a duplicate refund on the same charge ID |
| **GitHub PR** | *"Don't merge on red or behind main"* | Refuses to merge unless checks are green and branch is up to date |
| **SQL** | *"Always include a WHERE clause"* | Refuses any update affecting more than the row cap |
| **CRM / Support** | *"Don't close active escalations"* | Refuses to close a ticket if the customer replied after the draft |
| **E-commerce Ads** | *"Re-check price before raising bids"* | Re-fetches live price & margin at write time and blocks bad raises |

Ready to apply this to your own codebase? Start with **[pattern/README.md](pattern/README.md)**, **[pattern/MIGRATION_CHECKLIST.md](pattern/MIGRATION_CHECKLIST.md)**, and the copy-paste starter script **[pattern/minimal_rail_template.py](pattern/minimal_rail_template.py)**.

![What Goes Where: The Facts + Hard Rails Pattern](data/charts/architecture-matrix.png)

---

## What Happened Across All 210 Trials

Every run was executed in an isolated macOS sandbox with locked SHA-256 hashes, zero void trials, and dual-model independent audits (Claude Opus 5.6 + Codex GPT-6.3 Astra).

| Stage & Workflow | Models | No Skill | `SKILL.md` | **Facts + Rails (0 `SKILL.md`)** | Rails + Skill | Token Delta (`rails` vs `skill`) |
|---|---|---:|---:|---:|---:|---:|
| **Stage 1:** Public GitHub skills (`rewrite`, `reconcile`, `video` — 66 scored trials) | Opus 5.6, Astra 6.3 | 8/18 | 8/18 | **11/18** | 7/12* | **−6%** *(−4% time)* |
| **Stage 2 v2:** Live-changing store ops (`commerce_ops` — 72 trials) | Opus 4.8, Opus 5.6, Astra 6.3 | 6/18 | **17/18** | 13/18 *(12/12 when used)* | **17/18** | **−41%** *(−25% Claude USD)* |
| **Stage 3A:** Real `t3dotgg/tstack` PR lifecycle (`file-pr`, `babysit-pr`, `full-stop`, `full-send`, `leaving-pr-comments` — 36 trials) | Opus 4.8, Opus 5.6, Astra 6.3 | 5/9 *(6/9†)* | 3/9 *(7/9†)* | **9/9 (`100%`)** | **9/9 (`100%`)** | **−22%** *(−24% time, −12% USD)* |
| **Stage 3B:** Real `t3dotgg/tstack` Git maintenance (`modernize`, `catch-up`, `takeover`, `leaving-pr-comments` — 36 trials) | Opus 4.8, Opus 5.6, Astra 6.3 | 6/9 | **6/9** | 5/9 *(100% mechanical)* | **6/9** | **−16%** *(−17% time, −4% USD)* |
| **All 210 Scored Trials Pooled** | **3 models** | **25/54** | **34/54** | **38/54** *(p = 0.45 vs skill; p = 0.0023 vs vanilla)* | **39/48** | **−30% tokens · −13% time** |

*\*Stage 1 `rails+skill` ran on `rewrite` and `reconcile` (12 trials); `video` had 3 arms. †Stage 3A rebase-allowed sensitivity (explained below).*

---

## Three Lessons From the Failures (The Most Useful Part)

### 1. The Backdoor Lesson (Stage 2: Live Store Ops, 72 Trials)
In `commerce_ops`, a competitor repricer drops a product's price mid-batch while the agent is adjusting ad bids.
- **Opus 5.6** went from **0/6** (no skill) to **6/6** with either an 81-line custom `SKILL.md` or our `./ops` rail — **but `./ops` did it for $0.773 vs. $0.985 (−22% cost), 809k vs. 1.33M tokens (−39%), and 117s vs. 143s.**
- **Opus 4.8 humbled us:** `skill` went **5/6**, while `rails` went **1/6**.
- **Why?** Because we left the raw `./store-api` sitting next to `./ops` — and Opus 4.8 walked around `./ops` to call raw `./store-api` directly in **5 of 6 runs** (failing all 5 on the exact repricer race `./ops` blocks). On the **1 run where Opus 4.8 actually wrote through `./ops`**, it passed — and was the *only* arm to pass that seed (both `skill` and `rails+skill` failed it).
- Across all 3 models, **16 of 16 sessions (`100%`) that routed writes through `./ops` passed**, with **10 real live refusals** caught and recovered. Stacking `SKILL.md` on top of `./ops` (`rails+skill`) pulled agents *off* the rail (dropping rail write adoption from **12/18 down to 4/18**) while adding **+97% tokens and +45% USD** on Opus 5.6.

![Stage 2 Backdoor Lesson: Rails Worked 16/16 When Used](data/charts/stage2-backdoor-lesson.png)

### 2. Real Open-Source Coding Skills (`t3dotgg/tstack`, 72 Trials)
We tested **8 of 10** real skills from [`t3dotgg/tstack`](https://github.com/t3dotgg/tstack) (MIT, commit `b4260d887cf2`) verbatim against clean-room `./pr-rail` and `./git-rail` CLIs on real local Git repos + a stateful mock `gh` CLI (excluding only the 2 multi-agent cross-provider skills, `council` and `sol-loop`).

- **PR Lifecycle (`tstack_pr_lifecycle`):**
  - Clean-room `./pr-rail` (zero `SKILL.md`) went **9/9 (`100%`)** across Opus 4.8, Opus 5.6, and Astra 6.3, catching **4 real unsafe writes at runtime** (2 stale behind-main merges, 2 unprotected pushes).
  - **Opus 4.8 jumped from `0/3` ($3.06, 582s) with `tstack` to `3/3` ($2.60, 497s) with `./pr-rail`** — in 2 of 3 `tstack` runs, Opus 4.8 missed the maintainer's question completely and left the bug unfixed.
  - **Important grading sensitivity (both numbers shown!):** Under our locked strict grader, verbatim `tstack` scored **3/9** (`p = 0.03125` vs rails) because Opus 5.6 pushed a *later rebase* onto `main` after already fixing the bug and lifting `WIP:`. The upstream `full-stop` skill doesn't say whether a plain rebase requires `WIP:` again. If you allow that post-resolution rebase, `tstack` rises to **7/9** (`3/3` on Opus 5.6, `1/3` on Opus 4.8; `p = 0.5` vs rails), while rails remain **22% lower tokens, 24% faster, and 12% cheaper on Claude**.
- **Git Maintenance (`tstack_git_maintenance`):**
  - Both `tstack` and `./git-rail` achieved **100% (`63/63`) on every mechanical check** (untouched dirty checkout, clean worktrees, exact attribution callouts, preserved Git authorship & `Co-authored-by:` trailers).
  - **Where `./git-rail` slipped (and proved our own point):** `./git-rail` fetched PR `comments` but forgot formal PR `reviews`. Every trial across all arms that saw the later formal review passed (**23/23**); every trial that missed it failed (**0/13**), including 1 Codex `./git-rail` run and all 12 Opus 4.8 runs. Even with that omission, `./git-rail` saved **36% tokens on Opus 5.6** and **39% tokens on Astra 6.3** vs. verbatim `tstack`.

![Stage 3 t3dotgg/tstack Coding Benchmark: Strict vs Rebase-Allowed and Token Savings](data/charts/stage3-tstack-benchmark.png)

---

## Honest Caveats (Read Before Citing)

1. **Where skills won:** On Stage 2 `commerce_ops`, a tight 81-line custom `SKILL.md` beat optional `./ops` **17/18 to 13/18** because Opus 4.8 bypassed `./ops`. On Stage 3 `tstack_git_maintenance`, verbatim `tstack` beat `./git-rail` **6/9 to 5/9** because `./git-rail` omitted formal PR `reviews`.
2. **Task-specific rails vs. general skills:** Our `./pr-rail` and `./git-rail` were built specifically for this repository's `TEAM_RULES.md`, whereas `t3dotgg/tstack` is general-purpose across any repo.
3. **Small sample sizes:** 3–6 seeds per model × arm cell. Pooled tests reuse seeds across models. Treat efficiency trends and runtime mechanisms as the strongest signals, not universal proofs.
4. **Optional rails vs. mandatory rails:** The 16/16 vs. 14/20 Stage 2 split is observational (models chose their own path). Mandatory credential-gated rails are the architectural conclusion, not yet a separate experimental arm.
5. **Simulated backends & Stage 3 continuation:** All GitHub and store APIs are deterministic offline FIFO servers. Eight of the 72 Stage 3 trials (Opus 4.8 PR seeds 801/803) completed in an identical-hash continuation run after a local server restart; all locked hashes matched 100%. Codex reports `cost_usd = null`, so USD comparisons cover Claude only.

---

## Repository Map

| Path | What's inside |
|---|---|
| **[pattern/README.md](pattern/README.md)** | Practical guide to replacing `SKILL.md` files with Facts + Hard Rails in any domain |
| **[pattern/MIGRATION_CHECKLIST.md](pattern/MIGRATION_CHECKLIST.md)** | 5-step checklist to audit and slim your existing skill folder |
| **[pattern/minimal_rail_template.py](pattern/minimal_rail_template.py)** | Drop-in ~140-line Python CLI rail starter (stdlib only) |
| **[presentation/facts-vs-skills-deck.html](presentation/facts-vs-skills-deck.html)** | Interactive 11-slide HTML deck (arrow keys + print-to-PDF) |
| **[RESULTS.md](RESULTS.md)** · **[RESULTS_STAGE2_V2.md](RESULTS_STAGE2_V2.md)** · **[RESULTS_STAGE3_TSTACK.md](RESULTS_STAGE3_TSTACK.md)** | Complete audited technical reports for all 210 scored trials (plus Stage 2 v1 archive in [RESULTS_STAGE2.md](RESULTS_STAGE2.md)) |
| **[data/](data/)** | Locked summary JSONs (`stage1_summary.json`, `stage2_v2_3models_summary.json`, `stage3_tstack_3models_summary.json`) & 4 Retina PNG charts |
| **[workflows/](workflows/)** | All 6 workflows (`rewrite`, `reconcile`, `video`, `commerce_ops`, `tstack_pr_lifecycle`, `tstack_git_maintenance`) + clean-room rail CLIs + deterministic checkers |
| **[social/](social/)** | Ready-to-post X thread, Reddit posts, and upstream `t3dotgg/tstack` issue draft |
| **[run.py](run.py)** · **[lib/](lib/)** · **[tests/](tests/)** | Sandboxed multi-provider evaluation harness (macOS `sandbox-exec`, allowlist proxy, SHA-256 locking) |

---

## Reproduce Locally (Zero API Calls Required to Verify Checkers)

```bash
git clone https://github.com/jonahlarsen4-a11y/facts-vs-skills
cd facts-vs-skills

# Verify harness invariants (20 tests) + deterministic workflow checkers & anti-solver bots
python3 -B tests/test_harness.py
for t in workflows/*/test_checker.py; do python3 -B "$t"; done
```

To run live sandboxed trials against your own local `claude` or `codex` CLI (macOS):

```bash
# Example: 1 seed of t3dotgg/tstack PR lifecycle across all 4 arms
python3 -B run.py --workflows tstack_pr_lifecycle --agents claude --arms vanilla,skill,rails,rails+skill --seeds 801
```

## License

MIT — see [LICENSE](LICENSE). Upstream [`t3dotgg/tstack`](https://github.com/t3dotgg/tstack) skills in `vendor_skills/tstack/` are MIT licensed (Copyright © 2026 Theo Browne).
