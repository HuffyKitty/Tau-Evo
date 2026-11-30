"""Audit retained Evo failures without model calls or edits to experiment records.

Export counts and hashes only: never export commands, model reasoning, or raw logs.
Reflection inputs are reconstructed using the current implementation with its model
call intercepted; this does not prove what an unavailable historical version sent.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from tau_agent.messages import Usage
from tau_coding.evo import learning
from tau_coding.evo.evidence import redact
from tau_coding.evo.experiment import read_experiment
from tau_coding.evo.models import TaskRun, digest

MISSING_TOOL = re.compile(r"(?:^|\n)[^\n]*(?:rg: command not found|No module named pytest)(?:\n|$)")
HISTORY_COMMAND = re.compile(r"\bgit\s+(?:log|show|blame|tag|branch|describe|merge-base)\b")


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def transcript_metrics(path: Path) -> tuple[dict, list[int]]:
    raw = path.read_text("utf-8")
    redacted = redact(raw, len(raw) * 2)
    cutoff = max(0, len(redacted) - 18000)
    offset = turn = history_calls = nonzero = nonzero_flagged = tool_count = 0
    missing, provider_errors, retained, history_turns = [], [], [], set()
    call_turns = {}
    for line, safe_line in zip(
        raw.splitlines(keepends=True), redacted.splitlines(keepends=True), strict=True
    ):
        message = json.loads(line).get("message", {})
        if message.get("role") == "assistant":
            turn += 1
            # Exclude the empty aborted marker after the last allowed model turn.
            if offset >= cutoff and message.get("content"):
                retained.append(turn)
            if message.get("stopReason") == "error":
                provider_errors.append(
                    {
                        "turn": turn,
                        "dns_getaddrinfo_failed": "getaddrinfo failed"
                        in message.get("errorMessage", ""),
                    }
                )
            for block in message.get("content", []):
                if block["type"] == "toolCall":
                    call_turns[block["id"]] = turn
                    if HISTORY_COMMAND.search(block["arguments"].get("command", "")):
                        history_calls += 1
                        history_turns.add(turn)
        if message.get("role") == "toolResult":
            tool_count += 1
            text = "\n".join(block.get("text", "") for block in message["content"])
            match = re.match(r"Exit code: (-?\d+)\n", text)
            exit_code = int(match[1]) if match else None
            nonzero += exit_code not in (0, None)
            nonzero_flagged += exit_code not in (0, None) and bool(message.get("isError"))
            if MISSING_TOOL.search(text):
                missing.append(
                    {
                        "turn": call_turns.get(message["toolCallId"]),
                        "exit_code": exit_code,
                        "missing_pytest": "No module named pytest" in text,
                        "missing_rg": "rg: command not found" in text,
                        "result_sha256": digest(text),
                    }
                )
        offset += len(safe_line)
    return {
        "session_sha256": file_hash(path),
        "session_chars": len(raw),
        "tool_results": tool_count,
        "missing_tool_cases": missing,
        "nonzero_exit_results": nonzero,
        "nonzero_flagged_error": nonzero_flagged,
        "history_command_calls": history_calls,
        "history_command_turns": sorted(history_turns),
        "provider_errors": provider_errors,
    }, retained


async def audit(root: Path) -> dict:
    config, tasks = read_experiment(root)
    runs, reflections = [], []
    for arm in ("frozen", "evolving"):
        store_root = root / arm / "experimental-skills"
        for task in tasks:
            directory = root / arm / "tasks" / task["instance_id"]
            run_path = directory / "result.json"
            run = TaskRun.model_validate_json(run_path.read_text("utf-8"))
            metrics, retained = transcript_metrics(
                store_root / "runs" / run.run_id / "session.jsonl"
            )
            query = f"Repository: {task['repo']}\n\nFix this issue:\n{task['problem_statement']}"
            if digest(query) != run.prompt_sha256:
                raise ValueError("Cannot reconstruct the initial selection query")
            selections = [
                {
                    "id": skill.id,
                    "revision": skill.revision,
                    "scope": skill.scope,
                    "trigger_matches": sum(
                        bool(word.strip()) and word.casefold() in query.casefold()
                        for word in skill.triggers
                    ),
                }
                for skill in run.selection.skills
            ]
            runs.append(
                dict(
                    arm=arm,
                    task_id=run.task_id,
                    run_id=run.run_id,
                    result_sha256=file_hash(run_path),
                    status=run.status,
                    error_type=run.error_type,
                    turns=run.turns,
                    feedback_reason=run.feedback.reason if run.feedback else None,
                    patch_bytes=(directory / "model.patch").stat().st_size,
                    selections=selections,
                    **metrics,
                )
            )
            if not (directory / "reflection.json").exists():
                continue
            response = {"lesson": "audit placeholder", "trigger": "audit", "scope_hint": "general"}
            mock = AsyncMock(return_value=(response, Usage()))
            with (
                TemporaryDirectory(prefix="tau-evo-audit-") as temporary,
                patch.object(learning, "ask_json", mock),
            ):
                await learning.reflect(
                    run,
                    provider=None,
                    model=run.model,
                    store_root=store_root,
                    problem=task["problem_statement"],
                    repo=task["repo"],
                    output=Path(temporary) / "reflection.json",
                )
            if mock.call_count != 1:
                raise ValueError("Reflection did not reach the intercepted model call")
            payload_text = mock.call_args.args[3]
            payload = json.loads(payload_text)
            trajectory = payload["trajectory"]
            if isinstance(trajectory, dict):
                retained = sorted({a["turn"] for a in trajectory["actions"]})
                trajectory_text = json.dumps(trajectory, ensure_ascii=False)
                valid = True
            else:
                trajectory_text = trajectory
                try:
                    for line in trajectory.splitlines():
                        json.loads(line)
                    valid = True
                except json.JSONDecodeError:
                    valid = False
            reflections.append(
                {
                    "task_id": run.task_id,
                    "input_keys": list(payload),
                    "input_sha256": digest(payload_text),
                    "trajectory_chars": len(trajectory_text),
                    "whole_assistant_turns_retained": retained,
                    "structured_trajectory": isinstance(trajectory, dict),
                    "valid_records": valid,
                    "contains_turnlimit": "TurnLimit" in payload_text,
                    "contains_identity_monkeypatch": "Identity._entry = _entry" in trajectory_text,
                }
            )
    selected = [skill for run in runs for skill in run["selections"]]
    missing = [case for run in runs for case in run["missing_tool_cases"]]
    return {
        "experiment_id": config["experiment_id"],
        "audit_script_sha256": file_hash(Path(__file__)),
        "reflection_source_sha256": file_hash(Path(learning.__file__)),
        "model_calls": 0,
        "summary": {
            "runs": len(runs),
            "tool_results": sum(run["tool_results"] for run in runs),
            "turnlimit_runs": sum(run["error_type"] == "TurnLimit" for run in runs),
            "empty_patches": sum(run["patch_bytes"] == 0 for run in runs),
            "missing_tool_results": len(missing),
            "missing_tool_exit_zero": sum(case["exit_code"] == 0 for case in missing),
            "nonzero_exit_results": sum(run["nonzero_exit_results"] for run in runs),
            "nonzero_flagged_error": sum(run["nonzero_flagged_error"] for run in runs),
            "selected_instances": len(selected),
            "selected_with_trigger_hit": sum(skill["trigger_matches"] > 0 for skill in selected),
            "selected_scopes": dict(Counter(skill["scope"] for skill in selected)),
        },
        "runs": runs,
        "reflections": reflections,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(args.experiment.resolve()):
        parser.error("Write the diagnostic outside the original experiment directory")
    result = asyncio.run(audit(args.experiment))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(result["summary"], indent=2))
