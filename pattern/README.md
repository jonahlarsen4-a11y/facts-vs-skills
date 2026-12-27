# The "Facts + Hard Execution Rails" Pattern

How to replace bloated `SKILL.md` stacks with **pre-reconciled facts**, **non-bypassable write-path rails**, and **tiny exception prose** — so frontier AI agents move at full speed *and* stay mechanically safe.

---

## Why Stacking `SKILL.md` on Top of Tools Backfires

A common instinct when building production agents is: *"I'll build safety scripts AND write a detailed `SKILL.md` explaining every rule so the model is doubly careful."*

Our Stage 2 benchmark (`commerce_ops`) tested that exact hypothesis (`rails+skill` vs `rails` alone) and found the opposite:

1. **Zero accuracy gain:** Both `rails` and `rails+skill` achieved 100% (12/12) clean sessions.
2. **Massive token, cost, and speed tax:** Adding an 81-line `SKILL.md` back on top of `./ops` added **+55% input tokens (+502k on Claude)**, **+20% dollar cost**, and **+22% wall time** on Claude (+47% tokens / +15% time on Codex).
3. **Active rail bypass (9 of 12 runs):** Because the `SKILL.md` described defensive step-by-step API checks, **9 out of 12 `rails+skill` runs bypassed the `./ops` rail CLI altogether** and fell back to slow raw `./store-api` ceremony.

---

## The Three-Layer Split

### Layer 1 — Reconciled Facts (`facts` command or JSON summary)
- **What Python/code owns:** Exact math, currency/date alignment, joins across messy exports/APIs, and a **compact 1-read summary** (`facts_summary.json` or `./ops facts`) so the agent doesn't burn 10 turns parsing raw CSVs or 800 KB payloads.
- **What code does NOT own:** Fragile `if/elif` business heuristics, calendar cooldown locks, or hardcoded guesses about seasonality and promotions. Surface uncertainty (like attribution lag or stale inventory) as an explicit **fact**, never a silent freeze.

### Layer 2 — Hard Execution Rails (`propose` → `apply` → `read-back` → `undo`)
Every external mutation passes through one deterministic CLI gate that enforces hard invariants **at execution time**, right before touching the live API:

1. **Fresh pre-write state check:** Re-read the live object immediately before mutating. If price, stock, or state drifted since the agent planned its batch, **refuse with structured JSON** (`{"refused": "performance", "facts": {...}}`) — never let a stale batch hit the live store.
2. **Hard mechanical bounds:** Step caps (e.g. max +25% raise, bid floor), protected entity allowlists/denylists, zero-order raise blocks, and idempotency keys (no duplicate writes on retries).
3. **Structured JSON refusals with facts:** When a rail refuses an action, return *why* and the *exact live numbers* so the model immediately adjusts or skips without guessing.
4. **Post-write read-back + reversible `undo`:** Read back the mutated object from the API, log before/after to an append-only JSONL ledger, and support deterministic `undo` (refusing if an outside edit changed the object since).

### Layer 3 — Tiny Exception Prose (≤ 1 Page)
Keep a single short guide (`OPERATOR_GUIDE.md` or `AGENTS.md`) plus per-account exception notes (`CLIENT_RULES.md`, `inbox/`):
- **Include:** Human-only judgment rules, standing client preferences, approval boundaries ("never write without `go`"), and exact CLI usage examples.
- **Delete:** Generic "how to do marketing / coding / copywriting" advice that frontier models already know, and any procedural checklist that Layer 2 already enforces in code.

---

## Starter Template

See **[minimal_rail_template.py](minimal_rail_template.py)** for a clean, zero-dependency Python blueprint implementing `facts`, `propose`, `apply`, `undo`, structured JSON refusals, and append-only receipts.
