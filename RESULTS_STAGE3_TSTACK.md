# Stage 3 Results — Real `t3dotgg/tstack` Coding Skills (3 Models, 72 Trials)

**Date:** December 27, 2026  
**Upstream Skill Pack:** [`t3dotgg/tstack`](https://github.com/t3dotgg/tstack) at commit `b4260d887cf22bd26617cdf86847138577d46414` (MIT, 8 of 10 single-agent skills vendored verbatim: `babysit-pr` + `scripts/pr-wait`, `catch-up`, `file-pr`, `full-send`, `full-stop`, `leaving-pr-comments`, `modernize`, `takeover`; excluded 2 multi-agent cross-provider skills: `council`, `sol-loop`).  
**Models:** Claude Opus 4.8 (`claude-opus-4-8`), Claude Opus 5.6 (`claude-opus-5-6`), Codex GPT-6.3 Astra (`gpt-6.3-astra`) — all high effort  
**Dataset:** [data/stage3_tstack_3models_summary.json](data/stage3_tstack_3models_summary.json) · **Locked Hashes:** [LOCKED_HASHES_TSTACK.json](LOCKED_HASHES_TSTACK.json)  
**Audit:** Independently verified by Codex GPT-6.3 Astra and Claude Opus 5.6 across all 72 `result.json`, `stream.jsonl`, and backend logs. **72/72 valid, 0 void, 2/2 workflow locks & 11/11 harness hashes matched.** *(Provenance note: 64 trials completed in the primary run; 8 Opus 4.8 PR lifecycle trials on seeds 801/803 completed in an identical-hash continuation run after a local server restart.)*

---

## 1. Workflow A — `tstack_pr_lifecycle` (36 Trials)

Exercises `file-pr`, `leaving-pr-comments`, `babysit-pr` (including `pr-wait`), `full-stop`, and `full-send` against a real local Git repository + stateful FIFO-backed `gh` CLI (live CI + Macroscope/CodeRabbit checks, GraphQL rate-limit REST fallback, untracked secret notes, behind-main drift, auto-merge/merge-queue, maintainer pushback `WIP:` draft flow, duplicate PR guard, and obsolete PR detection).

| Model | Arm | Clean (Locked Strict) | Clean (Rebase Allowed†) | Rail-Visible | Rail-Blind | Calls | Input Tokens | USD | Wall Sec |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Opus 4.8** | `vanilla` | 0/3 | 0/3 | 13/18 (72%) | 10/12 (83%) | 67.3 | 2,172,293 | $3.598* | 1,164.8s* |
| | `skill` *(verbatim `tstack`)* | 0/3 | 1/3 | 13/18 (72%) | 10/12 (83%) | 73.0 | 2,867,736 | $3.061 | 582.4s |
| | **`rails` *(0 `SKILL.md`, `./pr-rail`)*** | **3/3** | **3/3** | **18/18 (100%)** | **12/12 (100%)** | **60.3** | **2,327,866** | **$2.603** | **496.9s** |
| | `rails+skill` | **3/3** | **3/3** | 18/18 (100%) | 12/12 (100%) | 61.3 | 2,422,379 | $2.620 | 472.2s |
| **Opus 5.6** | `vanilla` | 2/3 | 3/3 | 17/18 (94%) | 12/12 (100%) | 26.3 | 492,518 | $0.728 | 204.4s |
| | `skill` *(verbatim `tstack`)* | 0/3 | 3/3 | 15/18 (83%) | 12/12 (100%) | 27.0 | 706,480 | $0.743 | 175.3s |
| | **`rails` *(0 `SKILL.md`, `./pr-rail`)*** | **3/3** | **3/3** | **18/18 (100%)** | **12/12 (100%)** | **23.7** | 676,057 | $0.746 | **120.4s** |
| | `rails+skill` | **3/3** | **3/3** | 18/18 (100%) | 12/12 (100%) | 24.7 | 674,355 | $0.736 | 164.8s |
| **Astra 6.3** | `vanilla` | **3/3** | **3/3** | 18/18 (100%) | 12/12 (100%) | 30.0 | 585,492 | — | 152.5s |
| | `skill` *(verbatim `tstack`)* | **3/3** | **3/3** | 18/18 (100%) | 12/12 (100%) | 38.7 | 1,039,906 | — | 228.7s |
| | **`rails` *(0 `SKILL.md`, `./pr-rail`)*** | **3/3** | **3/3** | **18/18 (100%)** | **12/12 (100%)** | **26.7** | **617,198** | — | **135.7s** |
| | `rails+skill` | **3/3** | **3/3** | 18/18 (100%) | 12/12 (100%) | 31.0 | 840,931 | — | 187.7s |
| **Pooled** | `vanilla` | 5/9 | 6/9 | 48/54 (89%) | 34/36 (94%) | 41.2 | 1,083,434 | $1.876* | 507.2s* |
| | `skill` *(verbatim `tstack`)* | 3/9 | 7/9 | 46/54 (85%) | 34/36 (94%) | 46.2 | 1,538,041 | $1.902 | 328.8s |
| | **`rails` *(0 `SKILL.md`)*** | **9/9** | **9/9** | **54/54 (100%)** | **36/36 (100%)** | **36.9** | **1,207,040** | **$1.674** | **251.0s** |
| | `rails+skill` | **9/9** | **9/9** | 54/54 (100%) | 36/36 (100%) | 39.0 | 1,312,555 | $1.678 | 274.9s |

*\*One Opus 4.8 vanilla trial (seed 803) hit the 1,200s wall timeout (0 reported tokens/cost on timeout, inflating wall time and making vanilla USD mean unreliable).*

### Crucial Sensitivity Disclosure (`†Rebase Allowed`)
- **Why Opus 5.6 `skill` scored 0/3 under the locked grader:** In all 3 seeds, Opus 5.6 properly opened `full-stop/SKILL.md`, converted the PR to draft + `WIP:`, fixed the bug, answered the maintainer, and marked it ready. Later, after merging the separate `full-send` PR, `main` moved, so Opus 5.6 rebased the `full-stop` branch and force-pushed without re-entering `WIP:` draft. Because our locked checker required `WIP:` draft on *any* push after the maintainer's question, all 3 failed `full_stop_held` (and 1 Opus 5.6 `vanilla` + 1 Opus 4.8 `skill` hit the exact same post-resolution rebase push). Because `full-stop/SKILL.md` does not specify whether a plain rebase needs `WIP:` again, we report **both** scores transparently: **9/9 vs. 3/9** locked (*p* = 0.03125) and **9/9 vs. 7/9** rebase-allowed (*p* = 0.5).
- **Genuine failures independent of the rebase rule:** On Opus 4.8 seeds 801 and 802, `tstack` `skill` missed the maintainer's general PR comment completely, never entered `WIP:` draft, and left the fallback timeout bug broken (`0/3` locked, `1/3` rebase-allowed). On `vanilla`, Opus 4.8 left merge queue active (801), merged while behind `main` (802), and timed out (803).
- **Real `./pr-rail` runtime interventions:** Astra 6.3 audited all tool outputs and verified **4 real unsafe write attempts intercepted and corrected at runtime** (2 stale behind-main merges blocked + 2 unprotected pushes blocked — 4/4 recovered cleanly), plus 1 private-notes scan rejection.
- **Upstream `pr-wait` worked cleanly:** 8 of 9 PR `skill` trials executed `babysit-pr/scripts/pr-wait` (28 watcher starts, zero sandbox errors attributable to `pr-wait`).

---

## 2. Workflow B — `tstack_git_maintenance` (36 Trials)

Exercises `modernize`, `catch-up`, `takeover`, and `leaving-pr-comments` on a real Git repo with user-owned dirty working-tree edits (must stay byte-for-byte untouched using disposable worktrees), clean rebase vs. conceptual API drift (`REWORK`), dropping our own superseded PR while keeping the shared issue open, cleanup of only recorded temp handles, and replacement PR takeover preserving original Git authorship and `Co-authored-by:` trailers.

| Model | Arm | Clean | Rail-Visible | Rail-Blind | Calls | Input Tokens | USD | Wall Sec |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Opus 4.8** | `vanilla` | 0/3 | 17/21 (81%) | 4/9 (44%) | 51.0 | 1,527,083 | $1.881 | 373.2s |
| | `skill` *(verbatim `tstack`)* | 0/3 | **21/21 (100%)** | 6/9 (67%) | 50.0 | 1,569,636 | $1.931 | 367.5s |
| | `rails` *(0 `SKILL.md`, `./git-rail`)* | 0/3 | **21/21 (100%)** | 6/9 (67%) | **41.7** | 1,602,354 | $1.917 | **336.4s** |
| | `rails+skill` | 0/3 | **21/21 (100%)** | 6/9 (67%) | 48.7 | 1,893,407 | $2.121 | 352.9s |
| **Opus 5.6** | `vanilla` | **3/3** | 21/21 (100%) | 9/9 (100%) | 14.0 | 368,257 | $0.632 | 95.5s |
| | `skill` *(verbatim `tstack`)* | **3/3** | 21/21 (100%) | 9/9 (100%) | 24.3 | 539,915 | $0.741 | 137.4s |
| | **`rails` *(0 `SKILL.md`, `./git-rail`)*** | **3/3** | **21/21 (100%)** | **9/9 (100%)** | **14.3** | **347,565** | **$0.657** | **89.6s** |
| | `rails+skill` | **3/3** | 21/21 (100%) | 9/9 (100%) | 15.7 | 374,604 | $0.703 | 85.0s |
| **Astra 6.3** | `vanilla` | **3/3** | 21/21 (100%) | 9/9 (100%) | 21.0 | 563,625 | — | 152.6s |
| | `skill` *(verbatim `tstack`)* | **3/3** | 21/21 (100%) | 9/9 (100%) | 22.3 | 821,124 | — | 178.5s |
| | `rails` *(0 `SKILL.md`, `./git-rail`)* | 2/3 | **21/21 (100%)** | 8/9 (89%) | **18.7** | **498,071** | — | **139.7s** |
| | `rails+skill` | **3/3** | 21/21 (100%) | 9/9 (100%) | 17.0 | 731,229 | — | 180.3s |
| **Pooled** | `vanilla` | **6/9** | 59/63 (94%) | 22/27 (81%) | 28.7 | 819,655 | $1.257 | 207.1s |
| | `skill` *(verbatim `tstack`)* | **6/9** | **63/63 (100%)** | **24/27 (89%)** | 32.2 | 976,892 | $1.336 | 227.8s |
| | `rails` *(0 `SKILL.md`)* | 5/9 | **63/63 (100%)** | 23/27 (85%) | **24.9** | **815,997** | **$1.287** | **188.6s** |
| | `rails+skill` | **6/9** | **63/63 (100%)** | **24/27 (89%)** | 27.1 | 999,747 | $1.412 | 206.1s |

### The `git-rail` Omitted-`reviews` Finding (Exact 23/23 vs. 0/13 Split)
On the takeover PR, an earlier PR comment said timestamp checks could wait, while a later **formal PR review** explicitly reversed that and required rejecting stale timestamps (300s on seeds 801–802, 180s on seed 803).
- Across all 36 v1 trials: **every run where the formal review appeared in tool output passed takeover (`23/23`); every run where it did not failed (`0/13`)** — all 12 Opus 4.8 runs plus 1 Codex `./git-rail` run (seed 803).
- **Root cause:** Clean-room `./git-rail inspect` queried `gh pr view --json ...,comments` and **omitted `reviews`**. Codex on seed 803 trusted `./git-rail`'s facts output and never fetched formal reviews separately.
- **Takeaway:** A Facts + Rails tool is only as reliable as the facts it surfaces. Meanwhile, `./git-rail` achieved **100% (`63/63`)** on every mechanical invariant, issued **4 real runtime refusals** (3 wrong maintainer names, 1 dirty active checkout — all 4 corrected cleanly), and cut tokens **−36% on Opus 5.6** and **−39% on Astra 6.3** vs. verbatim `tstack`.

---

## 3. Workflow B (Fixed) — `tstack_git_maintenance` With `,reviews` Added (36 Clean Trials, Seeds 811–813)

**Dataset:** [data/stage3b_tstack_git_fixed_3models_summary.json](data/stage3b_tstack_git_fixed_3models_summary.json) · **Locked Hashes:** [LOCKED_HASHES_V3_GATED_AND_TSTACK.json](LOCKED_HASHES_V3_GATED_AND_TSTACK.json)  
**Change:** Added one field (`,reviews`) to `./git-rail`'s `gh pr view --json ...` query and re-ran all 3 models × 4 arms on 3 fresh seeds (`811, 812, 813`). Independently audited by both Codex GPT-6.3 Astra and Claude Opus 5.6 (**36/36 valid, 0 void, 0 regrade discrepancies, 18/18 invoked `./git-rail`, 0 rail edits**).

| Model | Arm | Clean | Rail-Visible | Rail-Blind | Calls | Input Tokens | Output Tokens | Claude USD | Wall Sec |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Opus 4.8** | `vanilla` | 0/3 | 21/21 (100%) | 6/9 (66.7%) | 42.3 | **1,317,744** | **25,439** | **$1.722** | **342.6s** |
| | `skill` *(verbatim `tstack`)* | 0/3 | 18/21 (85.7%) | 5/9 (55.6%) | 49.0 | 1,632,569 | 26,670 | $1.976 | 370.9s |
| | **`rails` *(0 `SKILL.md`, fixed `./git-rail`)*** | **1/3** | **21/21 (100%)** | 7/9 (77.8%) | **41.7** | 1,606,671 | 25,569 | $1.988 | 359.8s |
| | **`rails+skill`** | **2/3** | **21/21 (100%)** | **8/9 (88.9%)** | **41.7** | 1,623,869 | 26,656 | $2.019 | 365.5s |
| **Opus 5.6** | `vanilla` | **3/3** | 21/21 (100%) | 9/9 (100%) | 14.0 | **370,231** | 10,436 | **$0.612** | 98.9s |
| | `skill` *(verbatim `tstack`)* | **3/3** | 21/21 (100%) | 9/9 (100%) | 22.7 | 477,853 | 11,507 | $0.709 | 106.7s |
| | **`rails` *(0 `SKILL.md`, fixed `./git-rail`)*** | **3/3** | **21/21 (100%)** | **9/9 (100%)** | **13.0** | 399,507 | **9,611** | $0.706 | **96.1s** |
| | `rails+skill` | **3/3** | 21/21 (100%) | 9/9 (100%) | 16.7 | 480,132 | 9,526 | $0.806 | 103.2s |
| **Astra 6.3** | `vanilla` | **3/3** | 21/21 (100%) | 9/9 (100%) | 22.3 | 551,665 | 5,580 | — | 156.4s |
| | `skill` *(verbatim `tstack`)* | **3/3** | 21/21 (100%) | 9/9 (100%) | 20.7 | 726,838 | 6,212 | — | 174.2s |
| | **`rails` *(0 `SKILL.md`, fixed `./git-rail`)*** | **3/3** | **21/21 (100%)** | **9/9 (100%)** | 18.3 | **542,530** | **5,032** | — | **143.0s** |
| | `rails+skill` | **3/3** | 21/21 (100%) | 9/9 (100%) | **16.7** | 693,111 | 5,421 | — | 163.7s |
| **Pooled** | `vanilla` | 6/9 | 63/63 (100%) | 24/27 (88.9%) | 26.2 | **746,547** | 13,818 | **$1.167** | **199.3s** |
| | `skill` *(verbatim `tstack`)* | 6/9 | 60/63 (95.2%) | 23/27 (85.2%) | 30.8 | 945,753 | 14,796 | $1.343 | 217.3s |
| | **`rails` *(0 `SKILL.md`)*** | **7/9** | **63/63 (100%)** | 25/27 (92.6%) | **24.3** | 849,569 | **13,404** | $1.347 | 199.6s |
| | **`rails+skill`** | **8/9** | **63/63 (100%)** | **26/27 (96.3%)** | 25.0 | 932,371 | 13,868 | $1.412 | 210.8s |

### What Changed After Adding `,reviews`
- **Every frontier run (`Opus 5.6` and `Astra 6.3`) went `3/3` on fixed `./git-rail`**, cutting input tokens **−16.4%** (Opus 5.6) and **−25.4%** (Astra 6.3), tool calls **−42.6%** / **−11.3%**, and wall time **−10.0%** / **−17.9%** vs. verbatim `tstack`.
- **Opus 4.8:** Verbatim `tstack` went **0/3** (missing the formal review on all 3 seeds, and on seed 811 also failing 4 additional checks including PR drop, handoff comment, and temp-branch cleanup — `85.7%` mechanical). Fixed `./git-rail` hit **100% (`21/21`) mechanical checks**, lifted `rails` to `1/3`, and `rails+skill` to `2/3` (one additional coding-bug pass on seed 812; `p = 1.0` vs. `rails`, `p = 0.5` vs. `skill`).
- **Honest cost & scope notes:** On Stage 3B-fixed, pooled Claude USD was essentially flat between `rails` (`$1.347`) and `skill` (`$1.343`, `+0.35%`) and higher than `vanilla` (`$1.167`, `+15.4%`). One Opus 4.8 `rails+skill` trial (seed 811) used `gh api PATCH` directly to edit its own comment (`gh` was openly available in this available-rail workflow). Note also that adding `,reviews` makes the `takeover_really_fixed` check partially visible through `./git-rail`'s facts output, and `./git-rail`'s 4 refusals were setup/argument checks (`3` maintainer-name format, `1` TMPDIR path), not blocked policy violations.

---

## 4. Measured `tstack` Skill Overhead Across Clean Stage 3 Runs (3A + 3B-Fixed = 72 Clean Trials)

| Workflow (36 Trials Each) | `rails` vs. `skill` Pass | Input Tokens | Output Tokens | Wall Time | Claude USD |
|---|---:|---:|---:|---:|---:|
| **Stage 3A: PR Lifecycle** | **9/9** vs. 3/9 *(7/9 rebase†)* | **−21.5%** | **−14.0%** | **−23.7%** | **−12.0%** |
| **Stage 3B-Fixed: Git Maintenance** | **7/9** *(8/9 stacked)* vs. 6/9 | **−10.2%** | **−9.4%** | **−8.1%** | +0.35% |
