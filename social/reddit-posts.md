# Reddit Post Drafts (Plain English — 210 Trials)

---

## Post 1 — `r/ClaudeAI`

**Title:** I expected execution rails to crush `SKILL.md` files. After 210 trials across Opus 4.8, Opus 5.6, and Codex, accuracy was a tie — and rails used 30% fewer tokens.

**Body:**

I run AI agents on real accounts every day, and for months my reflex whenever an agent made a mistake was to add another `SKILL.md` file or another paragraph of instructions. Eventually I wanted to know if those files were actually helping — or if replacing them with tiny CLI tools that return live facts and refuse bad writes ("Facts + Hard Rails") works better.

So I built a sandboxed test harness and ran **210 locked trials (0 void)** across **Claude Opus 4.8**, **Claude Opus 5.6**, and **Codex GPT-6.3 Astra** on 6 workflows:
- **Stage 1 (66 trials):** Public GitHub skills (writing cleanup, metric reconciliation, video editing)
- **Stage 2 (72 trials):** A live-changing e-commerce ops store where competitor repricers change prices mid-batch
- **Stage 3 (72 trials):** **8 of 10** real single-agent coding skills from `t3dotgg/tstack` (`file-pr`, `babysit-pr` + `pr-wait`, `full-stop`, `full-send`, `leaving-pr-comments`, `modernize`, `catch-up`, `takeover`) on real local Git repos + a stateful mock `gh` CLI

### What held up
- **30% fewer input tokens and 13% less time** across all 210 trials compared to `SKILL.md` files (with a statistical tie on accuracy: **38/54** rails vs. **34/54** skills, *p* = 0.45; both beat no-skill **25/54**, *p* = 0.0023).
- **On Opus 5.6 live store ops:** no-skill went **0/6**, an 81-line custom `SKILL.md` went **6/6** ($0.99, 1.33M tokens), and a zero-`SKILL.md` rail CLI went **6/6** ($0.77, 809k tokens — **39% fewer tokens and 22% cheaper**, literally cheaper than no-skill at $0.78).
- **Every Stage 2 session that actually wrote through the rail passed (16/16)**, with 10 real live policy refusals caught and recovered.
- **On `t3dotgg/tstack` PR lifecycle (Opus 4.8):** `0/3` ($3.06, 582s) with verbatim `tstack` → **3/3** ($2.60, 497s, −19% tokens) with clean-room `./pr-rail` (zero `SKILL.md`). Across all 3 models, `./pr-rail` caught 4 real unsafe writes live (2 stale behind-main merges, 2 unprotected pushes).
- **Stacking `SKILL.md` on top of rails backfired:** On Stage 2, adding `SKILL.md` on top of `./ops` pulled agents *off* the rail (`12/18 → 4/18` rail write adoption) and inflated Opus 5.6 tokens **+97%** and cost **+45%**.

### What humbled me (where rails did NOT win)
1. **The backdoor trap on Opus 4.8:** In Stage 2, `skill` beat `rails` on Opus 4.8 (**5/6 vs. 1/6**). Why? We left the raw store API right next to `./ops`, and Opus 4.8 walked around `./ops` to call the raw API in **5 of 6 runs** — failing all 5. On the **1 run** where it actually used `./ops`, it passed (the *only* arm to pass that seed). **Lesson: if the agent still has raw credentials, a rail is just a suggestion.**
2. **A strict grader artifact on `tstack`:** Under our locked grader, `./pr-rail` beat verbatim `tstack` **9/9 to 3/9** (*p* = 0.03125). When we audited the transcripts, Opus 5.6 *had* followed `full-stop`'s `WIP:` draft rule before pushing its fix — the failing push was a *later rebase* after `main` moved. `full-stop` doesn't say whether a plain rebase requires `WIP:` again. If you allow that rebase, `tstack` moves to **7/9** (`3/3` Opus 5.6, `1/3` Opus 4.8; *p* = 0.5), while rails stay faster (−24%) and cheaper on tokens (−22%). We publish both numbers side-by-side.
3. **Our own Git rail forgot PR `reviews`:** On `tstack_git_maintenance`, `tstack` scored **6/9** vs. `./git-rail` **5/9** (though `./git-rail` still hit **100% / 63/63** on every mechanical check and cut tokens 36–39% on Opus 5.6 and Astra). Our clean-room `./git-rail` queried PR `comments` without formal `reviews` — and across all 36 trials, **23/23** runs that saw the later review passed while **0/13** that missed it passed.

### Practical takeaway (works for any workflow — deploys, Stripe, GitHub, SQL, CRM)
Put hard rules in the write tool, remove direct access to the raw API, make sure your Facts command returns complete live state, and keep **one short page of plain English** strictly for judgment calls.

### Caveats
3–6 seeds per cell, simulated offline backends, and our rails were built specifically for each task while `tstack` is general-purpose.

All code, clean-room rail templates, the interactive slide deck, and all 210 trial summaries are MIT open source here:  
**https://github.com/jonahlarsen4-a11y/facts-vs-skills**

Curious what others are seeing on Opus 5.6 / 4.8 — have you been deleting `SKILL.md` files too, or are there workflows where prose skills still beat code rails for you?

---

## Post 2 — `r/codex` (and adaptable for `r/LocalLLaMA`)

**Title:** 210 sandboxed agent trials: `SKILL.md` files vs. CLI tools that enforce rules in code (harness, data, and template included)

**Body:**

We benchmarked whether `SKILL.md` packs actually help frontier coding agents — or whether replacing them with deterministic **Facts + Hard Rails** CLIs saves tokens and time without losing reliability.

**Setup:** 210 locked, 0-void trials across **Codex GPT-6.3 Astra**, **Claude Opus 5.6**, and **Claude Opus 4.8** across 6 workflows (Stage 1 public GitHub skills, Stage 2 stateful live-changing store ops, and Stage 3 testing **8 of 10** real single-agent skills from `t3dotgg/tstack` on real local Git repos + stateful mock `gh` CLI).

### Codex GPT-6.3 Astra highlights
Astra was already remarkably strong without skills (often hitting 100% accuracy bare), which made the **token and latency cost of `SKILL.md`** jump off the page:

| Workflow (Codex GPT-6.3 Astra) | Arm | Clean Pass | Input Tokens | Wall Sec |
|---|---|---:|---:|---:|
| **Stage 2: Live Store Ops** (6 seeds) | `vanilla` | 6/6 | 639k | 138s |
| | `skill` *(81-line custom)* | 6/6 | 946k | 181s |
| | **`rails` *(0 `SKILL.md`)*** | **6/6** | **720k (−24% vs skill)** | **142s (−22%)** |
| | `rails+skill` *(stacked)* | 6/6 | 1,106k (+54% vs rails) | 179s |
| **Stage 3A: `tstack` PR Lifecycle** (3 seeds) | `vanilla` | 3/3 | 585k | 153s |
| | `skill` *(verbatim `tstack`)* | 3/3 | 1,040k | 229s |
| | **`rails` *(0 `SKILL.md`)*** | **3/3** | **617k (−41% vs skill)** | **136s (−41%)** |
| | `rails+skill` *(stacked)* | 3/3 | 841k (+36% vs rails) | 188s |
| **Stage 3B: `tstack` Git Maint.** (3 seeds) | `vanilla` | 3/3 | 564k | 153s |
| | `skill` *(verbatim `tstack`)* | 3/3 | 821k | 179s |
| | **`rails` *(0 `SKILL.md`)*** | 2/3* | **498k (−39% vs skill)** | **140s (−22%)** |
| | `rails+skill` *(stacked)* | 3/3 | 731k (+47% vs rails) | 180s |

*\*On that 1 Stage 3B miss (seed 803), our clean-room `./git-rail` fetched PR `comments` without formal `reviews`; across all 36 Git maintenance trials, 23/23 that saw the later formal review passed and 0/13 that missed it passed.*

### Across all 3 models (210 trials)
- **Overall:** Rails matched skills on accuracy (**38/54 vs. 34/54**, *p* = 0.45; both beat vanilla **25/54**, *p* = 0.0023) while cutting input tokens **−30%** and wall time **−13%**.
- **The backdoor lesson (Opus 4.8):** On Stage 2, leaving raw `./store-api` next to `./ops` let Opus 4.8 bypass `./ops` 5/6 times and fail all 5 — whereas **16/16** runs across all models that wrote through `./ops` passed. On Stage 3 PR lifecycle, Opus 4.8 used `./pr-rail` and jumped from **0/3 ($3.06)** with `tstack` to **3/3 ($2.60)** with zero `SKILL.md`.
- **Two honest caveats:** (1) On `tstack_pr_lifecycle`, our locked strict grader penalized post-resolution rebases (`9/9` vs `3/9`, *p* = 0.03125); allowing those rebases narrows it to `9/9` vs `7/9` (*p* = 0.5) while keeping the token/time savings. (2) Our rails were task-specific while `tstack` is general-purpose.

*(Note for `r/LocalLLaMA`: We did not test open-weight local models yet — the MIT harness in `run.py` / `lib/` is ready to extend if anyone wants to benchmark Qwen/Llama/DeepSeek on the exact same locked seeds!)*

**Full repo, checkers, starter rail template, and all 210 trial summaries:**  
https://github.com/jonahlarsen4-a11y/facts-vs-skills
