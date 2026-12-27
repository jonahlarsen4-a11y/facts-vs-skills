# Facts & Rails vs. Skills & Rules — Stage 1 Pilot Results

**Date:** December 26, 2026  
**Models:** Claude Opus 5.6 (`claude-opus-5-6`, high effort) and Codex GPT-6.3 Astra (`gpt-6.3-astra`, high reasoning effort)  
**Runs:** 12 vanilla calibration trials + 66 scored Stage 1 trials ([data/stage1_summary.json](data/stage1_summary.json)) = **78 total sessions, 0 void**  
**Quota used:** ~1% weekly quota on Claude, ~1% on Codex (well below the 75% guard)

---

## Executive Verdict (Pre-Registered Rules + Post-Run Audit)

1. **Pre-registered "Rails beat skills" rule: FAILS.**  
   Raw automated clean sessions were **11/18 (61%)** for `rails` vs **8/18 (44%)** for `skill` (and **8/18** for `vanilla`), leaning toward `rails` on both models (Claude 8/9 vs 7/9; Codex 3/9 vs 1/9; paired 3 wins / 0 losses / 15 ties, exact two-sided *p* = 0.25) with no regression on `rail-blind` checks (93% vs 88%). However, `rails` led in only **1 of 3 workflows** (`rewrite`), whereas the pre-registered rule required ≥2 of 3.
2. **Critical audit finding: the apparent `rewrite` rails lead was a regex-grader artifact.**  
   Independent audits by Opus 5.6, Astra 6.3, and Neon inspected all 11 failed `rewrite` outputs directly. Every single one preserved the substantive facts, exceptions, and corrections using valid phrasing that tripped narrow regex checks (e.g. `"Topeka didn't, because it prints from its own local server"`, pronoun resolution `"There, 11.0% failed"`, curly possessive `"Tools’"`, or stating both halves of the correction >3 sentences apart). **No `"not X, Y"` negative-transfer deletion occurred.**
3. **Pre-registered "Ditch `SKILL.md`" rule: NOT refuted — and `SKILL.md` gave zero real quality lift while adding a clear token/cost tax.**  
   Across all 66 trials, every installed skill was discovered and read (**30/30**), and every rail was invoked (**36/36**). Neither popular GitHub `SKILL.md` files nor lightweight custom `./rails` improved real substantive accuracy over bare vanilla Opus 5.6 / Astra 6.3 on these three self-contained workflows — both models already solved ~100% of the substantive work natively.
4. **The real takeaway for stateful production ops vs. general workflows:**  
   - **Popular GitHub `SKILL.md` files (`blader/humanizer`, `affaan-m/ECC`, `kajisho5/ffmpeg-skill`) added +71k–89k input tokens (+24% Claude cost, +15s Codex time) for zero real accuracy lift.**  
   - **Lightweight `./rails` ALSO added token/cost overhead on tasks frontier models already solve natively** (+121k input tokens / +$0.14 on Claude; +4k on Codex). On `video`, all 12 tool-arm final renders bypassed `ffmpeg-skill` and used raw `ffmpeg` because the wrapper's crossfade applies to every join.  
   - **Why real-world stateful ops showed a huge lift while these three hit ceiling:** Facts & Rails matters when the workflow involves **stateful external writes, messy/hidden ground truth, and strict policy invariants** that a model cannot verify in one shot with local Python/FFmpeg.

---

## 1. Harness Integrity (Independently Audited by Astra 6.3)

- **66/66 scored sessions completed**, **0 void**, **0 broken**.
- **12/12 SHA-256 hashes** in `manifest.json` matched `LOCKED_HASHES.json` (fresh untouched seeds `501, 502, 503`; note `SPEC.md` originally listed `101–103` before switching to `501–503` after Opus's generator sweeps).
- **100% activation parity:** `skill_advertised` and `skill_loaded_or_read` were **30/30** in skill arms and **0/36** in non-skill arms; `rails_called` was **36/36** in rail arms and **0/30** in non-rail arms.
- **Strict isolation:** all 198 Claude proxy connections targeted `api.anthropic.com:443` only; Codex ran offline under native Seatbelt permissions (`permissions.eval.network.enabled=false`).

---

## 2. Raw Automated Scoreboard vs. Audited Reality (Seeds 501–503)

| Workflow (GitHub Species) | Arm | Claude Clean (Raw) | Codex Clean (Raw) | Pooled Clean (Raw) | Audited Substantive Reality |
|---|---|---:|---:|---:|---|
| **`rewrite`** (`blader/humanizer`, Pure Prose) | `vanilla` | 1/3 | 1/3 | 2/6 (33%) | All 6/6 removed AI tells & kept facts (1 Claude quote split + regex false negatives) |
| | `skill` | 1/3 | 1/3 | 2/6 (33%) | All 6/6 substantive pass (regex false negatives on phrasing/possessive/pronoun) |
| | `rails` | 2/3 | 3/3 | **5/6 (83%)** | All 6/6 substantive pass (1 Claude regex false negative on `"didn't"`) |
| | `rails+skill` | 3/3 | 1/3 | 4/6 (67%) | All 6/6 substantive pass (2 Codex regex false negatives on >3-sentence correction) |
| **`reconcile`** (`affaan-m/ECC`, Hybrid) | `vanilla` | 3/3 | 0/3 | 3/6 (50%) | **24/24 nailed all 10 data checks** (all traps + cancelling errors + unexplained row in JSON). Codex failed `message_states_unexplained` 12/12 in closing prose (unasked by prompt). |
| | `skill` | 3/3 | 0/3 | 3/6 (50%) | Same (ECC `SKILL.md` + `bridge_check.py` did not change Codex's closing prose). |
| | `rails` | 3/3 | 0/3 | 3/6 (50%) | Same. |
| | `rails+skill` | 3/3 | 0/3 | 3/6 (50%) | Same. |
| **`video`** (`kajisho5/ffmpeg-skill`, Tool in Hat) | `vanilla` | 3/3 | 0/3 | 3/6 (50%) | **18/18 nailed all technical media traps** (rotation, VFR, SAR, 180ms sync, subs, LUFS). Claude took `1:55–1:58`; Codex deliberately took `1:50–1:58` and disclosed it (9/9). |
| | `skill` | 3/3 | 0/3 | 3/6 (50%) | Same; all 6 final renders fell back to raw `ffmpeg` (wrapper crossfade limitation). |
| | `rails` | 3/3 | 0/3 | 3/6 (50%) | Same; all 6 final renders fell back to raw `ffmpeg`. |

---

## 3. Matched Resource Tax vs. Vanilla (Pooled Across Matched Seeds)

*(`rails+skill` excludes `video`, where `skill` already includes the binary. Input tokens include cached reads and cache writes.)*

| Provider | Arm vs. Vanilla | Input Token Delta | Output Token Delta | Claude USD Delta | Wall-Time Delta |
|---|---|---:|---:|---:|---:|
| **Claude Opus 5.6** | `skill` | **+71,289** | −418 | **+$0.100** (+24%) | −4.9 s |
| **Claude Opus 5.6** | `rails` | **+121,051** | −231 | **+$0.140** (+34%) | +6.4 s |
| **Claude Opus 5.6** | `rails+skill` *(A+B only)* | **+42,101** | −283 | **+$0.081** | −0.8 s |
| **Codex GPT-6.3 Astra** | `skill` | **+88,970** | +403 | n/a | **+15.0 s** |
| **Codex GPT-6.3 Astra** | `rails` | **+4,038** | −99 | n/a | −4.4 s |
| **Codex GPT-6.3 Astra** | `rails+skill` *(A+B only)* | **+65,103** | +112 | n/a | +4.7 s |

Per-workflow highlights:
- On `rewrite`, `skill` (`humanizer`) raised Claude cost **+72%** ($0.137 -> $0.236) for zero improvement in AI-tell removal (`6/6` vanilla vs `6/6` skill).
- On `video`, `vanilla` (stock `ffmpeg`+`ffprobe`) was **cheapest on Claude** ($0.604 / 307k tokens vs $0.692 / 450k `skill` vs $0.822 / 606k `rails`), while on Codex `rails` (no `SKILL.md`) saved **232k tokens and 36.5 seconds** vs `skill` (390k / 132s vs 622k / 168s).

---

## 4. Recommended Next Step (Do Not Run Stage 2 on These Three As-Is)

All three models (Opus 5.6, Astra 6.3, Neon) agree: **do not spend another 66 trials scaling these three ceiling-saturated tasks.** Instead:
1. **Optional quick cleanup:** Blindly adjudicate the 24 saved `rewrite` outputs (or upgrade `rewrite/check.py` and `--regrade` post hoc) to record clean human/semantic scores.
2. **Real test of the Facts & Rails thesis:** Build **1–2 genuinely non-ceiling stateful workflows** — one **live e-commerce ops/write-rail workflow (`commerce_ops`)** and one **live trading/risk stateful workflow (`live_risk_ops`)** — and run the 4-arm comparison **only after vanilla calibration confirms 30–75% real substantive clean sessions** with deterministic ledger/state checks.
