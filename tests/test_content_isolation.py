"""Tool-less model processing rejects invalid or oversized processor output."""

import asyncio

import pytest
from app.core.config import Settings
from app.core.contracts import ModelResponse, ModelToolCall
from app.rooms.content import UntrustedContentProcessor

from tests.fakes import ScriptedModelAdapter


def test_content_processor_calls_model_without_tools_and_bounds_output() -> None:
    adapter = ScriptedModelAdapter(
        [ModelResponse(text='{"summary":"quoted data"}', model_id="test")]
    )
    processor = UntrustedContentProcessor(adapter, Settings(_env_file=None))
    result = asyncio.run(processor.process("untrusted payload"))
    messages, tools = adapter.calls[0]
    assert result.summary == "quoted data"
    assert tools == ()
    assert "untrusted payload" in (messages[1].content or "")


@pytest.mark.parametrize(
    "response",
    [
        ModelResponse(text="not-json", model_id="test"),
        ModelResponse(
            text='{"summary":"no"}',
            model_id="test",
            tool_calls=(ModelToolCall(call_id="x", name="send_email", arguments={}),),
        ),
    ],
)
def test_content_processor_rejects_invalid_output_and_tool_calls(response) -> None:
    processor = UntrustedContentProcessor(
        ScriptedModelAdapter([response]), Settings(_env_file=None)
    )
    with pytest.raises(ValueError):
        asyncio.run(processor.process("untrusted payload"))


def test_content_processor_input_and_timeout_are_bounded() -> None:
    adapter = ScriptedModelAdapter([ModelResponse(text='{"summary":"ok"}', model_id="test")])
    processor = UntrustedContentProcessor(adapter, Settings(_env_file=None))
    with pytest.raises(ValueError, match="content_input_too_large"):
        asyncio.run(processor.process("x" * 8193))
    assert adapter.calls == []

    async def slow_response():
        await asyncio.sleep(0.2)
        return ModelResponse(text='{"summary":"late"}', model_id="test")

    timed = UntrustedContentProcessor(
        ScriptedModelAdapter([slow_response]),
        Settings(_env_file=None, model_request_timeout_seconds=0.05),
    )
    with pytest.raises(TimeoutError):
        asyncio.run(timed.process("small content"))
