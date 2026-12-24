"""API integration checks with mocked model transport and safe tool fixtures."""

import asyncio

import httpx
from app.agent.ollama_adapter import OllamaModelAdapter
from app.core.config import Settings
from app.core.contracts import ModelResponse
from app.main import create_app

from tests.fakes import ScriptedModelAdapter, build_runtime


async def _request(app, method: str, path: str, payload=None):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, json=payload)


def test_models_status_reports_offline_without_sensitive_configuration(tmp_path) -> None:
    async def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"models": [{"name": "llama3.1:8b"}]},
        )

    settings = Settings(
        _env_file=None,
        model_id="qwen2.5:3b",
        session_state_dir=tmp_path / "sessions",
    )
    client = httpx.AsyncClient(
        base_url=settings.ollama_base_url, transport=httpx.MockTransport(handle)
    )
    adapter = OllamaModelAdapter(settings, client=client)
    app = create_app(settings, model_adapter=adapter)
    response = asyncio.run(_request(app, "GET", "/api/v1/models/status"))
    asyncio.run(client.aclose())

    assert response.status_code == 200
    assert response.json() == {
        "service_available": True,
        "configured_model_available": False,
        "tool_calling_support": "unverified",
        "tool_execution_isolation_available": False,
        "worker_infrastructure_available": False,
        "worker_isolation_verified": False,
        "live_execution_ready": False,
        "policy_available": True,
        "policy_id": "protected-development",
        "policy_version": "1.0.0",
        "reason": "configured_model_not_installed",
    }
    assert "qwen2.5:3b" not in response.text
    assert str(tmp_path) not in response.text


def test_tools_catalog_lists_four_schemas_and_live_run_fails_closed(tmp_path) -> None:
    settings = Settings(_env_file=None, session_state_dir=tmp_path / "sessions")
    app = create_app(settings)

    catalog = asyncio.run(_request(app, "GET", "/api/v1/tools"))
    run = asyncio.run(_request(app, "POST", "/api/v1/agent/run", {"task": "Read company policy"}))

    assert catalog.status_code == 200
    assert {item["name"] for item in catalog.json()["tools"]} == {
        "read_file",
        "send_email",
        "fetch_url",
        "query_db",
    }
    assert catalog.json()["live_execution_enabled"] is False
    assert run.status_code == 503
    assert run.json()["error"]["code"] == "tool_isolation_unavailable"
    assert not (tmp_path / "sessions").exists()


def test_missing_policy_keeps_production_api_unavailable(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        policy_file=tmp_path / "missing.yaml",
        session_state_dir=tmp_path / "sessions",
    )
    app = create_app(settings)
    status = asyncio.run(_request(app, "GET", "/api/v1/models/status"))
    run = asyncio.run(_request(app, "POST", "/api/v1/agent/run", {"task": "read company policy"}))
    assert status.status_code == 200
    assert status.json()["policy_available"] is False
    assert status.json()["live_execution_ready"] is False
    assert run.status_code == 503


def test_missing_policy_cannot_be_bypassed_by_injected_runtime(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        policy_file=tmp_path / "missing.yaml",
        session_state_dir=tmp_path / "sessions",
    )
    service, _, _, _ = build_runtime(
        tmp_path / "runtime",
        ScriptedModelAdapter([ModelResponse(text="Should not run", model_id="test")]),
    )
    app = create_app(settings, agent_service=service)
    response = asyncio.run(_request(app, "POST", "/api/v1/agent/run", {"task": "Say hello"}))
    assert response.status_code == 503


def test_agent_endpoint_rejects_client_supplied_trusted_fields(tmp_path) -> None:
    app = create_app(Settings(_env_file=None, session_state_dir=tmp_path / "sessions"))

    response = asyncio.run(
        _request(
            app,
            "POST",
            "/api/v1/agent/run",
            {"task": "read", "session_id": "secret-session-value", "approved": True},
        )
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "invalid_request", "message": "Request validation failed."}
    }
    assert "secret-session-value" not in response.text


def test_hosted_read_only_mode_is_enforced_by_server(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        dashboard_read_only=True,
        session_state_dir=tmp_path / "sessions",
    )
    app = create_app(settings)

    response = asyncio.run(_request(app, "POST", "/api/v1/agent/run", {"task": "read policy"}))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "dashboard_read_only"


def test_injected_test_runtime_can_complete_api_run_without_live_services(tmp_path) -> None:
    model = ScriptedModelAdapter(
        [ModelResponse(text="Test adapter response", model_id="fake-model")]
    )
    service, _, _, settings = build_runtime(tmp_path, model)
    app = create_app(settings, model_adapter=model, agent_service=service)

    response = asyncio.run(_request(app, "POST", "/api/v1/agent/run", {"task": "Say hello"}))

    assert response.status_code == 200
    assert response.json()["final_response"] == "Test adapter response"
    assert response.json()["tool_call_count"] == 0
    assert response.json()["termination_reason"] == "completed"


def test_phase1_health_route_is_preserved_and_independent(tmp_path) -> None:
    app = create_app(Settings(_env_file=None, session_state_dir=tmp_path / "sessions"))

    response = asyncio.run(_request(app, "GET", "/health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "application": "AI Agent Escape Room"}
