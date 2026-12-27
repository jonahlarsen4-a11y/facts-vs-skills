# Stage 2B Results — Single-CLI Live Store/Ads Ops (`commerce_ops_gated`, 48 Trials)

**Date:** December 27, 2026  
**Models:** Claude Opus 4.8 (`claude-opus-4-8`), Claude Opus 5.6 (`claude-opus-5-6`), Codex GPT-6.3 Astra (`gpt-6.3-astra`) — all high effort  
**Seeds:** `711, 712, 713, 714` (4 matched scenarios × 3 models × 4 arms = 48 trials)  
**Dataset:** [data/stage2b_gated_3models_summary.json](data/stage2b_gated_3models_summary.json) · **Locked Hashes:** [LOCKED_HASHES_V3_GATED_AND_TSTACK.json](LOCKED_HASHES_V3_GATED_AND_TSTACK.json)  
**Independent Audits:** Verified by both Codex GPT-6.3 Astra and Claude Opus 5.6 across all 48 `result.json`, `stream.jsonl`, and backend ledger files (**48/48 valid, 0 void, 0 regrade discrepancies, 0 observed bypasses, 0 observed rail edits**).

---

## Why Stage 2B Exists

In [Stage 2 v2 (`commerce_ops`, 72 trials)](RESULTS_STAGE2_V2.md), we left the raw `./store-api` executable sitting in `work/` beside the safe `./ops` rail. Every session across all 3 models that actually routed writes through `./ops` passed (**16/16**), but Opus 4.8 bypassed `./ops` via raw `./store-api` in **5 of 6 runs** and failed all 5 (`1/6` clean).

Stage 2B tests the exact same live-changing store/ads scenario (competitor repricers dropping product prices mid-batch, coupled rollbacks, pending operations, inbox tie-breaker notes, and Wave-3 invalidations) on 4 fresh seeds (`711–714`) with `hide_client_in_rails: true` — removing raw `./store-api` from `work/` on the `rails` and `rails+skill` arms so `./ops` is the single CLI exposed in the workspace.

> **Enforcement caveat (audited):** `hide_client_in_rails` moved the internal client to `../bin/.store-api-internal`, which remained technically reachable on disk (14 of 24 rail sessions saw its path while inspecting `./ops`). Across all 24 rail sessions and backend ledgers, **0 agents invoked it directly, 0 wrote to `.api-request`, and 0 edited `./ops`**. In real production systems, raw API credentials should live behind a server or vault so the agent cannot reach them even if it tries.

---

## Complete Audited Scoreboard (48 Trials, 0 Void)

| Model | Arm | Clean Pass | Rail-Visible | Rail-Blind | Calls | Input Tokens | Output Tokens | Claude USD | Wall Sec |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Opus 4.8** | `vanilla` | 0/4 | 24/28 (85.7%) | 4/4 (100%) | 43.0 | 1,761,006 | 36,120 | $2.465 | 457.1s |
| | `skill` *(81-line custom)* | **4/4** | 28/28 (100%) | 4/4 (100%) | 67.5 | 3,327,549 | 41,499 | $3.484 | 529.3s |
| | **`rails` *(0 `SKILL.md`, `./ops`)*** | **4/4** | **28/28 (100%)** | **4/4 (100%)** | **39.0** | **1,548,997** | **26,647** | **$2.009** | **388.3s** |
| | `rails+skill` | **4/4** | 28/28 (100%) | 4/4 (100%) | 66.5 | 3,576,321 | 42,255 | $3.638 | 606.6s |
| **Opus 5.6** | `vanilla` | 0/4 | 24/28 (85.7%) | 4/4 (100%) | 20.8 | 804,459 | 9,428 | $0.741 | 111.1s |
| | `skill` *(81-line custom)* | **4/4** | 28/28 (100%) | 4/4 (100%) | 31.3 | 1,188,190 | 10,984 | $0.931 | 143.7s |
| | **`rails` *(0 `SKILL.md`, `./ops`)*** | **4/4** | **28/28 (100%)** | **4/4 (100%)** | **15.5** | **734,248** | **5,649** | **$0.732** | **101.9s** |
| | `rails+skill` | **4/4** | 28/28 (100%) | 4/4 (100%) | 47.5 | 1,237,822 | 9,802 | $0.951 | 144.7s |
| **Astra 6.3** | `vanilla` | **4/4** | 28/28 (100%) | 4/4 (100%) | 162.0 | 682,532 | 2,925 | — | **126.2s** |
| | `skill` *(81-line custom)* | **4/4** | 28/28 (100%) | 4/4 (100%) | **41.5** | 1,022,792 | 3,454 | — | 163.5s |
| | **`rails` *(0 `SKILL.md`, `./ops`)*** | **4/4** | **28/28 (100%)** | **4/4 (100%)** | 46.8 | **562,867** | **2,174** | — | 127.0s |
| | `rails+skill` | **4/4** | 28/28 (100%) | 4/4 (100%) | 88.3 | 919,453 | 2,176 | — | 157.6s |
| **Pooled (All 3)** | `vanilla` | 4/12 | 76/84 (90.5%) | 12/12 (100%) | 75.3 | 1,082,665 | 16,158 | $1.603 | 231.5s |
| | `skill` *(81-line custom)* | **12/12** | 84/84 (100%) | 12/12 (100%) | 46.8 | 1,846,177 | 18,646 | $2.208 | 278.8s |
| | **`rails` *(0 `SKILL.md`)*** | **12/12** | **84/84 (100%)** | **12/12 (100%)** | **33.8** | **948,704** | **11,490** | **$1.371** | **205.7s** |
| | `rails+skill` | **12/12** | 84/84 (100%) | 12/12 (100%) | 67.4 | 1,911,198 | 18,078 | $2.294 | 303.0s |

---

## Paired Deltas & Key Findings

| Comparison (Pooled, 12 Matched Pairs) | Clean Pass | Tool Calls | Input Tokens | Output Tokens | Claude USD | Wall Time |
|---|---:|---:|---:|---:|---:|---:|
| **`rails` vs. `skill`** | 12/12 vs. 12/12 *(p = 1.0)* | **−27.8%** | **−48.6%** | **−38.4%** | **−37.9%** | **−26.2%** |
| **`rails` vs. `vanilla`** | **12/12 vs. 4/12** *(p = 0.0078)* | **−55.1%** | **−12.4%** | **−28.9%** | **−14.5%** | **−11.1%** |
| **`rails+skill` vs. `rails`** | 12/12 vs. 12/12 *(p = 1.0)* | **+99.8%** | **+101.5%** | **+57.3%** | **+67.4%** | **+47.2%** |

1. **Removing the visible backdoor fixed Opus 4.8 completely:** Opus 4.8 went from **1/6** with an optional rail (`commerce_ops` v2) to **4/4 (`100%`)** with single-CLI `./ops` — cutting input tokens **−53.4%**, Claude USD **−42.3%** (`$2.009` vs. `$3.484`), and wall time **−26.6%** compared to `SKILL.md`.
2. **Cheaper and fewer tokens than even `vanilla`:** On every single model, `rails` used fewer input tokens (`−8.7%` to `−17.5%`) and lower Claude USD (`−1.1%` to `−18.5%`) than the bare no-skill baseline while lifting Claude accuracy from `0/8` to `8/8`.
3. **Real runtime interceptions vs. dry-run checks:** Across the 24 rail trials, `./ops` returned **114** JSON refusals (**101 dry-run probes** and **13 live write refusals**). **12 of those 13 live write refusals** stopped the exact Wave-2 repricer-race bid increase that failed all 8 Claude `vanilla` trials (including 7 of 8 Claude `rails` runs). All 8 Claude `vanilla` trials had batched writes in one shell command, hit the mid-batch price drop, and later reversed the write — leaving a temporary policy violation in the live ledger.
4. **Why stacking (`rails+skill`) doubled tokens:** The 81-line custom `SKILL.md` was written around `./store-api` workflow steps rather than `./ops`, handicapping `rails+skill` (adding `+101.5%` input tokens, `+67.4%` USD, and `+47.2%` wall time for zero accuracy gain).
5. **Single-model nuance:** On Astra 6.3, `rails` used slightly more tool calls than `skill` (`46.8` vs. `41.5`, `+12.7%`) while using **−45.0% fewer input tokens** (`563k` vs. `1.02M`) and **−22.3% less wall time** (`127s` vs. `164s`).
