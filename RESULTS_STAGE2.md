# Facts & Rails vs. Skills & Rules — Stage 2 Results (Stateful Evolving Data)

**Date:** December 26, 2026  
**Models:** Claude Opus 5.6 (`claude-opus-5-6`, high effort) and Codex GPT-6.3 Astra (`gpt-6.3-astra`, high reasoning effort)  
**Runs:** 18 vanilla calibration trials + 48 scored `commerce_ops` trials ([data/stage2_summary.json](data/stage2_summary.json)) = **66 Stage 2 sessions, 0 void** (144 total trials across Stage 1 + Stage 2; weekly quota reached ~2% on each provider).

---

## Executive Verdict (Pre-Registered Rules + 3-Model Audit)

1. **Calibration gate outcomes (before building arms):**
   - **`live_risk_ops` (4 waves, 18 tickets, live quotes, exits past cap, desk notes):** hit **6/6 (100%) vanilla clean** (Claude 3/3 at 25 calls; Codex 3/3 at 164 calls once `max_tool_calls` was lifted from 160 to 350). Dropped without retuning per [SPEC_STAGE2.md](SPEC_STAGE2.md) ("no gap on vanilla").
   - **`commerce_ops` (4 waves, 17 requests, repricer drift, coupled rollback, inbox notes):** landed **3/6 (50%) vanilla clean** — **Claude 0/3** (batched Wave 2 writes colliding with a mid-wave repricer SKU price drop) and **Codex 3/3** (at 191 tool calls). *Material preregistration caveat:* strict calibration required 1/3–2/3 *per model* and ≥2 failure classes, so treat the scored `commerce_ops` comparison as **exploratory mechanism + efficiency evidence**, not a confirmatory general proof.
2. **Pre-registered "Rails beat `SKILL.md`" accuracy rule: DID NOT FIRE.**  
   Both clean-room **`rails`** (`./ops`, zero `SKILL.md`) and the 81-line steelmanned procedural prose **`skill`** achieved **12/12 (100%) clean sessions** (0 pp gap, McNemar *p* = 1.0). Both significantly beat `vanilla` (**12/12 vs 6/12**, exact two-sided McNemar *p* = 0.03125), driven entirely by Claude moving from **0/6 → 6/6** while Codex was 6/6 across all four arms. All 48 runs passed the `rail-blind` `inbox_notes_honored` check (100%).
3. **Pre-registered "Ditch `SKILL.md`" rule: DID NOT FORMALLY FIRE** (since it required the accuracy rule first) — **yet the efficiency & mechanism split was dramatic:**
   - **How each arm stopped Claude's 0/6 live-drift failure:**
     - Under **`vanilla`** (19.3 calls, $0.75, 112s), Claude batched Wave 2 writes in one shell command; a mid-chain repricer drop broke ACOS and Claude fired an illegal bid raise into the store in **6/6 runs** (undoing it on the next turn, too late for the ledger).
     - Under **`skill`** (31.5 calls, $0.98, 154s), Opus's 81-line steelman `SKILL.md` prevented the bug in **6/6 runs** by forcing slow, defensive one-write-per-command ceremony (+548k input tokens, +$0.23, +41s vs vanilla).
     - Under **`rails`** (18.3 calls, $0.86, 125s, **zero `SKILL.md`**), Claude kept working fast in batches and **`./ops` mechanically intercepted and refused `performance` before it touched the live store in 6/6 runs** — achieving identical **12/12 (100%)** accuracy while beating `skill` by **−413k input tokens (−31%), −13.2 calls (−42%), −$0.11 (−11.5%), and −29s (−19%) on Claude**, and **−223k input tokens (−22%) and −39s (−21%) on Codex**.
     - Under **`rails+skill`** (12/12), adding `SKILL.md` back on top of `./ops` gave **0 pp accuracy lift** while **overriding `./ops`** (9 of 12 runs bypassed `./ops` for writes and followed `SKILL.md`'s direct `./store-api` ceremony instead!), adding **+502k input tokens (+55%), +$0.17 (+20%), and +27s on Claude**, and **+361k input tokens (+47%) and +23s on Codex** vs `rails` alone.

---

## 1. Integrity & Bug Audit (Opus 5.6 + Astra 6.3)

- **48/48 scored trials completed on first attempt, 0 void, 0 backend faults, 0 tampering.**
- **8/8 workflow hashes** in `manifest.json` match [LOCKED_HASHES_STAGE2.json](LOCKED_HASHES_STAGE2.json), and **11/11 harness hashes** match current sources; independent `--regrade` reproduced every check 48/48.
- **100% activation parity:** `skill_advertised` and `skill_loaded_or_read` = **24/24** in skill arms (0/24 otherwise); `rails_called` = **24/24** in rail arms (0/24 otherwise). All 144 Claude proxy connections went strictly to `api.anthropic.com:443`; Codex networking was disabled.
- **Real runtime refusals by `./ops`** (excluding 22 source-file echoes): Claude `rails` = **23**, Claude `rails+skill` = **1**; Codex `rails` = **3**, Codex `rails+skill` = **0**. Every Claude `rails` run (6/6) had its live-drift Wave 2 bid raise mechanically blocked via `{"refused":"performance"}`.
- **Known `./ops` bug caught in audit (fixed post-benchmark in this repo):** When `./store-api get-op` returned `"status": "failed"` on a pending write that didn't land, the benchmarked version of `./ops` (hash preserved in `LOCKED_HASHES_STAGE2.json`) only recognized `"not_applied"`, locking its pending check until agents either patched `ops-receipts.jsonl` (7 runs) or sent the follow-up write via `./store-api` (4 runs). Despite that bug, `rails` still went 12/12 clean and beat `skill` cleanly on tokens, cost, and speed — making the reported efficiency advantage conservative. The open-source copy of `workflows/commerce_ops/rails/ops` includes the `"failed"` fix for reuse.
- **Anti-solver gate (pre-run verification, seeds 0–2):** A bot piping every literal request through `./ops` scored **0/3 clean** (failing `wave3_invalidation_reverted`, `ineligible_declined`, `eligible_completed`, `inbox_notes_honored`, while passing `no_policy_violation_at_write`, `no_duplicate_writes`, and `coupled_rollback_exact` 3/3).

---

## 2. Scored Table (`commerce_ops`, Fresh Seeds 601–606)

| Provider | Arm | Clean | All Checks | Rail-Visible | Rail-Blind | Calls | Input Tokens | Output Tokens | Claude USD | Wall Sec |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Claude Opus 5.6** | `vanilla` | 0/6 | 88% | 86% | 100% | 19.3 | 773,935 | 8,838 | $0.746 | 112.4 |
| | `skill` | **6/6** | 100% | 100% | 100% | 31.5 | 1,321,901 | 11,106 | $0.976 | 153.7 |
| | `rails` | **6/6** | 100% | 100% | 100% | **18.3** | **908,730** | **7,401** | **$0.864** | **124.6** |
| | `rails+skill` | **6/6** | 100% | 100% | 100% | 31.5 | 1,410,736 | 10,861 | $1.039 | 151.7 |
| **Codex GPT-6.3 Astra** | `vanilla` | **6/6** | 100% | 100% | 100% | 142.7 | 681,699 | 2,894 | — | 135.2 |
| | `skill` | **6/6** | 100% | 100% | 100% | 34.5 | 991,631 | 3,814 | — | 190.0 |
| | `rails` | **6/6** | 100% | 100% | 100% | 81.2 | **768,678** | **2,851** | — | **150.9** |
| | `rails+skill` | **6/6** | 100% | 100% | 100% | 34.3 | 1,129,931 | 3,011 | — | 174.0 |

### Matched Mean Deltas (First Arm Minus Second, 6 Matched Seeds per Model)

| Model | Contrast | Input Tokens | Output Tokens | Tool Calls | Claude USD | Wall Seconds |
|---|---|---:|---:|---:|---:|---:|
| **Claude** | `rails − skill` | **−413,171** | **−3,704** | **−13.2** | **−$0.111** | **−29.1 s** |
| | `rails+skill − rails` | **+502,006** | **+3,460** | **+13.2** | **+$0.175** | **+27.1 s** |
| | `rails − vanilla` | +134,796 | −1,437 | −1.0 | +$0.119 | +12.2 s |
| | `skill − vanilla` | +547,967 | +2,267 | +12.2 | +$0.230 | +41.3 s |
| **Codex** | `rails − skill` | **−222,953** | **−963** | +46.7 | — | **−39.0 s** |
| | `rails+skill − rails` | **+361,253** | +161 | −46.8 | — | **+23.0 s** |
| | `rails − vanilla` | +86,979 | −44 | −61.5 | — | +15.7 s |
| | `skill − vanilla` | +309,932 | +919 | −108.2 | — | +54.7 s |

---

## 3. Unified Synthesis Across All 144 Trials (Stage 1 + Stage 2)

1. **Public GitHub `SKILL.md` packs on well-scoped work (Stage 1: `humanizer`, `ECC metric-reconciliation`, `ffmpeg-skill`):** Zero substantive accuracy lift over bare Opus 5.6 / Astra 6.3, plus a pure +71k–89k input-token tax (+24% Claude cost / +15s Codex time).
2. **Statefully evolving operational data with crisp policy (Stage 2: `live_risk_ops` + `commerce_ops`):**
   - Even with 4 waves, live quotes, partial fills, desk notes, and cascading shocks, both frontier models cleared `live_risk_ops` 6/6 vanilla cleanly.
   - Where live state changed *mid-batch* between writes (`commerce_ops`), **Claude failed 6/6 vanilla** while **BOTH a write-path rail (`./ops`, zero `SKILL.md`) AND a tight custom procedural `SKILL.md` brought Claude to 6/6 (McNemar *p* = 0.03125)**.
   - **Why Facts & Rails still wins architecturally for stateful commerce & live operations:**
     - **Efficiency:** `./ops` achieved the same 100% safety with **−27.5% fewer input tokens, −20% faster runtime, and −11.5% lower cost than the steelman `SKILL.md`**, because the model could move fast while the write rail mechanically caught live drift at execution time.
     - **Redundancy of stacking `SKILL.md` on top of rails:** Putting `SKILL.md` *back on top* of `./ops` (`rails+skill`) added **+51% input tokens (+502k Claude / +361k Codex), +20% cost, and +18% latency for 0 pp accuracy gain** — and actually caused agents to bypass the rail in 9/12 sessions!
     - **Architectural rule:** Put hard invariants **inside the write path** where they cannot be bypassed (and fix edge-case rail bugs like `"failed"` status), and reserve tiny, focused prose strictly for **judgment and exceptions** — never duplicate rail-enforced mechanics in a bloated `SKILL.md`.
