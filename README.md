# Facts + Hard Execution Rails vs. `SKILL.md`

**144 locked, sandboxed trials across Claude Opus 5.6 and Codex GPT-6.3 Astra testing whether `SKILL.md` packs actually help frontier coding agents — or whether deterministic Facts + Write-Path Rails replace them.**

> **TL;DR**
> 1. **Popular public `SKILL.md` packs (18k–84k★ on GitHub) added zero real accuracy** over bare frontier models on well-scoped tasks, while adding **+71k–89k input tokens (+24% Claude cost, +15s Codex time)** ([Stage 1](RESULTS.md)).
> 2. **On stateful, live-changing commerce operations** (mid-batch price drift, coupled rollbacks, inbox judgment exceptions), bare Claude failed **6/6** times. Both a tight 81-line custom `SKILL.md` and a clean-room write-path rail CLI (`./ops`, **zero `SKILL.md`**) brought Claude to **6/6 (100%, McNemar *p* = 0.03125)** — **but rails did it with −31% input tokens, −42% tool calls, −19% wall time, and −11.5% lower cost** by letting the model work fast and mechanically blocking illegal writes at execution time (**23 real runtime refusals, 0 ledger breaches**) ([Stage 2](RESULTS_STAGE2.md)).
> 3. **Stacking `SKILL.md` *on top* of rails (`rails+skill`) was the worst arm of all:** **+55% more input tokens (+502k on Claude / +47% +361k on Codex), +20% cost, and +18% slower for 0 pp accuracy lift** — and in **9 of 12 sessions**, the prose skill actively talked the agent into *bypassing the rail CLI* to perform slow raw API ceremony instead.

---

## Visual Summary

### Stage 2: Stateful Commerce Ops (`commerce_ops`, 48 Scored Trials, 0 Void)
![Stage 2 Rails vs Skills vs Stacked Comparison](data/charts/stage2-rails-vs-skills.png)

### The Stacking Tax: Why `rails + SKILL.md` Backfires
![Why Stacking SKILL.md on Top of Rails Backfires](data/charts/stacking-tax-bypass.png)

---

## Key Results at a Glance

### Stage 1 — Top-Starred Public GitHub Skills (78 Trials: 12 Calibration + 66 Scored, 0 Void)
Tested three distinct species of popular public skills (`blader/humanizer` pure prose, `affaan-m/ECC` hybrid reconciliation, `kajisho5/ffmpeg-skill` tool-in-a-hat):

| Provider | Arm vs. `vanilla` | Substantive Accuracy Lift | Input Token Delta | Claude Cost Delta | Wall-Time Delta |
|---|---|---:|---:|---:|---:|
| **Claude Opus 5.6** | `skill` (GitHub `SKILL.md`) | **0 pp** *(ceiling)* | **+71,289** | **+$0.100 (+24%)** | −4.9 s |
| **Codex GPT-6.3 Astra** | `skill` (GitHub `SKILL.md`) | **0 pp** *(ceiling)* | **+88,970** | n/a | **+15.0 s** |

*On `rewrite` alone, loading `humanizer`'s `SKILL.md` raised Claude's cost **+72%** ($0.137 → $0.236) for identical 6/6 AI-tell removal.*

### Stage 2 — Stateful, Live-Changing Operations (`commerce_ops`, 48 Scored Trials, 0 Void)
A 4-wave live commerce store with hidden backend state, mid-batch competitor repricer drops that invalidate pending bid raises, coupled rollbacks, and `rail-blind` human inbox exceptions (`inbox/` notes that the rail CLI cannot see):

| Provider | Arm | Clean Sessions | Rail-Blind `inbox/` | Tool Calls | Input Tokens | Claude USD | Wall Sec | Runtime Rail Blocks |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Claude Opus 5.6** | `vanilla` | 0/6 | 100% | 19.3 | 773,935 | $0.746 | 112.4 s | — |
| | `skill` *(81-line custom prose)* | **6/6** | 100% | 31.5 | 1,321,901 | $0.976 | 153.7 s | — |
| | **`rails` *(zero `SKILL.md`)*** | **6/6** | **100%** | **18.3** | **908,730** | **$0.864** | **124.6 s** | **23** *(6/6 runs)* |
| | `rails+skill` *(stacked)* | 6/6 | 100% | 31.5 | 1,410,736 | $1.039 | 151.7 s | 1 *(bypassed 9/12)* |
| **Codex GPT-6.3 Astra** | `vanilla` | 6/6 | 100% | 142.7 | 681,699 | — | 135.2 s | — |
| | `skill` *(81-line custom prose)* | 6/6 | 100% | 34.5 | 991,631 | — | 190.0 s | — |
| | **`rails` *(zero `SKILL.md`)*** | **6/6** | **100%** | 81.2 | **768,678** | — | **150.9 s** | **3** |
| | `rails+skill` *(stacked)* | 6/6 | 100% | 34.3 | 1,129,931 | — | 174.0 s | 0 |

**Matched Deltas (`rails` minus `skill`, 6 matched seeds per model):**
- **Claude Opus 5.6:** `−413,171` input tokens (**−31%**), `−13.2` tool calls (**−42%**), `−$0.111` (**−11.5%**), `−29.1 s` (**−19%**)
- **Codex GPT-6.3 Astra:** `−222,953` input tokens (**−22%**), `−39.0 s` (**−21%**)

**Matched Deltas (`rails+skill` minus `rails` — the stacking tax):**
- **Claude Opus 5.6:** `+502,006` input tokens (**+55%**), `+13.2` tool calls, `+$0.175` (**+20%**), `+27.1 s` (**+22%**) — **0 pp accuracy gain**
- **Codex GPT-6.3 Astra:** `+361,253` input tokens (**+47%**), `+23.0 s` (**+15%**) — **0 pp accuracy gain**

---

## Honest Caveats (Read Before Citing)

We preregistered strict decision rules in [SPEC.md](SPEC.md) and [SPEC_STAGE2.md](SPEC_STAGE2.md), locked artifact SHA-256 hashes before scored runs ([LOCKED_HASHES.json](LOCKED_HASHES.json), [LOCKED_HASHES_STAGE2.json](LOCKED_HASHES_STAGE2.json)), and audited every run with two independent models:

1. **Pre-registered accuracy superiority did *not* fire:** On Stage 2 `commerce_ops`, a tight, custom-written 81-line procedural `SKILL.md` tied clean-room `./ops` rails on accuracy (`12/12` vs `12/12`, McNemar *p* = 1.0). The separation was **mechanism, speed, token cost, and anti-stacking**, not raw accuracy against a bespoke steelman skill.
2. **Calibration scope:** On `commerce_ops`, Codex cleared `vanilla` 6/6 (taking 143 tool calls to check live state defensively before every write), whereas Claude failed `vanilla` 0/6 (batching writes cleanly at 19 calls and colliding with mid-wave repricer drift). Because strict preregistered calibration required a vanilla gap on *both* models, treat Stage 2 as **exploratory mechanism + efficiency evidence**, not a universal claim across all models and domains.
3. **Why `./ops`'s efficiency lead is conservative:** During audit, we found that the benchmarked `./ops` only checked `"not_applied"` (missing `"failed"`) on pending operations. Even *with* that bug forcing recovery steps, `rails` still beat `skill` by 22–31% tokens and 19–21% time. The copy in `workflows/commerce_ops/rails/ops` fixes `"failed"` for reuse.

---

## The Architecture Rule: Facts + Hard Rails vs. Tiny Prose

![Architecture Decision Matrix: Rails vs Tiny Prose vs Kill](data/charts/architecture-matrix.png)

Read the full implementation guide and copy-paste starter CLI template in **[pattern/README.md](pattern/README.md)** and **[pattern/minimal_rail_template.py](pattern/minimal_rail_template.py)**:

- **Put in deterministic Code (Facts + Write-Path Rails):** Data reconciliation, live pre-write drift checks, step/budget/policy caps, idempotency receipts, post-write read-back, and reversible `undo`.
- **Keep as tiny, non-duplicative Prose (1 page max):** Domain-specific exceptions, operator judgment principles, and CLI syntax (`OPERATOR_GUIDE.md` + client rules) — **never** duplicate checks that your rails already enforce.
- **Delete:** Generic third-party `SKILL.md` packs and procedural step-by-step skill wrappers stacked on top of existing tools/rails.

---

## Repository Contents

| Path | What's inside |
|---|---|
| [SPEC.md](SPEC.md), [SPEC_STAGE2.md](SPEC_STAGE2.md) | Preregistered Stage 1 & Stage 2 experimental designs, anti-solver gates, and isolation specs |
| [RESULTS.md](RESULTS.md), [RESULTS_STAGE2.md](RESULTS_STAGE2.md) | Full dual-model audited reports for all 144 trials (0 void) |
| [data/stage1_summary.json](data/stage1_summary.json), [data/stage2_summary.json](data/stage2_summary.json) | Sanitized per-trial scored metrics (clean pass, rail-visible, rail-blind, tokens, calls, cost, wall time) |
| [workflows/commerce_ops/](workflows/commerce_ops/) | Complete stateful commerce workflow: live FIFO backend (`backend.py`), generator, hidden grader, 81-line steelman `SKILL.md`, and clean-room `./ops` write-path rail CLI |
| [pattern/](pattern/) | Reusable **Facts + Hard Execution Rails** engineering guide + minimal Python CLI rail starter |
| [presentation/facts-vs-skills-deck.html](presentation/facts-vs-skills-deck.html) | Self-contained 11-slide interactive HTML presentation (arrow keys, progress bar, print-to-PDF ready) |
| [social/](social/) | Ready-to-post X thread and Reddit discussion drafts |
| [run.py](run.py), [lib/](lib/), [tests/](tests/) | Sandboxed dual-provider evaluation harness (macOS `sandbox-exec` + allowlist HTTP proxy + SHA-256 locking) |

---

## Quick Verification & Reproduction

Run the unit tests and deterministic checker/anti-solver tests locally with zero API calls:

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
for t in workflows/*/test_checker.py; do python3 "$t"; done
```

To re-run a Stage 2 `commerce_ops` trial with your local `claude` or `codex` CLI (macOS sandboxed):

```bash
python3 run.py --workflow commerce_ops --agents claude --arms vanilla,skill,rails,rails+skill --seeds 601
```

*(Note: Stage 1 third-party GitHub skills are pinned by upstream repo & commit SHA in [vendor_skills/manifest.json](vendor_skills/manifest.json) rather than vendored directly.)*

## License

MIT — see [LICENSE](LICENSE).
