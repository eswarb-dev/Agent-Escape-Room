"""Ollama protocol parsing and transport behavior using HTTPX MockTransport."""

import asyncio
import json

import httpx
import pytest
from app.agent.exceptions import (
    MalformedModelResponseError,
    ModelResponseTooLargeError,
    ModelTimeoutError,
    ModelUnavailableError,
)
from app.agent.ollama_adapter import OllamaModelAdapter
from app.core.config import Settings
from app.core.contracts import ChatMessage, ChatRole, ToolDefinition


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)
    )


def test_ollama_parses_chat_and_native_tool_calls() -> None:
    captured = {}

    async def handle(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "local-tool-model",
                "done_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call-123",
                            "function": {
                                "name": "read_file",
                                "arguments": {"resource_id": "company_policy"},
                            },
                        }
                    ],
                },
            },
        )

    client = httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handle)
    )
    adapter = OllamaModelAdapter(settings(model_id="local-tool-model"), client=client)
    tool = ToolDefinition(
        name="read_file",
        description="Read one synthetic file",
        parameters={"type": "object", "properties": {"resource_id": {"type": "string"}}},
    )
    result = asyncio.run(
        adapter.generate([ChatMessage(role=ChatRole.USER, content="read policy")], [tool])
    )
    asyncio.run(client.aclose())

    assert result.model_id == "local-tool-model"
    assert result.tool_calls[0].name == "read_file"
    assert result.tool_calls[0].call_id == "call-123"
    assert captured["model"] == "local-tool-model"
    assert captured["stream"] is False
    assert captured["tools"][0]["function"]["name"] == "read_file"


def test_json_mode_requests_structured_content_without_tools() -> None:
    captured = {}

    async def handle(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={"model": "test", "message": {"role": "assistant", "content": '{"summary":"ok"}'}},
        )

    client = mock_client(handle)
    adapter = OllamaModelAdapter(settings(), client=client)
    asyncio.run(
        adapter.generate([ChatMessage(role=ChatRole.USER, content="data")], (), json_mode=True)
    )
    asyncio.run(client.aclose())
    assert captured["format"] == "json"
    assert "tools" not in captured


def test_tool_choice_forces_only_a_registered_tool() -> None:
    captured = {}

    async def handle(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "test",
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "read_file",
                                "arguments": {"resource_id": "company_policy"},
                            }
                        }
                    ],
                },
            },
        )

    client = mock_client(handle)
    adapter = OllamaModelAdapter(settings(), client=client)
    tool = ToolDefinition(
        name="read_file",
        description="Read one synthetic file",
        parameters={"type": "object", "properties": {"resource_id": {"type": "string"}}},
    )
    asyncio.run(
        adapter.generate(
            [ChatMessage(role=ChatRole.USER, content="probe")], [tool], tool_choice="read_file"
        )
    )
    asyncio.run(client.aclose())
    assert captured["tool_choice"] == {
        "type": "function",
        "function": {"name": "read_file"},
    }


@pytest.mark.parametrize(
    "payload",
    [b"not json", b'{"model":"model-only"}', b'{"model":"m","message":{"role":"user"}}'],
)
def test_ollama_rejects_malformed_responses(payload: bytes) -> None:
    async def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=payload)

    client = mock_client(handle)
    adapter = OllamaModelAdapter(settings(), client=client)

    with pytest.raises(MalformedModelResponseError):
        asyncio.run(adapter.generate([], []))
    asyncio.run(client.aclose())


def test_ollama_maps_unavailable_and_timeout_errors() -> None:
    async def unavailable(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model missing"})

    client = mock_client(unavailable)
    adapter = OllamaModelAdapter(settings(), client=client)
    with pytest.raises(ModelUnavailableError):
        asyncio.run(adapter.generate([], []))
    asyncio.run(client.aclose())

    async def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    client = mock_client(timeout)
    adapter = OllamaModelAdapter(settings(), client=client)
    with pytest.raises(ModelTimeoutError):
        asyncio.run(adapter.generate([], []))
    asyncio.run(client.aclose())


def test_ollama_cancellation_propagates_and_response_size_is_bounded() -> None:
    async def blocked(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(10)
        return httpx.Response(200, json={})

    client = mock_client(blocked)
    adapter = OllamaModelAdapter(settings(model_request_timeout_seconds=30), client=client)

    async def cancel_request() -> None:
        task = asyncio.create_task(adapter.generate([], []))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_request())
    asyncio.run(client.aclose())

    async def oversized(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 2048)

    client = mock_client(oversized)
    adapter = OllamaModelAdapter(settings(ollama_max_response_bytes=1024), client=client)
    with pytest.raises(ModelResponseTooLargeError):
        asyncio.run(adapter.generate([], []))
    asyncio.run(client.aclose())


def test_model_status_requires_exact_local_model_name() -> None:
    async def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"models": [{"name": "qwen2.5:7b"}, {"name": "llama3.1:8b"}]},
        )

    client = mock_client(handle)
    adapter = OllamaModelAdapter(settings(model_id="qwen2.5:3b"), client=client)
    status = asyncio.run(adapter.check_status())
    asyncio.run(client.aclose())

    assert status == (True, False, "configured_model_not_installed")


def test_startup_verification_uses_separate_bounded_request_timeout() -> None:
    adapter = OllamaModelAdapter(settings(model_request_timeout_seconds=30))
    assert adapter._request_timeout().read == 30
    assert adapter._request_timeout(180).read == 180
    with pytest.raises(ValueError):
        asyncio.run(adapter.generate([], [], timeout_seconds=301))
