# Reddit Post Drafts — Facts + Hard Execution Rails vs. `SKILL.md`

---

## Draft 1: `r/ClaudeAI` / `r/ClaudeCode` (Practitioner / Builder Tone)

**Title:** We ran 144 sandboxed trials testing `SKILL.md` vs. deterministic write-path rails on Claude Opus 5.6 & Codex — stacking `SKILL.md` on top of rails actually made agents slower, costlier, and bypass the rails 9/12 times

**Body:**

We run production AI agents on live, constantly-changing e-commerce accounts, and for months we kept piling on `SKILL.md` files and rules every time an agent made a mistake. Eventually we got tired of guessing whether `SKILL.md` files were helping or hurting — so we built a locked, sandboxed 4-arm benchmark (`vanilla`, `skill`, `rails`, `rails+skill`) and ran **144 trials (0 void)** across Claude Opus 5.6 and Codex GPT-6.3 Astra.

We just open-sourced the full harness, specs, locked hashes, audited data, and a minimal zero-dependency Python rail starter template (MIT): `[INSERT GITHUB REPO URL]`

### What we found (with full honesty about what *didn't* fire)

**Stage 1 — Top-starred GitHub `SKILL.md` packs (78 trials)**
We tested three popular public skills (`blader/humanizer`, `affaan-m/ECC`, `kajisho5/ffmpeg-skill`) on well-scoped tasks:
- **0 pp real accuracy lift** over bare frontier models (both Opus 5.6 and Astra 6.3 already solved ~100% of the substantive work natively once regex false negatives were audited out).
- Pure overhead: **+71k–89k input tokens** (+24% Claude cost, +15s Codex wall time). On writing alone, `humanizer` increased Claude cost **+72%** for identical 6/6 quality.

**Stage 2 — Live, changing operational data (`commerce_ops`, 48 scored trials)**
Static tasks hit ceiling, so we built a stateful 4-wave commerce workflow where a live backend repricer drops SKU prices *mid-batch* between agent writes (invalidating pending bid raises), plus coupled rollbacks and human `inbox/` judgment notes that a code rail can't see:
- **Bare Claude Opus 5.6 failed 6/6 runs.** It batched writes efficiently and fired an illegal bid raise into the live store right after a mid-batch price drop.
- **Accuracy tied between bespoke `SKILL.md` and write-path rails:** Both a tight, custom-written 81-line `SKILL.md` AND a clean-room write-path CLI (`./ops`, **zero `SKILL.md`**) fixed Claude to **6/6 (100%, McNemar p = 0.03125)** while passing 100% of the `rail-blind` `inbox/` judgment checks. *(To be transparent: our preregistered accuracy superiority rule over custom `SKILL.md` did not fire — accuracy tied 12/12 vs 12/12.)*
- **The real split was mechanism and overhead:**
  - `SKILL.md` prevented bad writes by forcing slow, defensive one-write-per-command ceremony (+548k tokens, +41s vs vanilla).
  - `./ops` rails (zero `SKILL.md`) let Claude work at full speed and **mechanically blocked the live-drift raise at execution time** (23 real runtime refusals across 6/6 Claude runs, 0 ledger breaches) — beating `skill` by **−31% input tokens (−413k), −42% tool calls, −19% wall time, and −11.5% cost on Claude** (and −22% tokens / −21% time on Codex).
- **The smoking gun — stacking `SKILL.md` on top of rails (`rails+skill`) was strictly worse:**
  - **+55% input tokens (+502k Claude / +47% +361k Codex), +20% cost, +18–22% slower** for **0 pp accuracy gain**.
  - Worse: in **9 of 12 `rails+skill` runs**, the prose skill's step-by-step instructions actually talked the agent into **bypassing `./ops` altogether** and hitting raw `./store-api` directly!

### What we changed in production because of this
We stripped all 9 prose `SKILL.md` files out of our production workspace kits and split everything cleanly into:
1. **Reconciled Facts** (a fast 1-read summary JSON + on-demand detail).
2. **Non-bypassable Write-Path Rails** (fresh live state check right before write, hard step/stock/policy caps, structured refusal JSON with live facts, read-back, append-only receipt log, deterministic `undo`).
3. **≤ 1 page of non-duplicative prose** strictly for human judgment, standing client exceptions, and CLI usage.

### Honest caveats up front
- Codex cleared `commerce_ops` vanilla 6/6 (spending 143 tool calls to manually check state before every single write), so treat Stage 2 as exploratory mechanism + efficiency evidence rather than a universal accuracy claim across every model.
- During dual-model audit, we caught a `"failed"` vs `"not_applied"` bug in our benchmarked `./ops` rail — agents still recovered and `rails` still beat `skill` cleanly, making the efficiency win even more conservative. The OSS copy includes the fix.

Happy to answer questions about the sandbox harness, the anti-solver gates, or how we migrated away from `SKILL.md` stacks in production!

*(Attach `data/charts/stage2-rails-vs-skills.png` and `data/charts/stacking-tax-bypass.png`)*

---

## Draft 2: `r/AI_Agents` / `r/LocalLLaMA` (Experimental Rigor & Architecture Tone)

**Title:** [Benchmark + Open-Source Harness] 144 locked trials comparing `SKILL.md` vs. Deterministic Write-Path Rails on Stateful Ops: Why stacking prose skills on top of tools adds +55% tokens and triggers rail bypasses

**Body:**

There's a huge push right now to solve agent reliability by stacking `SKILL.md` files. We wanted actual controlled data on three questions:
1. Do top-starred GitHub `SKILL.md` packs improve frontier coding agents (`claude-opus-5-6`, `gpt-6.3-astra`)?
2. On stateful, live-changing operations where bare models actually fail, how does a bespoke `SKILL.md` compare to a deterministic write-path rail CLI (`./ops`, zero `SKILL.md`)?
3. What happens when you combine both (`rails+skill`)?

We preregistered the specs, SHA-256 locked all workflow/skill/rail hashes before running, enforced network-isolated sandboxes (macOS `sandbox-exec` + allowlist HTTP proxy), ran an anti-solver bot gate (0/3 clean for naive piping), and audited every trial independently with both models (**144 trials total, 0 void**).

**Repo (MIT — harness, locked specs, data, presentation deck, and minimal CLI rail template):** `[INSERT GITHUB REPO URL]`

### Summary of Findings
- **Stage 1 (78 trials, public GitHub skills):** 0 pp substantive lift on `rewrite`, `reconcile`, and `video` after auditing out regex false negatives; +71k–89k input tokens (+24% Claude cost, +15s Codex wall time).
- **Stage 2 (66 trials, stateful `commerce_ops` with mid-batch live price drift + hidden `inbox/` exceptions):**
  - Bare Claude Opus 5.6: **0/6 clean** (batched writes collided with mid-wave repricer drift).
  - Bespoke 81-line `SKILL.md`: **6/6 clean** (1,322k input tokens, 31.5 calls, 153.7s, $0.98) — stayed safe via slow single-write ceremony.
  - Clean-room `./ops` write rail (0 `SKILL.md`): **6/6 clean** (909k input tokens, 18.3 calls, 124.6s, $0.86) — **−31% tokens, −42% calls, −19% wall time, −11.5% cost**, mechanically refusing 23 illegal writes at execution time (`{"refused":"performance"}`) with 0 ledger breaches.
  - Stacked `rails+skill`: **6/6 clean**, **+55% input tokens (+502k on Claude; +47% on Codex), +20% cost, +22% wall time** vs `rails` alone — and **9/12 runs abandoned `./ops` for raw `./store-api` calls** following the skill prose.
  - All 48 runs passed 100% of `rail-blind` `inbox/` judgment checks — removing `SKILL.md` did not hurt human-judgment exceptions.

### Architectural Takeaway
Put hard invariants **inside the write path** so the model can move fast and get structured JSON refusals on live state drift. Keep tiny prose strictly for judgment/exceptions that code cannot see — and **never duplicate rail-enforced mechanics in a `SKILL.md`**, or you pay a 50%+ token tax and risk talking the agent around your own guardrails.

*(Attach `data/charts/stage2-rails-vs-skills.png`, `data/charts/stacking-tax-bypass.png`, and `data/charts/architecture-matrix.png`)*
