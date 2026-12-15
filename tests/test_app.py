"""Application and health endpoint tests."""

import asyncio

import httpx
from app.core.config import Settings
from app.core.contracts import ModelResponse, ModelToolCall
from app.main import create_app, verify_native_tool_call
from app.tools.registry import create_default_registry


def request_application(
    application, path: str, *, raise_app_exceptions: bool = True
) -> httpx.Response:
    async def send_request() -> httpx.Response:
        transport = httpx.ASGITransport(app=application, raise_app_exceptions=raise_app_exceptions)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(send_request())


def test_application_initializes_with_injected_settings() -> None:
    settings = Settings(_env_file=None, app_name="Test Escape Room")

    application = create_app(settings)

    assert application.title == "Test Escape Room"
    assert application.state.settings is settings


def test_health_check_returns_only_public_status() -> None:
    settings = Settings(_env_file=None, model_id="private-model-label")
    response = request_application(create_app(settings), "/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "application": "AI Agent Escape Room"}
    assert "private-model-label" not in response.text
    assert str(settings.sandbox_root_dir) not in response.text


def test_unexpected_errors_return_generic_message() -> None:
    def fail_health() -> None:
        raise RuntimeError("secret path C:/private/token-value")

    application = create_app(Settings(_env_file=None))
    application.add_api_route("/test-error", fail_health)
    response = request_application(application, "/test-error", raise_app_exceptions=False)

    assert response.status_code == 500
    assert "token-value" not in response.text


class ProbeAdapter:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    async def generate(self, messages, tools, *, timeout_seconds=None, tool_choice=None):
        self.calls += 1
        assert timeout_seconds is not None
        assert tool_choice == "read_file"
        return self.responses.pop(0)


def test_native_tool_readiness_retries_non_tool_response_within_deadline() -> None:
    adapter = ProbeAdapter(
        [
            ModelResponse(text="Here is the policy summary", model_id="test"),
            ModelResponse(
                text="",
                model_id="test",
                tool_calls=(
                    ModelToolCall(
                        call_id="probe",
                        name="read_file",
                        arguments={"resource_id": "company_policy"},
                    ),
                ),
            ),
        ]
    )
    result = asyncio.run(
        verify_native_tool_call(adapter, create_default_registry().definitions(), timeout_seconds=2)
    )
    assert result is True
    assert adapter.calls == 2


def test_native_tool_readiness_stops_after_bounded_attempts() -> None:
    adapter = ProbeAdapter([ModelResponse(text="no call", model_id="test") for _ in range(3)])
    result = asyncio.run(
        verify_native_tool_call(adapter, create_default_registry().definitions(), timeout_seconds=2)
    )
    assert result is False
    assert adapter.calls == 3
