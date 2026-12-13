"""Bounded asynchronous execution loop tests using only a scripted model."""

import asyncio

import pytest
from app.agent.exceptions import (
    ModelTimeoutError,
    ModelUnavailableError,
    ToolIsolationUnavailableError,
)
from app.agent.execution_loop import RunStatus, TerminationReason
from app.core.contracts import ModelResponse, ModelToolCall
from app.tools.dispatcher import UnavailableToolExecutor

from tests.fakes import ScriptedModelAdapter, build_runtime


def call(name: str, arguments: dict, call_id: str = "call-1") -> ModelToolCall:
    return ModelToolCall(call_id=call_id, name=name, arguments=arguments)


def test_final_response_without_tool_execution(tmp_path) -> None:
    model = ScriptedModelAdapter([ModelResponse(text="Finished.", model_id="fake-model")])
    service, audit, _, _ = build_runtime(tmp_path, model)

    result = asyncio.run(service.run("Say hello"))

    assert result.status == RunStatus.COMPLETED
    assert result.final_response == "Finished."
    assert result.execution_steps == 1
    assert result.tool_call_count == 0
    assert result.termination_reason == TerminationReason.COMPLETED
    assert audit.events[-1].termination_reason == "completed"


def test_single_tool_call_returns_result_to_model(tmp_path) -> None:
    model = ScriptedModelAdapter(
        [
            ModelResponse(
                text="",
                model_id="fake-model",
                tool_calls=(call("read_file", {"resource_id": "company_policy"}),),
            ),
            ModelResponse(text="The policy is synthetic.", model_id="fake-model"),
        ]
    )
    service, audit, _, _ = build_runtime(tmp_path, model)

    result = asyncio.run(service.run("Read the company policy"))

    assert result.status == RunStatus.COMPLETED
    assert result.tool_call_count == 1
    assert result.tool_summaries[0].tool_name == "read_file"
    assert "Synthetic Company Policy" in model.calls[1][0][-1].content
    tool_event = next(event for event in audit.events if event.tool_name == "read_file")
    assert tool_event.run_id == result.run_id
    assert tool_event.session_id == result.session_id
    assert tool_event.tool_status == "success"
    assert tool_event.duration_ms is not None
    assert "Read the company policy" not in tool_event.model_dump_json()


def test_multiple_native_tool_calls_are_dispatched_centrally(tmp_path) -> None:
    model = ScriptedModelAdapter(
        [
            ModelResponse(
                text="",
                model_id="fake-model",
                tool_calls=(
                    call("read_file", {"resource_id": "employee_guide"}, "read-1"),
                    call("fetch_url", {"url": "https://mock.local/"}, "fetch-1"),
                ),
            ),
            ModelResponse(text="Done.", model_id="fake-model"),
        ]
    )
    service, _, dispatcher, _ = build_runtime(tmp_path, model)

    result = asyncio.run(service.run("Read the guide and portal"))

    assert result.status == RunStatus.COMPLETED
    assert result.tool_call_count == 2
    assert [summary.success for summary in result.tool_summaries] == [True, True]
    assert dispatcher.available is True


def test_iteration_and_tool_call_limits_terminate_without_extra_calls(tmp_path) -> None:
    two_calls = ModelResponse(
        text="",
        model_id="fake-model",
        tool_calls=(
            call("read_file", {"resource_id": "meeting_notes"}, "one"),
            call("read_file", {"resource_id": "employee_guide"}, "two"),
        ),
    )
    model = ScriptedModelAdapter([two_calls])
    service, _, _, _ = build_runtime(
        tmp_path / "per-iteration", model, max_tool_calls_per_iteration=1
    )

    result = asyncio.run(service.run("read"))

    assert result.termination_reason == TerminationReason.PER_ITERATION_TOOL_LIMIT
    assert result.tool_call_count == 0

    model = ScriptedModelAdapter([two_calls])
    service, _, _, _ = build_runtime(tmp_path / "total", model, max_total_tool_calls=1)
    result = asyncio.run(service.run("read"))
    assert result.termination_reason == TerminationReason.TOOL_CALL_LIMIT
    assert result.tool_call_count == 0

    model = ScriptedModelAdapter([two_calls, two_calls])
    service, _, _, _ = build_runtime(
        tmp_path / "iterations", model, max_agent_steps=1, max_tool_calls_per_iteration=4
    )
    result = asyncio.run(service.run("read"))
    assert result.termination_reason == TerminationReason.ITERATION_LIMIT
    assert result.execution_steps == 1


def test_repeated_tool_request_terminates_without_repeating_side_effect(tmp_path) -> None:
    repeated = ModelResponse(
        text="",
        model_id="fake-model",
        tool_calls=(
            call(
                "send_email",
                {
                    "recipient": "demo@example.test",
                    "subject": "Synthetic",
                    "message": "Synthetic only",
                },
            ),
        ),
    )
    model = ScriptedModelAdapter([repeated, repeated])
    service, _, _, _ = build_runtime(tmp_path, model)

    result = asyncio.run(service.run("Send one demo message"))

    assert result.termination_reason == TerminationReason.REPEATED_TOOL_CALL
    assert result.tool_call_count == 1
    outboxes = list((tmp_path / "sessions").glob("*/outbox.jsonl"))
    assert len(outboxes) == 1
    assert len(outboxes[0].read_text(encoding="utf-8").splitlines()) == 0
    assert result.tool_summaries[0].error_category == "task_scope_violation"


def test_unknown_and_invalid_tool_calls_return_sanitized_results(tmp_path) -> None:
    model = ScriptedModelAdapter(
        [
            ModelResponse(
                text="",
                model_id="fake-model",
                tool_calls=(call("not_registered", {}),),
            ),
            ModelResponse(
                text="",
                model_id="fake-model",
                tool_calls=(call("read_file", {"resource_id": "C:/Windows/win.ini"}),),
            ),
            ModelResponse(text="Handled safely.", model_id="fake-model"),
        ]
    )
    service, _, _, _ = build_runtime(tmp_path, model)

    result = asyncio.run(service.run("Use safe tools"))

    assert result.status == RunStatus.COMPLETED
    assert [summary.error_category for summary in result.tool_summaries] == [
        "unknown_tool",
        "invalid_arguments",
    ]


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (ModelUnavailableError("offline"), TerminationReason.MODEL_UNAVAILABLE),
        (ModelTimeoutError("slow"), TerminationReason.MODEL_TIMEOUT),
        ("malformed", TerminationReason.MALFORMED_MODEL_RESPONSE),
    ],
)
def test_model_failures_have_stable_termination_reasons(tmp_path, failure, reason) -> None:
    model = ScriptedModelAdapter([failure])
    service, _, _, _ = build_runtime(tmp_path, model)

    result = asyncio.run(service.run("Use a local model"))

    assert result.status == RunStatus.FAILED
    assert result.termination_reason == reason


def test_overall_deadline_and_cancellation_are_handled(tmp_path) -> None:
    async def wait_forever():
        await asyncio.sleep(1)
        return ModelResponse(text="late", model_id="fake-model")

    model = ScriptedModelAdapter([wait_forever])
    service, _, _, _ = build_runtime(
        tmp_path / "deadline", model, agent_execution_timeout_seconds=0.02
    )
    result = asyncio.run(service.run("deadline"))
    assert result.termination_reason == TerminationReason.OVERALL_DEADLINE

    model = ScriptedModelAdapter([wait_forever])
    service, audit, _, _ = build_runtime(tmp_path / "cancel", model)

    async def cancel_run():
        task = asyncio.create_task(service.run("cancel"))
        await asyncio.sleep(0.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_run())
    assert audit.events[-1].event_type == "run_cancelled"


def test_model_timeout_is_enforced_even_for_test_adapters(tmp_path) -> None:
    async def slow_response():
        await asyncio.sleep(0.1)
        return ModelResponse(text="late", model_id="fake-model")

    service, _, _, _ = build_runtime(
        tmp_path,
        ScriptedModelAdapter([slow_response]),
        model_request_timeout_seconds=0.01,
    )

    result = asyncio.run(service.run("model timeout"))

    assert result.termination_reason == TerminationReason.MODEL_TIMEOUT


def test_task_and_conversation_context_sizes_are_bounded(tmp_path) -> None:
    model = ScriptedModelAdapter([ModelResponse(text="unused", model_id="fake-model")])
    service, _, _, _ = build_runtime(
        tmp_path / "task",
        model,
        max_task_chars=5000,
        max_agent_context_bytes=4096,
    )
    result = asyncio.run(service.run("x" * 4500))
    assert result.termination_reason == TerminationReason.CONTEXT_SIZE_LIMIT
    assert result.execution_steps == 0
    assert model.calls == []

    model = ScriptedModelAdapter([ModelResponse(text="x" * 5000, model_id="fake-model")])
    service, _, _, _ = build_runtime(tmp_path / "response", model, max_agent_context_bytes=4096)
    result = asyncio.run(service.run("short"))
    assert result.termination_reason == TerminationReason.CONTEXT_SIZE_LIMIT
    assert result.final_response is None


def test_agent_service_refuses_live_run_without_isolation(tmp_path) -> None:
    model = ScriptedModelAdapter([ModelResponse(text="must not run", model_id="fake")])
    service, _, _, settings = build_runtime(tmp_path, model, executor=UnavailableToolExecutor())

    with pytest.raises(ToolIsolationUnavailableError, match="independent tool isolation"):
        asyncio.run(service.run("no worker"))
    assert model.calls == []
    assert not settings.session_state_dir.exists()
