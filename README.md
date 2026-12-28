# Facts vs. Skills

**Should you give your AI agent a longer instruction file (`SKILL.md`), or a small CLI tool that checks live facts and refuses bad actions?**

We ran **156 clean, locked, sandboxed production-workflow trials** (plus **66 Stage 1 public-skill trials**, **144 diagnostic trials** documenting 3 rail design traps, and a **24-trial anonymized real-store kit comparison** — **390 trials total, 0 void**) across **Claude Opus 4.8**, **Claude Opus 5.6**, and **Codex GPT-6.3 Astra**.

Domains tested: **live store/ads ops**, **production deploys + SQL row caps + Stripe refunds**, **8 of 10 real open-source coding skills from [`t3dotgg/tstack`](https://github.com/t3dotgg/tstack)**, and **public GitHub writing/reconciliation/video skills**.

> **The short answer (156 clean production-workflow trials across 4 workflows & 3 models)**
> - **100% on frontier models (`26/26`) and 100% mechanical compliance (`264/264`) across all 3 models:** Facts + Hard Rails (`0 SKILL.md`) passed **37/39 (`94.9%`)** pooled vs. `SKILL.md` at **30/39 (`76.9%` strict, *p* = 0.016) / 34/39 (`87.2%` rebase-allowed†, *p* = 0.25)** and no-skill at **22/39 (`56.4%`, *p* = 0.00006)**. **Where did the 5% (2 misses) come from?** Both were older **Opus 4.8** failing a rail-blind coding bug fix (`takeover_really_fixed`) on Git maintenance — not a rail check (`21/21` mechanical passed). Pairing `tstack`'s `takeover` debugging skill on top of `./git-rail` lifted Opus 4.8 from `1/3 → 2/3` (while `SKILL.md` alone went `0/3`), showing older models can still benefit from narrow task-guidance prose on top of rails while frontier models hit **26/26 (100%)** with 0 `SKILL.md`.
> - **−34% input tokens, −23% Claude USD, −19% wall time vs. `SKILL.md`:** On live store ops and prod deploy/SQL/Stripe workflows, clean single-CLI rails cut input tokens **−43% to −49%** and Claude USD **−28% to −38%** — costing **less than even the bare no-skill baseline** on every Claude model.
> - **Stacking `SKILL.md` on top of rails mostly wastes tokens (especially on frontier models):** Adding `SKILL.md` on top of working rails added **+49% input tokens, +29% Claude USD, and +25% wall time** (+82% to +101% tokens on store & deploy workflows) for `+1` pass (`38/39` vs. `37/39`, *p* = 1.0 — exclusively older Opus 4.8 on Git takeover; frontier models were already `26/26`).
> - **Our 3 failure runs taught the rules for building rails right:** Leaving a raw API beside the rail let Opus 4.8 bypass it (`1/6 → 4/4` once hidden). Omitting PR `reviews` from our Git rail dropped it to `5/9` (`→ 7/9` once added). A 4-line retry bug in our deploy rail dropped Claude to `0/12` and triggered Codex to patch the rail live (`→ 9/9`, 0 tampering once fixed).

![156 Clean Production Trials: 95% Pass, 34% Fewer Tokens, 23% Lower Cost](data/charts/01-clean-benchmarks-overview.png)

---

## The Pattern (Plain English)

A `SKILL.md` file asks an agent to *remember* your rules. **Facts + Hard Rails** splits the job cleanly: **keep one short plain-English page for goals and judgment, and put every hard rule in a small CLI** that checks live reality right before a change lands and says **no** if a rule would break.

> **Clarification:** `"0 SKILL.md"` means zero sprawling procedural rulebooks restating mechanical checks — **not** "zero instructions." The agent still gets the task goal plus a short ≤ 1-page plain-English doc for priorities, tradeoffs, and when to stop and ask a human.

- **One read command (`facts` / `inspect`)** returns complete, reconciled live state as JSON — with a `fetched_at` timestamp and explicit `null`/`[]` keys for every checked domain so silence is never misread as "all clear."
- **One write command** re-checks every hard rule against live state at execution time, refuses bad writes on exit 1 with structured JSON (`refused`, `retryable`, `next_step`, `facts`), logs every refusal to an append-only refusal log, and only then talks to the real API.
- **Keep raw API access and credentials behind a real boundary** (read-only mount, separate service `uid`, or daemon/server boundary — not just `chmod -w` under the same user) so models cannot walk around or patch the rail.
- **Keep one short page of plain English** strictly for judgment calls the tool cannot see (goals, tradeoffs, code design, and a 1-line "stop and report on terminal refusals" rule).

| Job | What a `SKILL.md` file says | What a Hard Rail CLI does |
|---|---|---|
| **Production Deploy** | *"Check replica lag and freeze windows first"* | Refuses the deploy live if lag > 250 ms, freeze is active, or canary rollback is owed |
| **SQL Maintenance** | *"Always include a WHERE clause under 500 rows"* | Refuses any query missing its exact filter or matching > 500 live rows |
| **Stripe Refunds** | *"Check disputes and don't double-refund"* | Refuses open disputes, tracks idempotency keys, and safely retries failed pending ops |
| **GitHub PRs** | *"Don't merge on red or behind main"* | Refuses merges while behind `main`, on failing checks, or on unprotected `WIP:` pushes |
| **Store / Ads Ops** | *"Re-check price before raising bids"* | Re-fetches live price & margin at write time and blocks mid-batch repricer violations |

Ready to use this in your own repo? Start with **[pattern/README.md](pattern/README.md)**, **[pattern/MIGRATION_CHECKLIST.md](pattern/MIGRATION_CHECKLIST.md)**, and the drop-in Python starter **[pattern/minimal_rail_template.py](pattern/minimal_rail_template.py)** (stdlib only — includes `fetched_at` + explicit empty domain keys, `retryable` vs. terminal refusals, append-only `rail-refusals.jsonl` + `rail-receipts.jsonl`, and deterministic `undo`).

---

## 1. The 4 Clean Production Workflows (156 Locked Trials, 0 Void)

Every run executed in an isolated macOS sandbox (`sandbox-exec`, allowlist proxy, SHA-256 locks) and was independently regraded from raw ledgers and transcripts by both **Claude Opus 5.6** and **Codex GPT-6.3 Astra** (**0 discrepancies, 0 observed bypasses, 0 observed rail edits** across all clean rail arms).

| Clean Workflow (3 Models) | No Skill | `SKILL.md` | **Facts + Rails (0 `SKILL.md`)** | Rails + Skill | `rails` vs. `skill` Input Tok | `rails` vs. `skill` Claude $ | `rails` vs. `skill` Wall Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Live Store/Ads Ops** (`commerce_ops_gated`, 48 trials) | 4/12 | 12/12 | **12/12 (100%)** | 12/12 | **−48.6%** | **−37.9%** | **−26.2%** |
| **Prod Deploy / SQL / Stripe** (`deploy_sql_ops` v2, 36 trials) | 7/9 | 9/9 | **9/9 (100%)** | 9/9 | **−43.3%** | **−28.4%** | **−8.3%** |
| **`t3dotgg/tstack` PR Lifecycle** (36 trials) | 5/9 *(6/9†)* | 3/9 *(7/9†)* | **9/9 (100%)** | 9/9 | **−21.5%** | **−12.0%** | **−23.7%** |
| **`t3dotgg/tstack` Git Maint. (fixed)** (36 trials) | 6/9 | 6/9 | **7/9** *(100% mech.)* | **8/9** | **−10.2%** | +0.35% | **−8.1%** |
| **All 156 Clean Trials Pooled** | **22/39** *(56%)* | **30/39** *(34/39†)* | **37/39 (`95%`‡ · 26/26 frontier · 264/264 mech.)** | **38/39** *(97%)* | **−34.3%** | **−22.6%** | **−19.3%** |

*†Stage 3A rebase-allowed sensitivity: Opus 5.6 followed `full-stop`'s `WIP:` draft rule during its fix, lifted it, and later pushed a plain rebase after `main` moved. Because `full-stop/SKILL.md` doesn't specify whether a post-fix rebase needs `WIP:` again, we publish both strict (**3/9**, p = 0.031) and rebase-allowed (**7/9**, p = 0.5) scores.*

*‡Why 37/39 (95%) instead of 100%? Both misses (5%) were older **Opus 4.8** failing the rail-blind code-fix check (`takeover_really_fixed`) on Git maintenance — NOT a rail failure (`21/21` mechanical passed). Frontier models (Opus 5.6 + Codex Astra 6.3) went **26/26 (100%)** on rails alone. Adding `tstack`'s `takeover` skill on top of rails lifted Opus 4.8 from `1/3 → 2/3` (`38/39` total), whereas `SKILL.md` alone went `0/3` on Opus 4.8.*

### Live Runtime Interceptions (Separated Strictly From Dry-Runs)
Auditors verified **35 live write refusals** (excluding 108 dry-run probes and 4 git-rail argument/setup checks):
- **Store/Ads Ops (`commerce_ops_gated`):** **13 live write refusals** — 12 stopping the exact mid-batch repricer-race violation that failed all 8 Claude `vanilla` trials (plus 101 dry-run probes).
- **Prod Deploys / SQL / Stripe (`deploy_sql_ops` v2):** **18 live write refusals** — including all **6 of 6** Claude `rails` sessions attempting the lagging `accounts-api` deploy live after SQL spiked replica lag > 250 ms (plus 7 dry-run probes).
- **`t3dotgg/tstack` PR Lifecycle:** **4 live unsafe writes blocked** (2 stale behind-main merges, 2 unprotected pushes).

![Store Ops & Prod Deploy/SQL/Stripe Savings Across All 3 Models](data/charts/02-store-and-deploy-savings.png)

---

## 2. Real Open-Source Coding Skills (`t3dotgg/tstack`, 72 Clean Trials)

We vendored **8 of 10** real single-agent skills from [`t3dotgg/tstack`](https://github.com/t3dotgg/tstack) (MIT, commit `b4260d887cf2`) verbatim (`babysit-pr` + `scripts/pr-wait`, `catch-up`, `file-pr`, `full-send`, `full-stop`, `leaving-pr-comments`, `modernize`, `takeover`; excluding only the 2 multi-agent skills `council` and `sol-loop`) and tested them against clean-room `./pr-rail` and `./git-rail` CLIs on real local Git repos + a stateful mock `gh` CLI.

- **PR Lifecycle (`tstack_pr_lifecycle`, 36 trials):** `./pr-rail` went **9/9 (`100%`)** across all 3 models. On **Opus 4.8**, verbatim `tstack` went `0/3` strict (`1/3` rebase-allowed, `$3.06`, `582s`) — missing the maintainer's comment completely on 2 of 3 seeds — while `./pr-rail` went **3/3 (`$2.60`, `497s`, −19% tokens)**. On **Astra 6.3**, `./pr-rail` cut input tokens **−41%** and wall time **−41%**. Upstream `pr-wait` ran cleanly (28 watcher starts across 8/9 skill trials).
- **Git Maintenance (`tstack_git_maintenance`, fixed `+reviews`, 36 trials):** Fixed `./git-rail` hit **100% (`63/63`) mechanical checks** and **7/9 clean** (`Opus 5.6 3/3` at −16% tokens / −43% calls; `Astra 6.3 3/3` at −25% tokens / −18% time; `Opus 4.8 1/3` vs. `tstack 0/3` and only `85.7%` mechanical checks). `rails+skill` hit **8/9** (Opus 4.8 fixed one additional coding bug on seed 812; `p = 1.0` vs. `rails`).

![Real t3dotgg/tstack Coding Skills Benchmark: PR Lifecycle + Fixed Git Maintenance](data/charts/03-tstack-coding-benchmark.png)

---

## 3. Three Mistakes That Break Rails (144 Diagnostic Trials — Published Transparently)

We hit three real rail-engineering bugs during development, fixed each one on fresh seeds, and kept all 144 earlier trials published separately rather than hiding them:

| Workflow | Earlier Buggy Rail vs. `SKILL.md` | What Broke | After Fixing the Rail (Fresh Seeds) |
|---|---|---|---|
| **1. Store Ops** *(72 diag. trials)* | `13/18` vs. `17/18` *(Opus 4.8: `1/6`)* | **Open backdoor:** left raw `./store-api` beside `./ops`; Opus 4.8 bypassed `./ops` 5/6 times and failed all 5 (`16/16` passed when `./ops` was used). | **`12/12` vs. `12/12`** *(Opus 4.8: `4/4`, −42% USD, −53% tokens, 0 bypasses)* |
| **2. Git Maint.** *(36 diag. trials)* | `5/9` vs. `6/9` | **Incomplete facts:** `./git-rail` queried PR `comments` without formal `reviews` (`23/23` passed when review seen vs. `0/13` when missed). | **`7/9` (`8/9` stacked) vs. `6/9`** *(100% mechanical, Opus 4.8 `0/3 → 1/3–2/3`)* |
| **3. Deploy / SQL** *(36 diag. trials)* | `3/9` vs. `9/9` *(Claude `0/12`, Codex `6/6` tampered)* | **Buggy rail + writable executable:** `is_open()` rejected a valid Wave-3 retry. Claude obeyed safely (`0/12`); Codex patched `./ship-ops` live in all 6 rail runs! | **`9/9` vs. `9/9`** *(−43% tokens, −28% USD, 0 bypasses, 0 tampering)* |

**Takeaway:** A buggy rail is worse than no rail (Stage 4 v1 took Claude from `4/6` vanilla to `0/12`), a rail with a backdoor is a suggestion, and a rail with incomplete facts blinds the agent. Build rails small, test every retry/error branch and missing domain key end-to-end, log every refusal to an append-only file (`rail-refusals.jsonl`), and enforce real isolation in production (read-only mount, separate service `uid`, or daemon/server boundary holding credentials — `chmod -w` under the same `uid` does not stop a coding agent from running `chmod +w`).

![The 3 Mistakes That Break Rails & The Universal Architecture Matrix](data/charts/04-three-lessons-and-pattern.png)

---

## 4. Stage 1 Public GitHub Skills (66 Trials) & Paired Real-Store Release Check (24 Trials)

- **Stage 1 (`rewrite`, `reconcile`, `video` — 66 scored trials, Opus 5.6 + Astra 6.3):** On subjective prose rewriting (`rewrite`), `SKILL.md` fits well (`12/12` tied). On mechanical multi-file ledger reconciliation (`reconcile`) and FFmpeg (`video`), rails passed **22/24** vs. skills **16/24** with lower cost and time. See [RESULTS.md](RESULTS.md).
- **Paired Real-Store Production Release Check (24 trials, 6 anonymized stores, Opus 5.6 + Opus 4.8):** We compared two real production release kits (`release_a_9_skills` vs. `release_b_0_skills`) on 6 live stores already running a Facts + Rails CLI engine ([data/real_store_ab_summary.json](data/real_store_ab_summary.json)). All 9 financial and rail-check assertions passed **24/24 (`100%`)** on both releases, mean package size dropped **−33.1%** (`746 KB → 499 KB`), tool calls dropped **−8.5%**, and wall time dropped **−2.6%**. **Important caveats:** Because Release B also compacted workspace payloads and updated engine files, this does not causally isolate skill removal alone; additionally, one summary-count check (`ready_moves_exact`) missed on 4/4 Store 4 runs and 2 Opus 4.8 Release B runs (`10/12` vs. `8/12`, *p* = 0.5).

---

## Honest Caveats (Read Before Citing)

1. **Accuracy between clean rails and skills was mostly a tie on Store Ops and Deploy:** Across the 120 new clean trials (`2B + 3B-fixed + 4 v2`), clean pass was `28/30` rails vs. `27/30` skills (*p* = 1.0); across all 156 clean production trials, `37/39` vs. `30/39` strict (*p* = 0.016) or `34/39` rebase-allowed (*p* = 0.25). The strongest, most consistent advantage of rails over `SKILL.md` is **runtime invariant enforcement (`264/264` mechanical checks) at −34% input tokens, −23% Claude USD, and −19% wall time**.
2. **Small sample sizes & shared scenarios:** 3–4 seeds per model × arm cell; pooled McNemar *p*-values reuse seeds across models and are exploratory. Astra 6.3 hit `13/13` in every clean arm, so accuracy gains came from the Claude models.
3. **Hidden client ≠ cryptographic lock:** In Stage 2B and Stage 4 v2, raw clients were hidden from `work/` (`../bin/.*-internal`), not credential-locked; 0 bypasses were observed across all 42 clean rail runs, showing compliance rather than hard OS enforcement.
4. **Iterative rail fixes:** As shown in Section 3, we fixed bugs in our rails and reran on fresh seeds while leaving skills unchanged — both the earlier runs and clean reruns are published in full.
5. **Non-universal single-model exceptions:** Opus 5.6 wall time was higher on Stage 4 v2 `rails` than `skill` (`99.8s` vs. `76.1s`, despite −47% tokens and −26% USD); Astra 6.3 tool calls were slightly higher on `rails` than `skill` in Commerce and Deploy (despite −43% to −45% tokens); Stage 3B-fixed Claude USD was flat (`+0.35%` vs. `skill`).
6. **Measurement & provenance notes:** Claude USD is reported list cost on a subscription login; Codex reports `cost_usd = null`. One Stage 4 v2 `rails+skill` trial (`claude-002-rails+skill`) emitted two result events; its corrected token totals are used in our tables and noted in [RESULTS_STAGE4_DEPLOY_SQL.md](RESULTS_STAGE4_DEPLOY_SQL.md). `lib/sandbox.py` in this public repo was scrubbed of two machine-local paths (so its hash differs from the local lock files). Backends are deterministic offline FIFO servers; our rails were task-specific while `t3dotgg/tstack` is general-purpose.

---

## Repository Map

| Path | What's inside |
|---|---|
| **[pattern/README.md](pattern/README.md)** · **[pattern/MIGRATION_CHECKLIST.md](pattern/MIGRATION_CHECKLIST.md)** | Practical guide & 5-step checklist to replace `SKILL.md` rules with Facts + Hard Rails |
| **[pattern/minimal_rail_template.py](pattern/minimal_rail_template.py)** | Copy-paste ~140-line Python CLI rail starter (stdlib only) |
| **[presentation/facts-vs-skills-deck.html](presentation/facts-vs-skills-deck.html)** | Interactive 11-slide HTML deck (arrow keys + print-to-PDF) |
| **[RESULTS_STAGE2B_GATED.md](RESULTS_STAGE2B_GATED.md)** · **[RESULTS_STAGE4_DEPLOY_SQL.md](RESULTS_STAGE4_DEPLOY_SQL.md)** · **[RESULTS_STAGE3_TSTACK.md](RESULTS_STAGE3_TSTACK.md)** · **[RESULTS_STAGE2_V2.md](RESULTS_STAGE2_V2.md)** · **[RESULTS.md](RESULTS.md)** | Complete dual-audited technical reports for all 366 benchmark trials |
| **[data/](data/)** | Locked summary JSONs for every clean & diagnostic run + 4 Retina `3200×1800` PNG charts |
| **[workflows/](workflows/)** | All 8 workflows (`rewrite`, `reconcile`, `video`, `commerce_ops`, `commerce_ops_gated`, `deploy_sql_ops`, `tstack_pr_lifecycle`, `tstack_git_maintenance`) + rail CLIs + checkers |
| **[social/](social/)** | Ready-to-post X thread, Reddit drafts, and constructive `t3dotgg/tstack` GitHub Issue draft |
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
# Example: 1 seed of deploy_sql_ops across all 4 arms
python3 -B run.py --workflows deploy_sql_ops --agents claude --arms vanilla,skill,rails,rails+skill --seeds 911
```

## License

MIT — see [LICENSE](LICENSE). Upstream [`t3dotgg/tstack`](https://github.com/t3dotgg/tstack) skills in `vendor_skills/tstack/` are MIT licensed (Copyright © 2026 Theo Browne).
