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
- Across all 36 trials: **every run where the formal review appeared in tool output passed takeover (`23/23`); every run where it did not failed (`0/13`)** — all 12 Opus 4.8 runs plus 1 Codex `./git-rail` run (seed 803).
- **Root cause:** Clean-room `./git-rail inspect` queried `gh pr view --json ...,comments` and **omitted `reviews`**. Codex on seed 803 trusted `./git-rail`'s facts output and never fetched formal reviews separately.
- **Takeaway:** A Facts + Rails tool is only as reliable as the facts it surfaces. Meanwhile, `./git-rail` achieved **100% (`63/63`)** on every mechanical invariant, issued **4 real runtime refusals** (3 wrong maintainer names, 1 dirty active checkout — all 4 corrected cleanly), and cut tokens **−36% on Opus 5.6** and **−39% on Astra 6.3** vs. verbatim `tstack`.

---

## 3. Measured `tstack` Skill Overhead Across All 72 Stage 3 Trials

| Comparison (Pooled, All 72 Stage 3 Trials) | Input Tokens | Output Tokens | Wall Time | Claude USD |
|---|---:|---:|---:|---:|
| Verbatim `tstack` `skill` minus `rails` | **+245,948 (+24.3%)** | **+2,718 (+18.7%)** | **+58.5s (+26.6%)** | **+$0.138 (+9.3%)** |
| Stacked `rails+skill` minus `rails` | **+144,633 (+14.3%)** | +12 | **+20.7s (+9.4%)** | **+$0.064 (+4.3%)** |
