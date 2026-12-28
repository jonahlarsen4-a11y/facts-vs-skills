#!/usr/bin/env python3
"""Minimal starter template for the 'Facts + Hard Execution Rails' pattern.

Principles demonstrated:
1. `facts` returns pre-reconciled live state in one compact JSON call, with a
   `fetched_at` UTC timestamp and explicit keys for every checked domain (never
   omitting empty fields so silence is never misread as "all clear").
2. `apply` re-reads live state right before writing, enforces hard invariants
   mechanically, tags refusals as `retryable` vs. terminal (`stop_and_report`),
   and logs every refusal to an append-only `rail-refusals.jsonl` file so
   false-refusal bugs surface immediately as a pile of rows under one rule code.
3. Every accepted mutation writes an append-only receipt (`rail-receipts.jsonl`)
   with before/after state so `undo` is deterministic and detects outside edits.
4. Pair this CLI with ONE short (<= 1 page) plain-English doc for goals,
   tradeoffs, and human judgment — zero procedural SKILL.md rulebooks repeating
   checks the CLI already enforces.

Production hardening note:
  `chmod -w` alone under the same OS user (`uid`) does NOT stop a coding agent
  from running `chmod +w` and patching this script live. In production, run the
  rail behind a read-only container bind mount, a separate service `uid`, or a
  server/daemon boundary (e.g., Unix socket / API) where raw credentials live,
  and keep the workspace CLI as a thin client.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATE_FILE = Path("demo_store_state.json")
RECEIPTS_FILE = Path("rail-receipts.jsonl")
REFUSALS_FILE = Path("rail-refusals.jsonl")
MAX_RAISE_PCT = 0.25
MAX_CUT_PCT = 0.50
BID_FLOOR = 0.10

# Contract keys that `facts` MUST always emit (even when empty / null).
REQUIRED_FACT_DOMAINS = (
    "items",
    "protected_ids",
    "active_freeze_windows",
    "open_alerts",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _append_jsonl(path: Path, entry: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")


def _refuse(
    code: str,
    *,
    retryable: bool = False,
    next_step: str | None = None,
    **facts: Any,
) -> int:
    """Emit structured refusal JSON AND append it to `rail-refusals.jsonl`."""
    instruction = next_step or (
        "Adjust arguments within the returned bounds and re-run."
        if retryable
        else "Terminal rule stop: do not retry with tweaked arguments — stop and report to a human."
    )
    payload = {
        "ok": False,
        "refused": code,
        "retryable": retryable,
        "next_step": instruction,
        "facts": facts,
    }
    _append_jsonl(
        REFUSALS_FILE,
        {
            "ts": _utc_now(),
            "refused": code,
            "retryable": retryable,
            "facts": facts,
        },
    )
    print(json.dumps(payload, separators=(",", ":")))
    return 1


def _load_state() -> dict[str, Any]:
    if not STATE_FILE.is_file():
        return {
            "items": {
                "camp-101": {
                    "name": "Core Exact",
                    "bid": 1.00,
                    "protected": False,
                    "stock_units": 120,
                    "orders_30d": 18,
                    "acos_pct": 24.0,
                    "breakeven_acos_pct": 32.0,
                }
            },
            "active_freeze_windows": [],
            "open_alerts": [],
        }
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def _save_state(state: dict[str, Any]) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _build_facts_payload(state: dict[str, Any]) -> dict[str, Any]:
    """Return complete live facts with explicit keys for every checked domain."""
    items = dict(state.get("items") or {})
    protected_ids = sorted(k for k, v in items.items() if v.get("protected"))
    payload = {
        "ok": True,
        "fetched_at": _utc_now(),
        "facts": {
            "items": items,
            "protected_ids": protected_ids,
            "active_freeze_windows": list(state.get("active_freeze_windows") or []),
            "open_alerts": list(state.get("open_alerts") or []),
        },
    }
    # Missing-key contract check: fail loud if a checked domain was accidentally dropped.
    missing = [k for k in REQUIRED_FACT_DOMAINS if k not in payload["facts"]]
    if missing:
        raise RuntimeError(f"facts payload missing required domain key(s): {missing}")
    return payload


def cmd_facts(_args: argparse.Namespace) -> int:
    """Layer 1: One-shot reconciled facts snapshot with explicit empty domains."""
    state = _load_state()
    print(json.dumps(_build_facts_payload(state), separators=(",", ":")))
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    """Layer 2: Non-bypassable write-path rail with fresh pre-write check."""
    state = _load_state()
    if state.get("active_freeze_windows"):
        return _refuse(
            "freeze_window_active",
            retryable=False,
            active_freeze_windows=state["active_freeze_windows"],
        )

    item = (state.get("items") or {}).get(args.id)
    if not item:
        return _refuse(
            "unknown_id",
            retryable=True,
            next_step="Run `facts` to inspect valid item IDs.",
            id=args.id,
        )

    before = float(item["bid"])
    after = round(float(args.bid), 2)
    is_raise = after > before

    # Hard invariant 1: Protected scope (terminal — never retry around this)
    if item.get("protected"):
        return _refuse("protected_entity", retryable=False, id=args.id, name=item["name"])

    # Hard invariant 2: Bid floor & asymmetric step bounds (+25% raise / -50% cut)
    if after < BID_FLOOR:
        return _refuse("below_bid_floor", retryable=True, before=before, after=after, floor=BID_FLOOR)
    max_after = round(before * (1.0 + MAX_RAISE_PCT), 2)
    if is_raise and after > max_after:
        return _refuse("raise_cap_exceeded", retryable=True, before=before, after=after, max_after=max_after)
    min_after = round(before * (1.0 - MAX_CUT_PCT), 2)
    if not is_raise and after < min_after:
        return _refuse("cut_cap_exceeded", retryable=True, before=before, after=after, min_after=min_after)

    # Hard invariant 3: Fresh live-drift / stock / zero-order guards on raises (terminal)
    if is_raise:
        if item.get("stock_units", 0) <= 0:
            return _refuse(
                "out_of_stock_raise_blocked",
                retryable=False,
                id=args.id,
                stock_units=item.get("stock_units", 0),
            )
        if item.get("orders_30d", 0) <= 0:
            return _refuse(
                "zero_order_raise_blocked",
                retryable=False,
                id=args.id,
                orders_30d=item.get("orders_30d", 0),
            )
        if item.get("acos_pct") is not None and item["acos_pct"] > item["breakeven_acos_pct"]:
            return _refuse(
                "performance_drift_blocked",
                retryable=False,
                id=args.id,
                live_acos_pct=item["acos_pct"],
                breakeven_acos_pct=item["breakeven_acos_pct"],
            )

    if args.dry_run:
        print(
            json.dumps(
                {"ok": True, "dry_run": True, "id": args.id, "before": before, "after": after},
                separators=(",", ":"),
            )
        )
        return 0

    # Mutate + post-write read-back + append-only receipt
    item["bid"] = after
    _save_state(state)
    verified = _load_state()["items"][args.id]["bid"]
    receipt = {
        "change_id": f"chg-{int(datetime.now(timezone.utc).timestamp())}",
        "ts": _utc_now(),
        "id": args.id,
        "before": before,
        "after": verified,
        "reason": args.reason,
    }
    _append_jsonl(RECEIPTS_FILE, receipt)
    print(json.dumps({"ok": True, "applied": receipt}, separators=(",", ":")))
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    """Deterministic undo with outside-edit drift protection."""
    if not RECEIPTS_FILE.is_file():
        return _refuse("no_receipts", retryable=False)
    rows = [json.loads(line) for line in RECEIPTS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    match = next((r for r in reversed(rows) if r.get("change_id") == args.change_id), None)
    if not match:
        return _refuse("unknown_change_id", retryable=True, change_id=args.change_id)

    state = _load_state()
    item = (state.get("items") or {}).get(match["id"])
    if not item:
        return _refuse("unknown_id", retryable=False, id=match["id"])
    if float(item["bid"]) != float(match["after"]) and not args.force:
        return _refuse(
            "outside_edit_detected",
            retryable=False,
            next_step="Live state changed outside this rail. Confirm with a human before passing --force.",
            expected=match["after"],
            live=item["bid"],
        )

    item["bid"] = float(match["before"])
    _save_state(state)
    print(json.dumps({"ok": True, "undone": args.change_id, "restored_bid": item["bid"]}, separators=(",", ":")))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Minimal Facts + Hard Execution Rails CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("facts", help="Print reconciled facts snapshot (with fetched_at + explicit empty domains)")
    p_apply = sub.add_parser("apply", help="Apply one bid change through hard rails")
    p_apply.add_argument("id")
    p_apply.add_argument("--bid", type=float, required=True)
    p_apply.add_argument("--reason", required=True)
    p_apply.add_argument("--dry-run", action="store_true")
    p_undo = sub.add_parser("undo", help="Revert a logged change if no outside edit occurred")
    p_undo.add_argument("change_id")
    p_undo.add_argument("--force", action="store_true")
    args = parser.parse_args()
    return {"facts": cmd_facts, "apply": cmd_apply, "undo": cmd_undo}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
