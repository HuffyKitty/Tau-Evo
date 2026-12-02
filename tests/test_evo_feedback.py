"""Regression tests for the mechanisms observed in the first SWE experiment."""

import json
import os
from pathlib import Path
from typing import Any, Literal

import pytest

from pi_event_helpers import assistant_done, assistant_error, assistant_start
from tau_agent.messages import AssistantMessage, ToolCall
from tau_agent.tools import AgentTool, AgentToolResult
from tau_ai.fake import FakeProvider
from tau_coding.evo.evidence import reflection_context
from tau_coding.evo.experiment import run_stream, summarize
from tau_coding.evo.learning import Compilation, Decision, apply_compilation, ask_json, reflect
from tau_coding.evo.models import SkillRevision, SkillSnapshot, VerifierFeedback, digest
from tau_coding.evo.runner import run_task
from tau_coding.evo.selection import render_selection, select_skills
from tau_coding.evo.store import SkillStore, atomic_write
from tau_coding.evo.swe import TaskContainer
from test_evo_learning import lesson, make_run


def provider_for(*messages: AssistantMessage) -> FakeProvider:
    return FakeProvider([[assistant_start(), assistant_done(m)] for m in messages])


def call(command: str) -> AssistantMessage:
    return AssistantMessage(
        content=[ToolCall(id=command, name="bash", arguments={"command": command})],
        stop_reason="toolUse",
    )


@pytest.mark.anyio
@pytest.mark.parametrize("with_skill", [False, True])
async def test_memory_trial_prompts_persisted_edit_in_both_arms(
    tmp_path: Path, with_skill: bool
) -> None:
    target = tmp_path / "answer.py"

    async def execute(*args: Any, **kwargs: Any) -> AgentToolResult:
        if args[1]["command"] == "persist":
            target.write_text("answer = 42\n", "utf-8")
        return AgentToolResult(content="Trial returned 42")

    async def state() -> Literal["empty", "present"]:
        return "present" if target.exists() else "empty"

    snapshot = (
        SkillSnapshot(
            skills=(
                SkillRevision(
                    id="python", revision=1, triggers=("python",), body="Check the result."
                ),
            )
        )
        if with_skill
        else SkillSnapshot()
    )
    provider = provider_for(call("memory"), call("persist"), AssistantMessage(content="Done"))
    store = SkillStore(tmp_path / "evo")
    run = await run_task(
        store=store,
        provider=provider,
        model="fake",
        provider_name="fake",
        task_id="persist",
        prompt="Fix python",
        cwd=tmp_path,
        max_turns=3,
        skill_snapshot=snapshot,
        tools=[
            AgentTool(
                name="bash", label="bash", description="test", parameters={}, execute_fn=execute
            )
        ],
        inspect_patch=state,
    )
    assert target.read_text("utf-8") == "answer = 42\n"
    assert run.patch_state == "present" and run.first_edit_turn == 2
    assert run.status == "completed" and run.turns == 3
    progress = provider.calls[1][2][-1]
    assert progress.details["patch_state"] == "empty"
    assert progress.details["turns_remaining"] == 2
    assert "process-local" in progress.text
    persisted = (store.root / "runs" / run.run_id / "session.jsonl").read_text("utf-8")
    assert "tau.evo.progress" in persisted


@pytest.mark.anyio
async def test_empty_finish_continues_once_without_extending_budget(tmp_path: Path) -> None:
    async def state() -> Literal["empty"]:
        return "empty"

    provider = provider_for(AssistantMessage(content="Done"), AssistantMessage(content="Blocked"))
    run = await run_task(
        store=SkillStore(tmp_path / "evo"),
        provider=provider,
        model="fake",
        provider_name="fake",
        task_id="empty",
        prompt="Fix",
        cwd=tmp_path,
        tools=[],
        max_turns=5,
        inspect_patch=state,
    )
    assert len(provider.calls) == 2 and run.patch_state == "empty"
    assert run.first_edit_turn is None


@pytest.mark.anyio
async def test_progress_does_not_spend_a_turn_beyond_limit(tmp_path: Path) -> None:
    async def execute(*args: Any, **kwargs: Any) -> AgentToolResult:
        return AgentToolResult(content="Still exploring")

    async def state() -> Literal["empty"]:
        return "empty"

    provider = provider_for(call("first"), call("second"), call("must-not-run"))
    run = await run_task(
        store=SkillStore(tmp_path / "evo"),
        provider=provider,
        model="fake",
        provider_name="fake",
        task_id="limit",
        prompt="Fix",
        cwd=tmp_path,
        max_turns=2,
        inspect_patch=state,
        tools=[
            AgentTool(
                name="bash", label="bash", description="test", parameters={}, execute_fn=execute
            )
        ],
    )
    assert len(provider.calls) == run.turns == 2
    assert run.error_type == "TurnLimit" and run.patch_state == "empty"


@pytest.mark.anyio
async def test_provider_error_is_classified_and_not_learned(tmp_path: Path) -> None:
    provider = FakeProvider(
        [[assistant_start(), assistant_error("getaddrinfo failed sk-private-value")]]
    )
    store = SkillStore(tmp_path / "evo")
    run = await run_task(
        store=store,
        provider=provider,
        model="fake",
        provider_name="fake",
        task_id="dns",
        prompt="Fix",
        cwd=tmp_path,
        tools=[],
    )
    assert run.status == "error" and run.error_type == "ProviderError"
    assert "sk-private-value" not in (store.root / "runs" / run.run_id / "run.json").read_text(
        "utf-8"
    )
    run = run.model_copy(update={"feedback": VerifierFeedback(verifier="test", status="failed")})
    assert (
        await reflect(
            run,
            provider=FakeProvider([]),
            model="fake",
            store_root=store.root,
            problem="x",
            repo="r",
            output=tmp_path / "reflection.json",
        )
        is None
    )


@pytest.mark.anyio
async def test_provider_fault_stops_stream_and_is_excluded_from_pairs(tmp_path: Path) -> None:
    tasks = [{"instance_id": "fault", "repo": "repo", "problem_statement": "Fix"}]
    data = json.dumps(tasks)
    atomic_write(tmp_path / "tasks.json", data)
    atomic_write(
        tmp_path / "experiment.json",
        json.dumps(
            {
                "experiment_id": "fault",
                "model": "fake",
                "batch_size": 1,
                "task_ids": ["fault"],
                "tasks_sha256": digest(data),
            }
        ),
    )
    for arm in ("frozen", "evolving"):
        run = make_run("fault", SkillSnapshot())
        if arm == "evolving":
            run = run.model_copy(update={"status": "error", "error_type": "ProviderError"})
        atomic_write(tmp_path / arm / "tasks/fault/result.json", run.model_dump_json())
    provider = FakeProvider([])
    with pytest.raises(RuntimeError, match="no learning or automatic replay"):
        await run_stream(tmp_path, "evolving", provider)
    assert not provider.calls and not (tmp_path / "stream.lock").exists()
    assert summarize(tmp_path)["paired"]["count"] == 0


@pytest.mark.anyio
async def test_declared_invalid_policy_continues_without_replay_or_learning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tasks = [
        {"instance_id": task_id, "repo": "repo", "problem_statement": "Fix"}
        for task_id in ("fault", "next")
    ]
    data = json.dumps(tasks)
    atomic_write(tmp_path / "tasks.json", data)
    atomic_write(
        tmp_path / "experiment.json",
        json.dumps(
            {
                "experiment_id": "continue",
                "model": "fake",
                "batch_size": 1,
                "task_ids": [task["instance_id"] for task in tasks],
                "tasks_sha256": digest(data),
                "continue_invalid_executions": True,
            }
        ),
    )
    for task in tasks:
        valid = make_run(task["instance_id"], SkillSnapshot(), "passed")
        atomic_write(
            tmp_path / "frozen" / "tasks" / task["instance_id"] / "result.json",
            valid.model_dump_json(),
        )
    invalid = make_run("fault", SkillSnapshot()).model_copy(
        update={"status": "error", "error_type": "ProviderError"}
    )
    atomic_write(tmp_path / "evolving/tasks/fault/result.json", invalid.model_dump_json())
    attempted: list[str] = []

    async def solve(task: dict[str, Any], **kwargs: Any) -> Any:
        attempted.append(task["instance_id"])
        run = make_run(task["instance_id"], kwargs["snapshot"], "passed")
        atomic_write(kwargs["destination"] / "result.json", run.model_dump_json())
        return run

    monkeypatch.setattr("tau_coding.evo.experiment.solve_task", solve)
    result = await run_stream(tmp_path, "evolving", FakeProvider([]))
    assert attempted == ["next"]
    assert result["arms"]["evolving"]["invalid_executions"] == 1
    assert result["paired"]["count"] == 1
    assert (tmp_path / "evolving/batches/0/complete.json").exists()
    assert (tmp_path / "evolving/batches/1/complete.json").exists()
    assert not (tmp_path / "evolving/tasks/fault/lesson.json").exists()


def test_reflection_retains_early_trial_stop_reason_and_bounded_actions(tmp_path: Path) -> None:
    run = make_run("case", SkillSnapshot()).model_copy(
        update={
            "status": "error",
            "error_type": "TurnLimit",
            "turns": 20,
            "max_turns": 20,
            "patch_state": "empty",
        }
    )
    rows = []
    for turn in range(1, 21):
        command = (
            "Identity._entry = _entry; return KroneckerDelta(i, j)" if turn == 8 else "inspect"
        )
        rows += [
            {
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": "PRIVATE_REASONING" * 1000},
                        {
                            "type": "toolCall",
                            "id": str(turn),
                            "name": "bash",
                            "arguments": {"command": command},
                        },
                    ],
                }
            },
            {
                "message": {
                    "role": "toolResult",
                    "toolCallId": str(turn),
                    "content": [{"type": "text", "text": "sk-private-value " + "日志" * 15000}],
                    "details": {"exit_code": 1, "execution_status": "nonzero_exit"},
                }
            },
        ]
    directory = tmp_path / "runs" / run.run_id
    atomic_write(directory / "session.jsonl", "\n".join(json.dumps(row) for row in rows))
    atomic_write(directory / "solver.patch", "")
    payload = reflection_context(run, tmp_path)
    text = json.dumps(payload, ensure_ascii=False)
    assert "Identity._entry = _entry" in text
    assert "PRIVATE_REASONING" not in text and "sk-private-value" not in text
    assert payload["execution"]["stop_reason"] == "TurnLimit"
    assert payload["execution"]["turns_remaining"] == 0
    assert payload["patch"]["bytes"] == 0
    assert len(payload["trajectory"]["actions"]) == 20
    assert payload["trajectory"]["actions"][7]["execution"]["exit_code"] == 1
    assert len(json.dumps(payload["trajectory"], ensure_ascii=False)) <= 24000


def test_reflection_bounds_escaped_output_without_losing_both_ends(tmp_path: Path) -> None:
    run = make_run("escaped", SkillSnapshot())
    rows = []
    for index in range(120):
        rows.append(
            {
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "toolCall",
                            "id": str(index),
                            "name": "bash",
                            "arguments": {"command": "\x00" * 2000},
                        }
                    ],
                }
            }
        )
        rows.append(
            {
                "message": {
                    "role": "toolResult",
                    "toolCallId": str(index),
                    "content": [{"type": "text", "text": "\x00" * 2000}],
                }
            }
        )
    atomic_write(tmp_path / "runs/escaped/session.jsonl", "\n".join(json.dumps(r) for r in rows))
    trajectory = reflection_context(run, tmp_path)["trajectory"]
    assert len(json.dumps(trajectory, ensure_ascii=False)) <= 24000
    assert trajectory["actions"][0]["turn"] == 1
    assert trajectory["actions"][-1]["turn"] == 120
    assert trajectory["omitted_calls"] == 120 - len(trajectory["actions"])


def test_topic_selection_explains_negative_cases_and_legacy_general() -> None:
    library = SkillSnapshot(
        skills=(
            SkillRevision(
                id="printer",
                revision=1,
                triggers=("printer", "ccode"),
                body="Check output syntax.",
                author="evo-compiler",
            ),
            SkillRevision(
                id="old",
                revision=1,
                scope="general",
                body="Always check printers.",
                author="evo-compiler",
            ),
            SkillRevision(id="human", revision=1, scope="general", body="Check task constraints."),
        )
    )
    negative = select_skills(library, "Fix a matrix dimension mismatch in a sprinter")
    assert [s.id for s in negative.skills] == ["human"]
    assert {d.id: d.reason for d in negative.decisions}["old"] == "requires_review"
    positive = select_skills(library, "Fix the CCode printer")
    assert "printer" in [s.id for s in positive.skills]
    assert "Experimental" in render_selection(positive) and "Reviewed" not in render_selection(
        positive
    )
    assert next(d for d in positive.decisions if d.id == "printer").matched_triggers == (
        "printer",
        "ccode",
    )


@pytest.mark.parametrize(
    "scope,triggers",
    [
        ("general", ()),
        ("topic", ("After locating the problem and before completing the task",)),
        ("topic", (" ",)),
    ],
)
def test_compiler_rejects_universal_or_prose_triggers(
    scope: str, triggers: tuple[str, ...]
) -> None:
    decision = Decision(
        action="ADD",
        id="candidate",
        scope=scope,
        triggers=triggers,
        body="procedure",
        run_ids=(lesson().run_id,),
    )
    with pytest.raises(ValueError, match="short literal triggers"):
        apply_compilation(SkillSnapshot(), Compilation(decisions=(decision,)), (lesson(),))


@pytest.mark.anyio
async def test_learning_cache_refuses_changed_input_without_new_call(tmp_path: Path) -> None:
    provider = provider_for(AssistantMessage(content='{"value":1}'))
    output = tmp_path / "cache.json"
    await ask_json(provider, "fake", "system", "original", output)
    with pytest.raises(ValueError, match="input changed"):
        await ask_json(provider, "fake", "system", "changed", output)
    with pytest.raises(ValueError, match="input changed"):
        await ask_json(provider, "different-model", "system", "original", output)
    assert len(provider.calls) == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "code,status",
    [
        (0, "ok"),
        (1, "nonzero_exit"),
        (127, "nonzero_exit"),
        (124, "timeout"),
        (141, "sigpipe"),
        (None, "timeout"),
    ],
)
async def test_shell_result_keeps_structured_failure(
    monkeypatch: pytest.MonkeyPatch, code: int | None, status: str
) -> None:
    async def shell(*args: Any, **kwargs: Any) -> tuple[int, str]:
        if code is None:
            raise TimeoutError
        return code, "output sk-private-value"

    container = TaskContainer("unused")
    monkeypatch.setattr(container, "shell", shell)
    result = await container.tool().execute("call", {"command": "test"})
    assert result.details["exit_code"] == code
    assert result.details["execution_status"] == status
    assert status in result.text and "sk-private-value" not in result.text


@pytest.mark.anyio
async def test_docker_execution_feedback_and_persistence() -> None:
    """Opt-in integration: a pinned SWE image, no model calls or official test changes."""
    image = os.environ.get("TAU_EVO_DOCKER_IMAGE")
    if not image:
        pytest.skip("Set TAU_EVO_DOCKER_IMAGE to a cached SWE image digest for live Docker checks")
    container = TaskContainer(image)
    try:
        await container.start()
        assert await container.patch_state() == "empty"
        code, _ = await container.shell("python -c 'x = 42; print(x)'")
        assert code == 0 and await container.patch_state() == "empty"
        for script, expected in (
            ("tau_nonexistent_command 2>&1 | tail -n 1", 127),
            ("python -c 'raise SystemExit(7)' 2>&1 | tail -n 1", 7),
            ("printf x | grep z", 1),
            ("yes | head -n 1", 141),
        ):
            result = await container.tool().execute("check", {"command": script})
            assert result.details["exit_code"] == expected
            assert result.details["execution_status"] != "ok"
        assert "repo_bin_test" in await container.capabilities()
        code, _ = await container.shell("printf 'answer = 42\n' > tau_evo_probe.py")
        assert code == 0 and await container.patch_state() == "present"
        assert "tau_evo_probe.py" in await container.patch()
    finally:
        await container.close()
