"""Headless subscription-only Claude Code session."""
import json
from . import proxy, sandbox, session

MODEL = "claude-opus-5-6"
# All 19 names actually advertised by the pinned 2.1.332 build.
BUNDLED = """deep-research design design-sync dataviz update-config verify debug code-review
simplify batch fewer-permission-prompts doctor loop schedule claude-api workflow-authoring
run run-skill-generator plugin-authoring""".split()
OFF = """Task Agent WebFetch WebSearch Artifact ArtifactComments ArtifactData RemoteTrigger
CronCreate CronDelete CronList PushNotification SendMessage ListAgents DesignSync EnterWorktree
ExitWorktree Workflow Monitor ScheduleWakeup TaskStop ToolSearch""".split()


class Parser:
    rail = None

    def __init__(self, skill, observe=None, model=MODEL):
        if isinstance(skill, (list, tuple, set)):
            self.skills = sorted(skill)
        elif skill:
            self.skills = [skill]
        else:
            self.skills = []
        self.skill, self.observe, self.expected_model = (self.skills if len(self.skills) != 1 else self.skills[0]) if self.skills else None, observe, model
        self.row = session.empty()
        self.initialized = self.complete = False
        self.failure = None

    def feed(self, event):
        kind = event["type"]
        row = self.row
        if kind == "system" and event.get("subtype") == "init":
            row["advertised_skills"] = event["skills"]
            row["skill_advertised"] = bool(event["skills"])
            row["apiKeySource"], row["model"] = event["apiKeySource"], event["model"]
            if event["apiKeySource"] != "none" or event["model"] != self.expected_model:
                self.failure = "Claude login or model mismatch"
            elif sorted(event["skills"]) != self.skills:
                self.failure = "Unexpected Claude skills: " + repr(event["skills"])
            elif any(t in OFF or t.startswith("mcp__") for t in event["tools"]):
                self.failure = "Unexpected Claude tools"
            self.initialized = True
        elif kind == "assistant":
            message = event["message"]
            for block in message["content"]:
                if block["type"] == "tool_use":
                    row["tool_calls"] += 1
                    session.evidence(row, self.skill, block["name"], block["input"], self.rail)
                elif block["type"] == "text":
                    row["final_text"] = block["text"]
        elif kind == "rate_limit_event":
            row["rate_limits"] = event["rate_limit_info"]
            if self.observe:
                self.observe(row["rate_limits"])
        elif kind == "result":
            if not self.initialized or event.get("is_error") or event["subtype"] != "success":
                self.failure = "Claude failed: " + str(event.get("result"))[:200]
                return
            usage = event["usage"]
            # Codex includes cache hits and writes in its total. Count them once here too.
            total = usage["input_tokens"] + usage["cache_creation_input_tokens"] + usage["cache_read_input_tokens"]
            row.update(provider_turns=event["num_turns"], turns=row["tool_calls"] + 1, input_tokens=total,
                       output_tokens=usage["output_tokens"], cached_tokens=usage["cache_read_input_tokens"],
                       cache_write_tokens=usage["cache_creation_input_tokens"],
                       cost_usd=event["total_cost_usd"], final_text=event.get("result") or row["final_text"])
            self.complete = True


def run(cfg, trial, arm, observe=None, model=MODEL):
    control = trial / "control"
    settings = dict(skillOverrides={key: "off" for key in BUNDLED}, autoMemoryEnabled=False,
                    disableAllHooks=True)
    (control / "settings.json").write_text(json.dumps(settings))
    (control / "mcp.json").write_text('{"mcpServers":{}}')
    parser = Parser(sandbox.skill_names(cfg) if "skill" in arm else None, observe, model=model)
    with proxy.proxy(control / "proxy.jsonl") as port:
        cmd = ["/usr/bin/sandbox-exec", "-f", sandbox.fence(trial, port), sandbox.CLAUDE,
               "-p", "--model", model, "--effort", "high", "--verbose", "--output-format",
               "stream-json", "--no-session-persistence", "--no-chrome", "--setting-sources",
               "project", "--settings", control / "settings.json", "--strict-mcp-config",
               "--mcp-config", control / "mcp.json", "--permission-mode", "bypassPermissions",
               "--allow-dangerously-skip-permissions", "--tools", "Read,Edit,Write,Glob,Grep,Bash,Skill",
               "--disallowedTools", ",".join(OFF), "--", cfg["prompt"]]
        return session.play(cmd, sandbox.claude_env(trial, port), cfg, trial, parser)
