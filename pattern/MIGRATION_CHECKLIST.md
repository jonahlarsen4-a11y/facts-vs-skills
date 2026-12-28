# 5-Step Checklist: Migrating Off `SKILL.md` Stacks to Facts + Hard Rails

If your agent workspace has accumulated 5, 10, or 30 `SKILL.md` files, here is the clean 30-minute way to replace them without losing safety:

### Step 1 — Audit every standing rule into 3 buckets
Every standing rule in your workspace should either **name the script/hook/CI check that enforces it**, or explicitly justify why it requires human judgment in prose. A good practical trigger: **the second time a prose rule gets broken, promote it to a hard check instead of adding another paragraph.**

1. **General advice the model already knows** ("write clearly", "check edge cases", "don't hallucinate") → **Delete immediately.** Frontier models already know this; keeping it only burns tokens.
2. **Hard operational invariants** (caps, bounds, protected IDs, stock/margin/lag checks, duplicate-write prevention, required pre-write live reads, read-back verification) → **Move into your write CLI.**
3. **Goals, human judgment & standing exceptions** (priorities, tradeoffs, client preferences, approval boundaries, and a 1-line rule to stop and report on terminal refusals) → **Keep in one tiny ≤ 1-page guide.**

### Step 2 — Build a 1-read `facts` snapshot (with explicit empty keys)
Give the agent one command or compact JSON summary (`./ops facts` or `facts_summary.json`) containing pre-reconciled metrics, exact entity IDs, a `fetched_at` timestamp, and **explicit `null`/`[]` keys for every checked domain** (never omit empty fields — silence reads as "all clear"). Add a contract test that fails if any checked domain key is *missing*.

### Step 3 — Put every hard invariant inside the write CLI (and isolate it properly)
Route mutations through one CLI (`propose` / `apply` / `undo`) that:
- Re-reads live state right before mutating (catches mid-session drift automatically).
- Returns **structured JSON refusals** with `refused` code, `retryable` (`true`/`false`), a plain `next_step` ("adjust bounds" vs. "stop and report"), and the live `facts`.
- Logs **both** append-only before/after receipts (`rail-receipts.jsonl`) for deterministic `undo` **and** append-only refusals (`rail-refusals.jsonl`) so false-refusal bugs surface immediately as a pile of rows under one rule code.
- Enforces real isolation in production: keep raw credentials and rule evaluation behind a **read-only bind mount, separate service `uid`, or server/daemon boundary** (not just `chmod -w` under the same `uid`, which a coding agent can undo).

### Step 4 — Delete the duplicated `SKILL.md` files (do NOT keep them "just in case")
Our benchmark proved that **stacking `SKILL.md` on top of rails is strictly worse than rails alone**: it adds ~50% more tokens for zero accuracy lift and talks agents into bypassing the rail CLI. Once a rule lives in code, delete it from prose.

### Step 5 — Verify with a real replay (and an anti-solver check)
- Test that a naive script piping raw requests through your rail **cannot** pass on its own (proving your AI is still doing real judgment, not hiding behind hardcoded strategy heuristics).
- Test that live mid-session drift triggers real runtime refusals with zero ledger breaches.
