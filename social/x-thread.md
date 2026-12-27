# X (Twitter) Thread Draft — Facts + Hard Execution Rails vs. `SKILL.md`

*(Attach the high-res PNGs from `data/charts/` as indicated below. All numbers come directly from the 144 locked, audited trials in this repo.)*

---

### Post 1 (Hook) — *Attach `data/charts/stage2-rails-vs-skills.png`*
Everyone in AI coding right now is installing 30+ `SKILL.md` packs to make Claude and Codex smarter.

We ran **144 locked, sandboxed trials** testing `SKILL.md` vs. deterministic write-path **Facts + Hard Execution Rails** across Claude Opus 5.6 and Codex GPT-6.3 Astra.

The biggest surprise wasn't just that rails beat skills on cost and speed.

**Stacking `SKILL.md` ON TOP of rails actually made agents worse — +55% more tokens, +20% higher cost, and in 9 of 12 runs the skill talked the AI into BYPASSING the safety rails.** 🧵👇

---

### Post 2 (Stage 1: Popular GitHub Skills)
First, we tested top-starred public GitHub `SKILL.md` packs across 3 species (pure prose, hybrid, tool-in-a-hat) — 78 trials, 0 void runs:
• `blader/humanizer` (84k★)
• `affaan-m/ECC`
• `kajisho5/ffmpeg-skill` (18k★)

Result on frontier models:
• **0 pp** real accuracy lift over bare vanilla Opus 5.6 / Astra 6.3
• **+71k–89k extra input tokens** (+24% Claude cost, +15s Codex time)

On writing tasks alone, `humanizer` raised Claude's cost **+72%** for identical 6/6 output quality.

---

### Post 3 (Stage 2: Where Frontier Models Actually Break)
Static tasks hit ceiling fast, so we built a **stateful, live-changing commerce operations benchmark** (`commerce_ops`):
• 4 waves of live store requests
• Competitor repricer drops SKU prices *mid-batch* between writes (silently invalidating pending bid raises)
• Coupled rollbacks + hidden human `inbox/` judgment notes that code rails can't see

On this benchmark, **bare Claude Opus 5.6 failed 6/6 runs.**
It batched writes cleanly and fired an illegal bid raise into the live store after a mid-batch price drop.

---

### Post 4 (Mechanism: Prose Tiptoeing vs. Mechanical Write Rails)
We compared 4 arms (48 scored trials, 0 void, SHA-256 locked, dual-model audited):
1. `vanilla`
2. `skill` (a tight, custom-written 81-line `SKILL.md`)
3. `rails` (clean-room `./ops` write-path CLI, **ZERO `SKILL.md`**)
4. `rails+skill` (both stacked)

Honest result: **both `skill` and `rails` fixed Claude to 6/6 (100%, p = 0.03125).**

The difference was *how*:
• `SKILL.md` only stayed safe by forcing slow one-write-at-a-time ceremony (+548k tokens, +41s)
• `./ops` rails let Claude fly at full speed and **mechanically blocked 23 bad writes at execution time** before they touched the ledger

Rails vs. custom `SKILL.md`:
• **−31% input tokens** (−413k on Claude; −22% on Codex)
• **−42% tool calls**
• **−19% wall time** (−21% on Codex)
• **−11.5% dollar cost**

---

### Post 5 (The Smoking Gun: Stacking Tax) — *Attach `data/charts/stacking-tax-bypass.png`*
Here's the part that surprised us most.

Most teams think: *"I'll keep my safety CLI AND keep a detailed `SKILL.md` so the agent is doubly safe."*

In `rails+skill` vs. `rails` alone:
• **+55% input tokens** (+502k Claude / +47% +361k Codex)
• **+20% higher cost**
• **+18% slower**
• **0 pp accuracy gain**
• **9 of 12 runs bypassed `./ops` entirely** because `SKILL.md` nudged the agent into raw API checks instead of trusting the rail!

Duplicating code invariants in prose doesn't add safety. It adds friction and bypasses.

---

### Post 6 (The New Architecture Rule) — *Attach `data/charts/architecture-matrix.png`*
What we actually changed in production after seeing this data (we just ripped all 9 `SKILL.md` files out of our production kits):

1. **Code owns Facts & Hard Rails:** pre-reconciled 1-read facts + non-bypassable write-path checks (fresh live drift check, step bounds, idempotency receipts, read-back, `undo`).
2. **Prose owns ONLY Judgment & Exceptions (≤ 1 page):** standing client rules, approval gates, and CLI schemas — zero duplicated checklists.
3. **Kill generic skill packs & stacked procedural `SKILL.md` wrappers.**

---

### Post 7 (Open Source & Caveats)
We open-sourced the entire benchmark, locked SHA-256 specs, audited data, minimal Python rail starter template, and full caveats (including where accuracy tied and where Codex cleared vanilla):

🔗 `[INSERT GITHUB REPO URL]`

Read the caveats in the README first — we only care about what holds up under real live state, not hype. If you're running agents on live operational data, stop stacking `SKILL.md` files and put the invariants inside your write path.
