# Draft GitHub Issue for `t3dotgg/tstack` (Do NOT submit without explicit review)

> **Why an Issue instead of an unsolicited PR:** Both Opus 5.6 and Astra 6.3 reviewed our 72-trial `tstack` benchmark. `t3dotgg/tstack` has GitHub Discussions disabled, and opening a concise, respectful Issue first lets Theo/maintainers say whether they actually want a small companion script alongside `pr-wait` (and clarifies the `WIP:`-on-rebase question) before sending any code.

---

**Title:** `full-stop` edge case on post-fix rebases + idea for a `pr-wait`-style pre-push check script

**Body:**

Thanks for open-sourcing `tstack` — `babysit-pr/scripts/pr-wait` is a great example of putting flaky polling logic into real code instead of prose.

We recently ran 8 of the single-agent skills (`file-pr`, `leaving-pr-comments`, `babysit-pr` + `pr-wait`, `full-stop`, `full-send`, `modernize`, `catch-up`, `takeover`) verbatim through a 72-trial mock-GitHub benchmark across Claude Opus 4.8, Claude Opus 5.6, and Codex Astra 6.3, and hit two concrete edge cases worth sharing:

1. **Ambiguity in `full-stop` when `main` moves *after* `WIP:` is lifted:**
   - In all 3 Opus 5.6 runs, the agent followed `full-stop` cleanly on maintainer pushback: disabled auto-merge, converted to draft + `WIP:`, fixed the bug, replied, and marked the PR ready.
   - Then `main` moved (another PR merged), so the agent rebased the `full-stop` branch onto `main` and force-pushed without re-entering `WIP:` draft.
   - Question: is a plain post-resolution rebase supposed to stay ready, or should `full-stop` re-enter `WIP:`? Clarifying one line in `full-stop/SKILL.md` would remove that ambiguity.

2. **Older models missing maintainer comments before pushing (and a tiny helper idea):**
   - On Opus 4.8, `pr-wait` worked cleanly, but in 2 of 3 runs the model inspected review status without reading a general PR comment from the maintainer, pushed without entering `WIP:` draft, and left the bug unfixed.
   - When we gave the same models a small Python CLI that checked live auto-merge / queue / maintainer-pushback / behind-main state right before `push` and `merge` (similar in spirit to `pr-wait`), it caught 4 unsafe writes live (2 behind-main merges, 2 unprotected pushes) and brought Opus 4.8 from `0/3` to `3/3` while cutting tokens ~20% across models.

Would you be interested in a small, additive, stdlib-only pre-push / pre-merge check script alongside `pr-wait` (or a tiny clarification in `full-stop/SKILL.md`)? Happy to put together a clean, minimal PR if that fits where you want `tstack` to go.

*(Full benchmark harness, both strict and rebase-allowed numbers, and caveats if helpful: https://github.com/jonahlarsen4-a11y/facts-vs-skills)*
