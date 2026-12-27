"""One admission gate per provider. A stopped gate stays closed for the run."""
import datetime
import json
from pathlib import Path
import threading
from .codex_runner import read_codex_quota


def claude_usage(info):
    windows = info.get("unifiedWindows") or {}
    def percent(key):
        value = (windows.get(key) or {}).get("utilization")
        return round(100 * value, 6) if value is not None else None
    return dict(weekly=percent("seven_day"), short=percent("five_hour"),
                exhausted=info.get("status") == "rejected" or info.get("isUsingOverage", False)
                or any(w.get("status") == "rejected" for w in windows.values() if w))


def cached_claude():
    # The local usage panel stores percentages, unlike stream-json's fractional utilization.
    path = Path.home() / ".claude.json"
    if not path.exists():
        return {}
    cached = json.loads(path.read_text()).get("cachedUsageUtilization") or {}
    data = cached.get("utilization") or {}
    values = {}
    for key, name in (("weekly", "seven_day"), ("short", "five_hour")):
        window = data.get(name) or {}
        reset = window.get("resets_at")
        if reset and datetime.datetime.fromisoformat(reset.replace("Z", "+00:00")) <= datetime.datetime.now(datetime.timezone.utc):
            continue
        values[key] = window.get("utilization")
    return values


class Gate:
    def __init__(self, agent, stop_at=75):
        self.agent, self.stop_at = agent, stop_at
        self.lock = threading.Condition()
        self.limits, self.reason = {}, None
        self.waiting_for_first = False
        self.observed = False
        if agent.startswith("claude"):
            self._update(cached_claude())

    def _update(self, limits):
        self.limits.update({k: v for k, v in limits.items() if v is not None})
        if self.limits.get("weekly", 0) >= self.stop_at:
            self.reason = "weekly threshold reached"
        if self.limits.get("short", 0) >= 100 or self.limits.get("exhausted"):
            self.reason = "quota window exhausted"

    def admit(self):
        with self.lock:
            self.lock.wait_for(lambda: not self.waiting_for_first or self.reason)
            if self.reason:
                return None
            if self.agent == "codex":
                try:
                    self._update(read_codex_quota())
                except Exception as exc:
                    self.reason = "quota read failed: " + str(exc)
            elif not self.observed:
                self.waiting_for_first = True
            return None if self.reason else dict(self.limits)

    def observe(self, info):
        with self.lock:
            usage = claude_usage(info)
            self._update(usage)
            if usage["weekly"] is not None:
                self.observed = True
                self.waiting_for_first = False
            self.lock.notify_all()

    def finish(self):
        with self.lock:
            if self.waiting_for_first:
                self.reason = self.reason or "Claude did not report weekly utilization"
                self.waiting_for_first = False
                self.lock.notify_all()
