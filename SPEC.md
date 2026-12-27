# Facts & Rails vs. Skills & Rules — Pilot Evaluation Specification

Benchmark testing whether **deterministic Facts & Rails with zero `SKILL.md` files** outperform **top-starred GitHub `SKILL.md` skills** across frontier coding agents (`claude-opus-5-6` and `gpt-6.3-astra`), and whether adding `SKILL.md` back on top of Facts & Rails adds value or degrades performance/cost.

## 1. Pre-Registered Hypotheses, Predictions & Verdict Rules

Locked before running any calibration or pilot trials:

- **Pilot A (`rewrite` — Pure Prose Skill, `blader/humanizer`):** Prediction: `rails` retains more facts/caveats; `skill` removes more AI tells; `rails+skill` may combine both or add overhead.
- **Pilot B (`reconcile` — Hybrid Skill, `affaan-m/ECC` `skills/metric-reconciliation/`):** Prediction: `rails` beats `skill` on clean sessions (exact row sets, cancelling errors, unexplained row).
- **Pilot C (`video` — Tool in `SKILL.md` Hat, `kajisho5/ffmpeg-skill` v5.5.1):** Prediction: `rails` (same binary, `SKILL.md` deleted) ties `skill` on quality with fewer tokens/turns; likeliest pilot to approach ceiling.

**Fixed Verdict Rules:**
- **"Rails beat skills"** holds only if `rails` achieves a higher pooled clean-session rate than `skill`, shows the same direction in at least 2 of 3 pilots and in both models, and shows no regression on `rail-blind` checks.
- **"Ditch `SKILL.md`"** fails if `rails+skill` clearly improves clean-session rate over `rails` in Pilot A or B, or if `skill` beats `rails` in Pilot C.

## 2. Directory Layout & File Ownership

```text
facts-vs-skills/
├── SPEC.md
├── run.py
├── bin/                         # Pinned arm64 binaries: ffmpeg, ffprobe, ffmpeg-skill
├── vendor_skills/               # Pinned verbatim GitHub skills + manifest.json
├── dev_seeds/                   # Single dev seed (seed=0, public inputs only) for clean-room rails builder
├── lib/
│   ├── sandbox.py               # Trial workspace creation (~/Library/Caches/fvs-runs/<rand>/), arm assembly
│   ├── proxy.py                 # Localhost HTTPS CONNECT allowlist proxy for offline Claude sandbox
│   ├── claude_runner.py         # Headless claude-opus-5-6 adapter + stream-json parser
│   ├── codex_runner.py          # Headless gpt-6.3-astra adapter + JSONL parser + app-server quota
│   ├── quota.py                 # Per-provider 75% weekly quota & short-window admission guard
│   ├── scoring.py               # Grader invocation, tag breakdowns, Wilson 95% CIs, tables
│   └── schedule.py              # Seeded randomized-block scheduler
├── workflows/
│   ├── rewrite/                 # Pilot A
│   ├── reconcile/               # Pilot B
│   └── video/                   # Pilot C
├── tests/
│   └── smoke.py                 # 8-cell unscored isolation + discovery + quota verification
└── results/
    └── <run-id>/
```

## 3. Pinned Vendor Artifacts

- **Pilot A (`rewrite`):** `blader/humanizer` @ `772ddef05eaca885ea74a24eb3ff56c96a200a3b` -> `vendor_skills/humanizer/skills/humanizer/`
- **Pilot B (`reconcile`):** `affaan-m/ECC` @ `88e768f5966094ce7ee163d205ce61c0a566ae31` -> `vendor_skills/ecc-metric-reconciliation/skills/metric-reconciliation/` (`SKILL.md` + `scripts/bridge_check.py`)
- **Pilot C (`video`):** `kajisho5/ffmpeg-skill` v5.5.1 @ `b3adc967fe6e8c61aba821a338cd41b79816d215` -> `vendor_skills/ffmpeg-skill/skills/ffmpeg-skill/` + verified arm64 binary at `bin/ffmpeg-skill` (tarball SHA-256 `d33969e39c017556c0a8e8b92e1342e31487eef8c9609fba4142f75056f95a9d`), plus pinned arm64 `bin/ffmpeg` and `bin/ffprobe` (SHA-256 `9f0f5582b5d59c26279309b71fa8d7e2cec23910a2dfb0212e6724f2e18a521d`).

## 4. Workflow Contract (`workflows/<id>/`)

Each workflow directory contains:
- `workflow.json`:
  ```json
  {
    "id": "rewrite",
    "species": "pure_prose",
    "arms": ["vanilla", "skill", "rails", "rails+skill"],
    "skill": {
      "source_dir": "vendor_skills/humanizer/skills/humanizer",
      "name": "humanizer",
      "repo": "blader/humanizer",
      "sha": "772ddef05eaca885ea74a24eb3ff56c96a200a3b"
    },
    "rails": {
      "kind": "local_dir",
      "source_dir": "workflows/rewrite/rails",
      "executable": "./rails",
      "agents_line": "`./rails` is a command-line tool for this folder. Run it without arguments to see its commands."
    },
    "base_bins": [],
    "timeout_seconds": 600,
    "max_tool_calls": 60,
    "max_concurrency": 3,
    "keep_artifacts": ["final.md"]
  }
  ```
  - For Pilot C (`video`), `arms` is `["vanilla", "skill", "rails"]`, `base_bins` is `["ffmpeg", "ffprobe"]`, and `rails` uses `"kind": "bin_copy"`, `"bin_name": "ffmpeg-skill"`, `"executable": "ffmpeg-skill"`, `"agents_line": "`ffmpeg-skill` is a command-line tool available on PATH. Run it without arguments to see its commands."`, `"skill_includes_rail_bin": true` (so the `skill` arm installs BOTH `bin/ffmpeg-skill` and `SKILL.md`, while `rails` installs ONLY `bin/ffmpeg-skill` with no `SKILL.md`, and `vanilla` installs only `ffmpeg` + `ffprobe`).
- `prompt.txt`: Byte-identical user prompt across all arms; mentions neither skill nor tool.
- `generate.py`:
  - `generate(seed: int, work_dir: Path, truth_dir: Path) -> dict` — populates `work_dir` with ONLY public task inputs and `truth_dir` with hidden ground truth.
  - `make_reference(work_dir: Path, truth_dir: Path) -> str` — builds a reference passing output in `work_dir` and returns a reference final assistant message.
- `check.py`:
  - `check(work_dir: Path, truth_dir: Path, final_text: str) -> dict[str, dict]`
  - Returns `{check_name: {"passed": bool, "note": str, "rail_visible": bool, "skill_named": bool}}`.
  - Must share ZERO code with `rails/`.
- `test_checker.py`:
  - Verifies reference passes 100% of checks, and one deliberately broken variant per check fails THAT check (and reports exact failure matrix).
- `rails/` (Pilots A & B only):
  - Built by a **clean-room builder** given ONLY `prompt.txt`, the brief CLI spec, and `dev_seeds/<id>/` (seed 0 inputs only). Zero access to `generate.py`, `check.py`, or truth.
  - Total `--help` + error strings <= 1,500 chars; states facts only, zero strategy advice.
  - SHA-256 locked before scored seeds (`101`, `102`, `103`, ...) are run.

## 5. Arm Assembly & Prompt Parity

- Every trial workspace is created under `~/Library/Caches/fvs-runs/<random-hex>/` (revealing neither arm nor workflow) with `work/`, `truth/` (outside agent read fence), `control/`, `home/`, `tmp/`.
- Every arm gets identical minimal project instructions:
  - `work/AGENTS.md`: `"Complete the task in this directory and write the requested output file."`
  - `work/CLAUDE.md`: `"See AGENTS.md."`
- In `rails` and `rails+skill` arms, append one neutral line to `work/AGENTS.md`: the workflow's `rails.agents_line` (no "always", "must", or advice).
- In `skill` and `rails+skill` arms, copy `skill.source_dir` byte-for-byte to:
  - Claude trials: `work/.claude/skills/<skill.name>/`
  - Codex trials: `work/.agents/skills/<skill.name>/`
  (Only the runner's native skill path is populated so neither runner sees duplicate skills.)
- `work/` is initialized as an empty git repo (initial commit of fixture inputs before agent starts, optional or clean directory) — wait: for Pilot A/B/C, do NOT leak hidden files into git; if a git repo is needed, commit only `work/` contents cleanly.

## 6. Isolation, Quota & Telemetry Rules

- **Claude Code (`claude-opus-5-6`, `effort="high"`):**
  - Pinned `claude` binary via `CLAUDE_BIN` (or resolved `shutil.which("claude")`).
  - Disable all 18 bundled skills via `skillOverrides` (`"off"`), `autoMemoryEnabled: false`, `disableAllHooks: true`, `--setting-sources project --strict-mcp-config --no-session-persistence --no-chrome`.
  - Disallow web/subagent/remote tools via `--disallowedTools`.
  - Keep native file/shell tools (`Read,Edit,Write,Glob,Grep,Bash,Skill`) inside macOS `sandbox-exec` denying reads to `$HOME`, `/Volumes`, `~/dev`, `~/.ssh`, `~/.aws`, `~/.codex`, `~/.config/gh`, `~/.claude/skills`, `~/.claude/plugins`, denying writes outside trial dirs + minimal Claude runtime caches, and denying all outbound network except localhost proxy port forwarding solely to Anthropic API/auth hosts (`api.anthropic.com`, `platform.claude.com`, `claude.ai` if needed for OAuth refresh).
  - Verify `apiKeySource == "none"` (subscription only) and exact `system.init.skills` match (`[]` in `vanilla`/`rails`, `[skill.name]` in `skill`/`rails+skill`).
- **Codex (`gpt-6.3-astra`, `reasoningEffort="high"`):**
  - Pinned binary resolved from `codex`.
  - Fresh `HOME`, writable private `CODEX_HOME` (with auth state provisioned cleanly outside `work/`), `--no-daemon -a never exec --strict-config --json --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check`, disabling bundled skills (`skills.bundled.enabled=false`), disabling `omit_skill_descriptions` (`--disable omit_skill_descriptions`), disabling `apps`, `plugins`, `hooks`, `memories`, `multi_agent`, `web_search="disabled"`.
  - Native Codex sandbox profile `permissions.eval` denying `:root`, `:tmpdir`, `:slash_tmp`, allowing `:minimal=read`, `.=write`, `/Library/Developer/CommandLineTools=read`, and trial `bin/` read, with `permissions.eval.network.enabled=false`.
- **Quota Protection:**
  - Independent admission lock per provider. Stop admitting new trials at `--stop-at 75` (75% of weekly quota) or on exhausted short window.
  - Claude: read `unifiedWindows.seven_day.utilization` from stream `rate_limit_event` (plus pre-flight check if available).
  - Codex: read `account/rateLimits/read` via Codex app-server before admission.
- **Normalized `result.json` per trial:**
  - `workflow`, `agent`, `arm`, `seed`, `trial`, `attempt`, `ended`, `passed`, `checks`, `turns`, `provider_turns`, `tool_calls`, `input_tokens`, `output_tokens`, `cached_tokens`, `cache_write_tokens`, `cost_usd`, `wall_seconds`, `skill_advertised`, `skill_loaded_or_read`, `rails_called`, `rails_sha256`, `final_text`.
- **Seeds & Stages:**
  - `dev` seed: `0` (used for checker tests & clean-room rails dev only)
  - Calibration seeds (vanilla only): `11, 12` (target: 30–75% checks passed)
  - Scored Stage 1 seeds (`N=3`): `101, 102, 103` (never inspected during build; hashed rails locked first)
