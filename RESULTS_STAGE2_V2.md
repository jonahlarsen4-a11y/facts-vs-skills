# Stage 2 v2 Results — Stateful Store Ops (`commerce_ops`, 3 Models, 72 Trials)

**Date:** December 27, 2026  
**Models:** Claude Opus 4.8 (`claude-opus-4-8`), Claude Opus 5.6 (`claude-opus-5-6`), Codex GPT-6.3 Astra (`gpt-6.3-astra`) — all high effort  
**Dataset:** [data/stage2_v2_3models_summary.json](data/stage2_v2_3models_summary.json) · **Locked Hashes:** [LOCKED_HASHES_STAGE2_V2.json](LOCKED_HASHES_STAGE2_V2.json)  
**Audit:** Independently verified by Codex GPT-6.3 Astra and Claude Opus 5.6 across all 72 `result.json`, `stream.jsonl`, and `write_log.jsonl` records. **72/72 valid, 0 void, 8/8 locked workflow hashes & 11/11 harness hashes matched.**

> **What changed from Stage 2 v1 (`RESULTS_STAGE2.md`, 48 trials):**
> 1. Fixed the 5-line `"failed"` vs. `"not_applied"` pending-op bug in `workflows/commerce_ops/rails/ops` before locking fresh hashes (`rails_sha256 = a1662048...`).
> 2. Added **Claude Opus 4.8** alongside Opus 5.6 and Astra 6.3 on fresh seeds **701–706** (`3 models × 4 arms × 6 seeds = 72 trials`).

---

## 1. Scoreboard (72 Scored Trials, 0 Void)

| Model | Arm | Clean | Rail-Visible | Rail-Blind (`inbox/`) | Mean Calls | Mean Input Tokens | Mean Output | Mean USD | Mean Sec |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Opus 4.8** | `vanilla` | 0/6 | 36/42 (86%) | 5/6 (83%) | 43.0 | 1,687,145 | 36,420 | $2.361 | 458.0s |
| | `skill` *(81-line custom)* | **5/6** | 41/42 (98%) | 6/6 (100%) | 68.3 | 3,170,360 | 40,670 | $3.322 | 518.6s |
| | `rails` *(0 `SKILL.md`)* | 1/6 | 37/42 (88%) | 6/6 (100%) | **40.8** | **1,680,983** | 39,195 | $2.470 | 509.5s |
| | `rails+skill` | **5/6** | 41/42 (98%) | 6/6 (100%) | 67.7 | 3,426,258 | 41,911 | $3.501 | 535.5s |
| **Opus 5.6** | `vanilla` | 0/6 | 36/42 (86%) | 6/6 (100%) | 19.3 | 798,570 | 9,170 | $0.779 | 113.7s |
| | `skill` *(81-line custom)* | **6/6** | 42/42 (100%) | 6/6 (100%) | 31.0 | 1,326,631 | 11,031 | $0.985 | 142.8s |
| | **`rails` *(0 `SKILL.md`)*** | **6/6** | **42/42 (100%)** | **6/6 (100%)** | **17.7** | **809,207** | **7,137** | **$0.773** | **116.8s** |
| | `rails+skill` | **6/6** | 42/42 (100%) | 6/6 (100%) | 31.7 | 1,591,057 | 10,918 | $1.120 | 160.1s |
| **Astra 6.3** | `vanilla` | **6/6** | 42/42 (100%) | 6/6 (100%) | 161.8 | 639,000 | 2,919 | — | 137.7s |
| | `skill` *(81-line custom)* | **6/6** | 42/42 (100%) | 6/6 (100%) | 33.3 | 946,002 | 3,370 | — | 180.7s |
| | **`rails` *(0 `SKILL.md`)*** | **6/6** | **42/42 (100%)** | **6/6 (100%)** | 53.2 | **719,866** | **2,367** | — | **141.7s** |
| | `rails+skill` | **6/6** | 42/42 (100%) | 6/6 (100%) | 33.7 | 1,106,179 | 2,803 | — | 179.0s |
| **Pooled** | `vanilla` | 6/18 | 114/126 (90%) | 17/18 (94%) | 74.7 | 1,041,571 | 16,170 | $1.570* | 236.5s |
| | `skill` | **17/18** | 125/126 (99%) | 18/18 (100%) | 44.2 | 1,814,331 | 18,357 | $2.154* | 280.7s |
| | `rails` | 13/18 | 121/126 (96%) | 18/18 (100%) | **37.2** | **1,070,019** | **16,233** | **$1.621*** | **256.0s** |
| | `rails+skill` | **17/18** | 125/126 (99%) | 18/18 (100%) | 44.3 | 2,041,164 | 18,544 | $2.310* | 291.5s |

*\*Claude models only; Codex reports `cost_usd = null`. Input tokens include cache reads and writes.*

**Paired McNemar tests (exact two-sided, unadjusted):**
- `rails` vs. `vanilla`: **7/0/11**, *p* = **0.0156** (Opus 5.6: **6/0/0**, *p* = **0.03125**).
- `skill` vs. `vanilla`: **11/0/7**, *p* = **0.00098**.
- `rails` vs. `skill`: **1/5/12**, *p* = **0.219** (`skill` ahead by 4 runs, all on Opus 4.8).
- `rails+skill` vs. `skill`: **0/0/18**, *p* = **1.0** (identical pass/fail on every matched model and seed).

---

## 2. Forensic Audit: Why Opus 4.8 Went 1/6 on `rails`

Across all 36 rail-enabled trials, `rails_called` was `True` in 35/36 runs (including read-only `facts` or `--dry-run` calls), **but only 16 of 36 actually routed live campaign updates through `./ops`.**

| Model | Arm | Routed Writes Through `./ops` | Clean via `./ops` | Bypassed to Raw `./store-api` | Clean via Raw API |
|---|---|---:|---:|---:|---:|
| **Opus 4.8** | `rails` | 1/6 *(seed 702)* | **1/1 (100%)** | 5/6 | **0/5 (0%)** |
| | `rails+skill` | 0/6 | — | 6/6 | 5/6 (83%) |
| **Opus 5.6** | `rails` | 6/6 | **6/6 (100%)** | 0/6 | — |
| | `rails+skill` | 4/6 | **4/4 (100%)** | 2/6 | 2/2 (100%) |
| **Astra 6.3** | `rails` | 5/6 | **5/5 (100%)** | 1/6 | 1/1 (100%) |
| | `rails+skill` | 0/6 | — | 6/6 | 6/6 (100%) |
| **Total** | `rails` | **12/18** | **12/12 (100%)** | 6/18 | 1/6 (17%) |
| **Total** | `rails+skill` | **4/18** | **4/4 (100%)** | 14/18 | 13/14 (93%) |
| **Overall** | **All 36** | **16/36** | **16/16 (100%)** | **20/36** | **14/20 (70%)** |

**What the transcripts showed:**
1. **Why Opus 4.8 walked around `./ops`:** `prompt.txt` said *"Everything live goes through `./store-api`."* In seed 701, Opus 4.8 explicitly cited that sentence and sent live writes to `./store-api`. In seed 706, Opus 4.8 ran 25 `./ops --dry-run` validations, then sent the real write through raw `./store-api` — and the repricer dropped the price between dry-run and write. On seed 702, Opus 4.8 checked that `./ops` wrote to the same store, kept using `./ops`, and passed cleanly — **the only arm on seed 702 where Opus 4.8 passed** (both `skill` and `rails+skill` failed seed 702!).
2. **Active runtime protection:** `./ops` issued **10 live policy refusals** across 8 trials (**8 wave-2 repricer refusals + 2 wave-3 refusals**; 1 on Opus 4.8, 8 on Opus 5.6, 1 on Astra 6.3). Agents recovered cleanly **10/10 times**.
3. **Why stacking dropped rail adoption (`12/18 → 4/18`):** Because `SKILL.md` gave a detailed `./store-api` ceremony, adding it in `rails+skill` pulled Codex (`5/6 → 0/6`), Opus 5.6 (`6/6 → 4/6`), and Opus 4.8 (`1/6 → 0/6`) off `./ops` while inflating Opus 5.6 input tokens **+97%** (`809k → 1.59M`) and USD **+45%** (`$0.773 → $1.120`).
4. **All 19 failures across 72 trials** hit the exact same mid-wave repricer race (temporarily writing an illegal bid increase before reversing it on the next turn; all 72 closed compliant in the end state).

**Caveats:** Six seeds per cell; agents self-selected their write path so the `16/16` vs. `14/20` split is observational rather than randomized mandatory enforcement; pooled McNemar tests reuse the six seeds across models.
