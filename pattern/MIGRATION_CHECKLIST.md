# 5-Step Checklist: Migrating Off `SKILL.md` Stacks to Facts + Hard Rails

If your agent workspace has accumulated 5, 10, or 30 `SKILL.md` files, here is the clean 30-minute way to replace them without losing safety:

### Step 1 — Audit every rule in your current `SKILL.md` files into 3 buckets
1. **General advice the model already knows** ("write clearly", "check edge cases", "don't hallucinate") → **Delete immediately.** Frontier models already know this; keeping it only burns tokens.
2. **Hard operational invariants** (caps, bounds, protected IDs, stock/margin/lag checks, duplicate-write prevention, required pre-write live reads, read-back verification) → **Move into your write CLI.**
3. **Human judgment & standing exceptions** (client preferences, approval boundaries, seasonal overrides, tone) → **Keep in one tiny ≤ 1-page guide.**

### Step 2 — Build a 1-read `facts` snapshot
Give the agent one command or compact JSON summary (`./ops facts` or `facts_summary.json`) containing pre-reconciled metrics and exact entity IDs. Stop letting the agent burn 10 turns hunting through raw exports or doing fragile mental math.

### Step 3 — Put every hard invariant inside the write CLI (non-bypassable)
Route mutations through one CLI (`propose` / `apply` / `undo`) that:
- Re-reads live state right before mutating (catches mid-session drift automatically).
- Returns **structured JSON refusals with the live facts** (`{"refused":"...", "facts":{...}}`) so the agent adjusts in 1 turn instead of guessing.
- Logs append-only before/after receipts for deterministic `undo`.

### Step 4 — Delete the duplicated `SKILL.md` files (do NOT keep them "just in case")
Our benchmark proved that **stacking `SKILL.md` on top of rails is strictly worse than rails alone**: it adds ~50% more tokens for zero accuracy lift and talks agents into bypassing the rail CLI. Once a rule lives in code, delete it from prose.

### Step 5 — Verify with a real replay (and an anti-solver check)
- Test that a naive script piping raw requests through your rail **cannot** pass on its own (proving your AI is still doing real judgment, not hiding behind hardcoded strategy heuristics).
- Test that live mid-session drift triggers real runtime refusals with zero ledger breaches.
