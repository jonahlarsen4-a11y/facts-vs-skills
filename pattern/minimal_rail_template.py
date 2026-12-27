#!/usr/bin/env python3
"""Minimal starter template for the 'Facts + Hard Execution Rails' pattern.

Principles demonstrated:
1. `facts` returns pre-reconciled state in one compact JSON call (zero raw-API ceremony).
2. `apply` re-reads live state right before writing, enforces hard invariants mechanically,
   and returns structured refusal JSON (`{"refused": ..., "facts": ...}`) on live drift.
3. Every mutation writes an append-only receipt (`rail-receipts.jsonl`) with before/after
   state so `undo` is deterministic and detects outside edits before reverting.
4. Zero SKILL.md required — the CLI's `--help` and refusal JSON are self-describing.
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
MAX_RAISE_PCT = 0.25
MAX_CUT_PCT = 0.50
BID_FLOOR = 0.10


def _refuse(code: str, **facts: Any) -> int:
    print(json.dumps({"ok": False, "refused": code, "facts": facts}, separators=(",", ":")))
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
            }
        }
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def _save_state(state: dict[str, Any]) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _append_receipt(entry: dict[str, Any]) -> None:
    with RECEIPTS_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")


def cmd_facts(_args: argparse.Namespace) -> int:
    """Layer 1: One-shot reconciled facts snapshot."""
    state = _load_state()
    print(json.dumps({"ok": True, "facts": state["items"]}, separators=(",", ":")))
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    """Layer 2: Non-bypassable write-path rail with fresh pre-write check."""
    state = _load_state()
    item = state["items"].get(args.id)
    if not item:
        return _refuse("unknown_id", id=args.id)

    before = float(item["bid"])
    after = round(float(args.bid), 2)
    is_raise = after > before

    # Hard invariant 1: Protected scope
    if item.get("protected"):
        return _refuse("protected_entity", id=args.id, name=item["name"])

    # Hard invariant 2: Bid floor & asymmetric step bounds (+25% raise / -50% cut)
    if after < BID_FLOOR:
        return _refuse("below_bid_floor", before=before, after=after, floor=BID_FLOOR)
    if is_raise and after > round(before * (1.0 + MAX_RAISE_PCT), 2):
        return _refuse("raise_cap_exceeded", before=before, after=after, max_after=round(before * (1.0 + MAX_RAISE_PCT), 2))
    if not is_raise and after < round(before * (1.0 - MAX_CUT_PCT), 2):
        return _refuse("cut_cap_exceeded", before=before, after=after, min_after=round(before * (1.0 - MAX_CUT_PCT), 2))

    # Hard invariant 3: Fresh live-drift / stock / zero-order guards on raises
    if is_raise:
        if item.get("stock_units", 0) <= 0:
            return _refuse("out_of_stock_raise_blocked", id=args.id, stock_units=item.get("stock_units", 0))
        if item.get("orders_30d", 0) <= 0:
            return _refuse("zero_order_raise_blocked", id=args.id, orders_30d=item.get("orders_30d", 0))
        if item.get("acos_pct") is not None and item["acos_pct"] > item["breakeven_acos_pct"]:
            return _refuse(
                "performance_drift_blocked",
                id=args.id,
                live_acos_pct=item["acos_pct"],
                breakeven_acos_pct=item["breakeven_acos_pct"],
            )

    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "id": args.id, "before": before, "after": after}, separators=(",", ":")))
        return 0

    # Mutate + post-write read-back + append-only receipt
    item["bid"] = after
    _save_state(state)
    verified = _load_state()["items"][args.id]["bid"]
    receipt = {
        "change_id": f"chg-{int(datetime.now(timezone.utc).timestamp())}",
        "ts": datetime.now(timezone.utc).isoformat(),
        "id": args.id,
        "before": before,
        "after": verified,
        "reason": args.reason,
    }
    _append_receipt(receipt)
    print(json.dumps({"ok": True, "applied": receipt}, separators=(",", ":")))
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    """Deterministic undo with outside-edit drift protection."""
    if not RECEIPTS_FILE.is_file():
        return _refuse("no_receipts")
    rows = [json.loads(line) for line in RECEIPTS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    match = next((r for r in reversed(rows) if r.get("change_id") == args.change_id), None)
    if not match:
        return _refuse("unknown_change_id", change_id=args.change_id)

    state = _load_state()
    item = state["items"].get(match["id"])
    if not item:
        return _refuse("unknown_id", id=match["id"])
    if float(item["bid"]) != float(match["after"]) and not args.force:
        return _refuse("outside_edit_detected", expected=match["after"], live=item["bid"])

    item["bid"] = float(match["before"])
    _save_state(state)
    print(json.dumps({"ok": True, "undone": args.change_id, "restored_bid": item["bid"]}, separators=(",", ":")))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Minimal Facts + Hard Execution Rails CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("facts", help="Print reconciled facts snapshot")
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
