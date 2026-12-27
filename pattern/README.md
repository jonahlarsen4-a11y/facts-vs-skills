# The "Facts + Hard Execution Rails" Pattern

**How to make AI agents safer, faster, and cheaper — in any domain — by deleting procedural `SKILL.md` files and putting your rules in code.**

---

## The Simple Idea (Plain English)

Most people try to make AI agents reliable by writing bigger and bigger markdown manuals (`SKILL.md`, huge `CLAUDE.md` files, 20-step checklists) and hoping the model obeys every step.

That has three hidden problems:
1. **You pay a token & speed tax on every run** just loading and re-reading instructions the model already knows.
2. **When live data changes mid-run**, prose can only keep the model safe by making it tiptoe slowly one tiny check at a time.
3. **Worst of all:** if you *already* have safe CLI tools and you stack a `SKILL.md` on top of them, the prose often talks the agent into **skipping your safe CLI** and doing slow raw API calls instead.

**The fix is simple — split every agent workflow into 3 clean layers:**

| Layer | Who owns it | What goes here |
|---|---|---|
| **1. Facts** | Deterministic code | Pre-reconciled numbers/state in **one compact read** (`./ops facts` or `facts_summary.json`). Zero raw CSV hunting or math guessing. |
| **2. Hard Rails** | Deterministic code | One write CLI (`./ops apply`, `./ops undo`) that **re-checks live state right before touching the real system**, refuses bad writes with structured JSON + live facts, logs receipts, and supports deterministic `undo`. |
| **3. Tiny Prose (≤ 1 page)** | Human + Agent | **Only** what code can't know: human judgment principles, standing exceptions ("don't touch VIP accounts this week"), approval rules, and CLI usage. **Never repeat rules code already enforces.** |

---

## How Anyone Can Adapt This (4 Everyday Examples)

This isn't an e-commerce-only trick. It works anywhere an agent touches **live, changing state**:

### 1. Production Deploys & Database Migrations
- **Old `SKILL.md` way:** 200 lines telling Claude "before running a migration, check replication lag, check lock timeouts, check active deploys, check if it's Friday afternoon..."
- **Facts + Rails way:**
  - `./deploy facts` prints live lag, active locks, recent deploys, and freeze windows in 1 JSON call.
  - `./deploy run --migration 042` re-checks lag + locks *at execution time* and returns `{"refused":"replica_lag_high","facts":{"lag_sec":18.4,"max_sec":5.0}}` if traffic spiked while the agent was planning.
  - **Tiny prose (5 lines):** When to ask a human before bypassing a freeze window.

### 2. Billing, Refunds & Financial Ops (Stripe / Ledger)
- **Old `SKILL.md` way:** Long refund policy markdown telling the agent to check charge status, dispute flags, refund window, and daily refund cap before every API call.
- **Facts + Rails way:**
  - `./billing facts --customer cus_123` returns order history, charge status, dispute state, and lifetime refunds in 1 call.
  - `./billing refund ch_456 --amount 49.00` re-checks live dispute/chargeback state and daily caps right before hitting Stripe, writes an append-only receipt, and refuses duplicate retries automatically.
  - **Tiny prose (5 lines):** Tone for customer replies and when to offer store credit instead of a refund.

### 3. E-Commerce & Ad Spend Management
- **Old `SKILL.md` way:** Multi-file PPC/inventory/pricing skill packs + calendar cooldown rules.
- **Facts + Rails way:**
  - `./ops facts` returns pre-reconciled P&L, stock cover, break-even ACOS, and live bids in 1 read.
  - `./ops update-campaign` re-checks live price/stock/break-even right before writing so a mid-session repricer drop or stockout mechanically blocks an illegal bid raise (`{"refused":"performance","facts":{...}}`).
  - **Tiny prose (1 page):** Brand strategy goals, seasonal judgment, and standing client rules.

### 4. Support Tickets & CRM Mutations
- **Old `SKILL.md` way:** Huge support playbook trying to stop agents from accidentally closing escalated tickets or emailing churn-risk accounts.
- **Facts + Rails way:**
  - `./crm facts --ticket 8841` surfaces live account tier, open escalations, and last reply timestamp.
  - `./crm close 8841` re-checks whether the customer replied in the last 5 minutes or an escalation tag was added, refusing with `{"refused":"new_customer_reply","facts":{...}}` if state changed mid-draft.
  - **Tiny prose (5 lines):** Brand voice and escalation judgment calls.

---

## Try the Zero-Dependency Starter Template

Copy **[minimal_rail_template.py](minimal_rail_template.py)** and swap `_load_state()` / `_save_state()` for your real API:

```bash
python3 pattern/minimal_rail_template.py facts
python3 pattern/minimal_rail_template.py apply camp-101 --bid 1.15 --reason "Strong conversion" --dry-run
python3 pattern/minimal_rail_template.py apply camp-101 --bid 2.50 --reason "Too high"
# -> {"ok":false,"refused":"raise_cap_exceeded","facts":{"before":1.0,"after":2.5,"max_after":1.25}}
```

See **[MIGRATION_CHECKLIST.md](MIGRATION_CHECKLIST.md)** for the 5-step checklist to strip redundant `SKILL.md` files out of your existing agent setup.
