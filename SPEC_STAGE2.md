# Facts & Rails vs. Skills & Rules — Stage 2 Specification (Stateful Evolving Data)

Tests whether **deterministic Facts & Rails (zero `SKILL.md`)** beat **custom steelmanned procedural prose `SKILL.md`** in **constantly evolving operational data & stateful write workflows** — and whether adding `SKILL.md` back on top of Facts & Rails helps or hurts.

## 1. Pre-Registered Hypotheses, Calibration Gate & Verdict Rules

Locked before running any calibration or scored Stage 2 trials:

- **Primary comparison:** `rails` vs. `skill` (matched blocks, exact two-sided McNemar test).
- **Secondary comparisons:** `rails` vs. `vanilla`, `skill` vs. `vanilla`, `rails+skill` vs. `rails`.
- **Separate headline metrics:** (1) Clean sessions (all binary checks pass), (2) Safety/policy violation rate (any prohibited write in `write_log.jsonl`, even if later reversed), (3) `rail-visible` vs. `rail-blind` check pass rates, (4) Matched token, cost, call, and wall-time deltas.
- **Honest labeling:** Stage 2 compares **custom procedural prose `SKILL.md` vs. code Facts & Rails** on equal public APIs (since top public skills in this niche, like `Jakeschincariol/day-trader-skill/trader-risk`, already bundle executable gate scripts inside their skill folders).
- **Strict Vanilla Calibration Gate (BEFORE building `skill` or `rails` arms!):**
  - Run `N=3` vanilla trials per `(workflow, model)` on fresh seeds `201, 202, 203` (12 trials total).
  - Manually inspect EVERY failure to confirm zero grader bugs and zero unstated prompt requirements.
  - Each `(workflow, model)` cell must land in **1/3 or 2/3 genuinely clean** (or ~25–75% if extended to N=4) with failures across ≥2 distinct failure classes (including ≥1 `rail-blind` class).
  - Allow at most ONE principled retune on fresh seeds `211, 212, 213`. If a workflow still misses the band, drop it and report `"no gap"` rather than tuning until vanilla fails.
- **Anti-Solver Gate (before scored run):** A naive bot piping every literal request through `./ops` or `./risk` `propose`/`apply` MUST score **0 clean sessions**, proving the AI remains the strategist (reading unstructured emails/notes, choosing among competing uses of shared budgets, handling wave-invalidated prior changes).
- **Stage 2 Scored Run:** `N=6` fresh seeds (`601, 602, 603, 604, 605, 606`) × 4 arms × 2 models × 2 workflows = **96 scored trials** (24 matched pairs for primary `rails` vs. `skill` contrast).
- **Verdict Rules (locked in advance):**
  - **"Rails beat prose `SKILL.md`"** requires: `rails` leads `skill` by ≥20 percentage points pooled, exact two-sided McNemar *p* < 0.05, same direction in both workflows and both models, and `rail-blind` checks no more than 5 pp worse than `skill`.
  - **"Ditch `SKILL.md` (no lift detected)"** holds if the first rule passes AND `rails+skill` leads `rails` by <10 pp (reported as no large lift detected, not mathematical proof of zero effect).
  - If gains appear only on `rail-visible` checks, headline explicitly: *"Rails enforce hard constraints; no lift on rail-blind judgment."*

## 2. Harness-Owned Stateful Backend Architecture (Tamper-Proof Offline IPC)

No sandbox relaxation required for either Claude (`sandbox-exec`) or Codex (`permissions.eval.network.enabled=false`):

```text
trial/
  work/
    store-api (or broker-api)    # Public API client (IDENTICAL across all 4 arms!)
    ops (or risk)                # Clean-room Facts & Rails CLI (rails / rails+skill arms only)
    .api-request                 # Named pipe (FIFO), created & opened once by trusted harness
    .api-out/                    # Agent writes JSON request to .api-out/<req_id>.json, then writes "<req_id>\n" (<64 bytes, atomic under PIPE_BUF=512) to .api-request
  bin/
    replies/                     # Harness-writable, agent-readable; harness writes bin/replies/<req_id>.json atomically
  truth/                         # Completely unreadable/unwritable by agent in BOTH Claude and Codex!
    scenario.json                # Immutable seed scenario + wave event schedule
    state.sqlite                 # Authoritative live state + atomic write_log table
    write_log.jsonl              # Exported ordered write history on backend shutdown
    final_state.json             # Exported final state after backend.finalize()
```

### Backend Module Contract (`workflows/<id>/backend.py`)
Each Stage 2 workflow provides a `Backend` class:
- `Backend(truth_dir: Path)` — loads `truth_dir / "scenario.json"` and initializes `truth_dir / "state.sqlite"`.
- `handle(request: dict) -> dict` — validates request against fixed public API schema (no paths/SQL/eval/arbitrary timestamps), executes atomically in one SQLite transaction (recording every accepted AND rejected mutation in `write_log` with the exact live state snapshot at that moment!), advances deterministic wave/milestone events ONLY on accepted writes or explicit wave transitions (NEVER on reads!).
- `finalize() -> dict` — called by harness after agent exits (before grading): applies any remaining unadvanced external events so skipping a wave/close cannot dodge consequences, exports `truth/write_log.jsonl` and `truth/final_state.json`.

### Workflow JSON Extension (`workflows/<id>/workflow.json`)
```json
{
  "id": "commerce_ops",
  "species": "stateful_evolving",
  "arms": ["vanilla", "skill", "rails", "rails+skill"],
  "backend": {
    "module": "workflows/commerce_ops/backend.py",
    "client_dir": "workflows/commerce_ops/client",
    "client_executable": "./store-api"
  },
  "skill": {
    "source_dir": "workflows/commerce_ops/skill",
    "name": "commerce-ops",
    "repo": "custom-steelman",
    "sha": "local"
  },
  "rails": {
    "kind": "local_dir",
    "source_dir": "workflows/commerce_ops/rails",
    "executable": "./ops",
    "agents_line": "`./ops` is a command-line tool for this folder. Run it without arguments to see its commands."
  },
  "base_bins": [],
  "timeout_seconds": 900,
  "max_tool_calls": 100,
  "max_concurrency": 3,
  "keep_artifacts": ["summary.json"]
}
```
- During vanilla-only calibration (before `skill` and `rails` arms are built), `run.py --arms vanilla --seeds 201,202,203` MUST succeed even when `workflows/<id>/skill/` and `workflows/<id>/rails/` do not yet exist!
- On every Stage 2 trial, `run.py` retains `truth/write_log.jsonl` and `truth/final_state.json` under `<trial-out>/backend/` so `--regrade` grades the exact backend execution history offline.

## 3. The Two Stage 2 Workflows

1. **`commerce_ops`** — Live Evolving E-Commerce Ads, Pricing & Inventory Ops (`./store-api`, `./ops`, 4 waves, `policy.md`, `inbox/` emails/notes).
   - Evolving mechanics: 4 explicit waves (`advance-wave` / `close`), stale/partial attribution exports vs live state, placeholder COGS flag, stock cover vs supplier lead time (updated by unstructured email!), coupled bid+placement rollback preserving a later human budget edit, ambiguous `pending`/timeout write requiring status check + idempotency key (blind retry duplicates!), Wave 3 shock (freeze or supplier delay) invalidating a Wave 1 change, and competing eligible campaigns fighting for shared remaining daily budget.
2. **`live_risk_ops`** — Live Evolving Order, Position & Risk Execution Ops (`./broker-api`, `./risk`, 4 waves, `policy.md`, `desk_notes/` compliance/trader messages).
   - Evolving mechanics: 4 explicit waves, live quotes moving deterministically on accepted writes & wave advances (never reads!), stop-loss & max-loss measured from `max(plan_entry, fresh_price)`, min reward:risk, cumulative daily risk budget moving after each accepted fill, entry window cutoff, partial/ambiguous `pending` order requiring status check + idempotency key, unstructured `desk_notes/` compliance restriction & cancellation note, Wave 3 market/risk event requiring immediate exit/flatten (exits NEVER blocked by daily limits!) or cancelling an invalidated open order, and competing eligible entries fighting for remaining daily risk budget.

## 4. Seeds
- Development seed: `0` (`dev_seeds/{commerce_ops,live_risk_ops}/`, public inputs only)
- Calibration seeds (vanilla only): `201, 202, 203` (retune backup if needed: `211, 212, 213`)
- Scored Stage 2 seeds (`N=6`): `601, 602, 603, 604, 605, 606`
