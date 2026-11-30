"""Bounded, credential-redacted text for externally grounded reflection."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from tau_coding.evo.models import TaskRun, digest


def redact(text: str, limit: int = 6000) -> str:
    text = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", text)
    text = re.sub(
        r"(?i)(authorization|api[_-]?key|access[_-]?token|password)([\s:=]+)[^\s,;]+",
        r"\1\2[REDACTED]",
        text,
    )
    return text[-limit:]


def excerpt(text: str, limit: int) -> str:
    """Redact before taking both ends; retain early actions instead of only a log tail."""
    safe = redact(text, max(1, len(text) * 2))
    if len(safe) <= limit:
        return safe
    head = (limit - 20) * 3 // 4
    return safe[:head] + "\n[...truncated...]\n" + safe[-(limit - 20 - head) :]


def reflection_context(run: TaskRun, store_root: Path) -> dict[str, Any]:
    """Action evidence only: no model thinking, reference patches, or hidden-test files."""
    directory = store_root / "runs" / run.run_id
    actions: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    turn = malformed = 0
    with (directory / "session.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            try:
                message = json.loads(line).get("message", {})
            except json.JSONDecodeError:
                malformed += 1
                continue
            if message.get("role") == "assistant":
                turn += 1
                for block in message.get("content", []):
                    if block.get("type") != "toolCall":
                        continue
                    args = block.get("arguments", {})
                    action = {
                        "turn": turn,
                        "tool": excerpt(str(block.get("name")), 80),
                        "command": args.get("command", json.dumps(args, ensure_ascii=False)),
                        "output": "",
                        "execution": None,
                    }
                    actions.append(action)
                    by_id[block["id"]] = action
            elif message.get("role") == "toolResult" and message.get("toolCallId") in by_id:
                action = by_id[message["toolCallId"]]
                action["output"] = "\n".join(b.get("text", "") for b in message.get("content", []))
                details = message.get("details") or {}
                action["execution"] = {
                    key: excerpt(str(details[key]), 80)
                    if isinstance(details[key], str)
                    else details[key]
                    for key in ("exit_code", "execution_status", "timed_out")
                    if isinstance(details, dict)
                    and key in details
                    and isinstance(details[key], (int, bool, str, type(None)))
                }
    total = len(actions)
    # Keep every action for normal 20-turn tasks. For larger sessions retain both
    # ends and evenly spaced middle actions, rather than silently losing the start.
    if total > 80:
        indices = sorted(
            set(range(20))
            | set(range(total - 20, total))
            | {20 + i * (total - 40) // 40 for i in range(40)}
        )
        actions = [actions[index] for index in indices]
    for action in actions:
        action["command"] = excerpt(
            str(action["command"]), min(1200, 12000 // max(1, len(actions)))
        )
        action["output"] = excerpt(action["output"], min(600, 5000 // max(1, len(actions))))
    trajectory = {
        "actions": actions,
        "total_calls": total,
        "omitted_calls": total - len(actions),
        "malformed_records": malformed,
    }
    # Escapes and tool metadata also count towards the bound; never cut serialized JSON.
    while len(json.dumps(trajectory, ensure_ascii=False)) > 24000:
        shortened = False
        for action in actions:
            for key in ("command", "output"):
                if len(action[key]) > 60:
                    action[key] = excerpt(action[key], max(60, len(action[key]) // 2))
                    shortened = True
        if not shortened:
            # Escaped control characters and metadata can exceed the budget even
            # at the minimum excerpt size. Drop middle actions, never loop forever.
            actions.pop(len(actions) // 2)
            trajectory["omitted_calls"] = total - len(actions)
    patch_path = directory / "solver.patch"
    patch = patch_path.read_text("utf-8") if patch_path.exists() else None
    return {
        "execution": {
            "status": run.status,
            "stop_reason": run.error_type,
            "turns_used": run.turns,
            "max_turns": run.max_turns,
            "turns_remaining": max(0, run.max_turns - run.turns),
            "timeout_seconds": run.timeout_seconds,
            "patch_state": run.patch_state,
            "first_edit_turn": run.first_edit_turn,
        },
        "patch": {
            "available": patch is not None,
            "bytes": len(patch.encode()) if patch is not None else None,
            "sha256": digest(patch) if patch is not None else None,
            "excerpt": excerpt(patch, 2000) if patch is not None else "",
        },
        "trajectory": trajectory,
    }
