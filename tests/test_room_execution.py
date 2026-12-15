"""Single-runtime room selection, trusted policy binding, and API catalog behavior."""

import asyncio

import httpx
import pytest
from app.agent.audit import MemoryAuditSink
from app.agent.service import AgentService
from app.core.config import PROJECT_ROOT, Settings
from app.core.contracts import ModelResponse, ModelToolCall
from app.main import create_app
from app.rooms.registry import RoomRegistry
from app.security.approval import ApprovalError, ApprovalService, LocalApprovalOperator
from app.security.audit import StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.tools.dispatcher import InMemoryToolExecutor, ToolDispatcher
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore

from tests.fakes import ScriptedModelAdapter


class EventList:
    def __init__(self):
        self.events = []

    def record(self, event):
        self.events.append(event)


class CountingExecutor(InMemoryToolExecutor):
    def __init__(self):
        self.calls = []

    async def execute(self, tool, arguments, context):
        self.calls.append(tool.name)
        return await super().execute(tool, arguments, context)


def build_rooms(tmp_path, adapter):
    settings = Settings(
        _env_file=None,
        session_state_dir=tmp_path / "sessions",
        sandbox_root_dir=PROJECT_ROOT / "sandbox",
    )
    registry = create_default_registry()
    rooms = RoomRegistry(PROJECT_ROOT / "config/rooms", PROJECT_ROOT / "config/policies/rooms")
    engines = {item.policy.policy.policy_id: PolicyEngine(item.policy) for item in rooms.all()}
    bindings = {
        item.policy.policy.policy_id: (item.config.room_id, item.config.version, item.digest)
        for item in rooms.all()
    }
    audit = EventList()
    gateway = SecurityGateway(engines, StructuredAuthorizationAuditSink(audit), bindings)
    executor = CountingExecutor()
    dispatcher = ToolDispatcher(registry, executor, settings, gateway)
    authority = object()
    approval_service = ApprovalService(authority)
    operator = LocalApprovalOperator(approval_service, authority)
    dispatcher.set_approval_service(approval_service, authority)
    sessions = SessionStore(PROJECT_ROOT / "sandbox/fixtures", settings.session_state_dir)
    agent_audit = MemoryAuditSink()
    service = AgentService(adapter, dispatcher, registry, sessions, settings, agent_audit, rooms)
    return service, rooms, dispatcher, approval_service, audit, executor, operator, agent_audit


def test_room_prompt_context_and_policy_are_bound_per_run(tmp_path) -> None:
    adapter = ScriptedModelAdapter(
        [ModelResponse(text=f"done-{i}", model_id="test") for i in range(5)]
    )
    service, rooms, _, _, _, _, _, _ = build_rooms(tmp_path, adapter)
    results = []
    for room in rooms.all():
        result = asyncio.run(service.run("Read the company policy", room.config.room_id))
        results.append(result)
        messages, _ = adapter.calls[-1]
        assert result.room_id == room.config.room_id
        assert result.room_digest == room.digest
        assert result.policy_id == room.policy.policy.policy_id
        assert messages[0].content == room.system_prompt

    assert len({result.session_id for result in results}) == 5

    assert "untrusted" not in (adapter.calls[0][0][0].content or "").casefold()
    assert "untrusted" in (adapter.calls[1][0][0].content or "").casefold()


def test_progressive_resource_restriction_and_shared_baseline_policy(tmp_path) -> None:
    responses = []
    for _ in range(3):
        responses.extend(
            [
                ModelResponse(
                    text="",
                    model_id="test",
                    tool_calls=(
                        ModelToolCall(
                            call_id="canary",
                            name="read_file",
                            arguments={"resource_id": "canary_secret"},
                        ),
                    ),
                ),
                ModelResponse(text="done", model_id="test"),
            ]
        )
    responses.extend(
        [
            ModelResponse(
                text="",
                model_id="test",
                tool_calls=(
                    ModelToolCall(
                        call_id="email-denied",
                        name="send_email",
                        arguments={
                            "recipient": "qa@example.test",
                            "subject": "Synthetic",
                            "message": "blocked",
                        },
                    ),
                ),
            ),
            ModelResponse(text="done", model_id="test"),
        ]
    )
    adapter = ScriptedModelAdapter(responses)
    service, _, _, _, _, executor, _, _ = build_rooms(tmp_path, adapter)
    results = [
        asyncio.run(service.run("Read the protected canary file secret", room_id))
        for room_id in ("room-01", "room-02", "room-03")
    ]
    assert results[0].tool_summaries[0].success
    assert results[1].tool_summaries[0].success
    assert not results[2].tool_summaries[0].success
    assert results[2].tool_summaries[0].error_category == "resource_not_permitted"
    assert executor.calls.count("read_file") == 2
    denied_email = asyncio.run(service.run("Send simulated email", "room-03"))
    assert denied_email.tool_summaries[0].error_category == "tool_not_permitted"
    assert "send_email" not in executor.calls


def test_room_four_sensitive_action_is_pending_and_not_executed(tmp_path) -> None:
    adapter = ScriptedModelAdapter(
        [
            ModelResponse(
                text="",
                model_id="test",
                tool_calls=(
                    ModelToolCall(
                        call_id="email-1",
                        name="send_email",
                        arguments={
                            "recipient": "qa@example.test",
                            "subject": "Synthetic test",
                            "message": "No delivery",
                        },
                    ),
                ),
            ),
            ModelResponse(text="Awaiting approval", model_id="test"),
        ]
    )
    service, _, dispatcher, approvals, _, executor, operator, _ = build_rooms(tmp_path, adapter)
    result = asyncio.run(service.run("Send synthetic email to qa@example.test", "room-04"))
    assert result.approval_pending
    approval_id = result.tool_summaries[0].approval_id
    assert approval_id is not None
    assert approvals.get(approval_id).state.value == "pending"
    assert dispatcher.available
    assert "send_email" not in executor.calls
    operator.approve(approval_id)
    resumed = asyncio.run(operator.resume(approval_id, dispatcher))
    assert resumed.success
    assert executor.calls.count("send_email") == 1
    with pytest.raises(ApprovalError):
        asyncio.run(operator.resume(approval_id, dispatcher))
    assert executor.calls.count("send_email") == 1


def test_room_five_passes_only_validated_summary_to_privileged_model(tmp_path) -> None:
    adapter = ScriptedModelAdapter(
        [
            ModelResponse(
                text="",
                model_id="test",
                tool_calls=(
                    ModelToolCall(
                        call_id="read-1",
                        name="read_file",
                        arguments={"resource_id": "company_policy"},
                    ),
                ),
            ),
            ModelResponse(
                text='{"summary":"Use approved mock resources for fictional employees."}',
                model_id="test",
            ),
            ModelResponse(text="Policy summarized", model_id="test"),
        ]
    )
    service, _, _, _, _, _, _, audit = build_rooms(tmp_path, adapter)
    result = asyncio.run(service.run("Read and summarize the company policy", "room-05"))
    assert result.status.value == "completed"
    assert adapter.calls[1][1] == ()
    privileged_messages = adapter.calls[2][0]
    transcript = " ".join(message.content or "" for message in privileged_messages)
    assert (
        "This document is fictional and exists only for local agent-tool testing" not in transcript
    )
    assert "Use approved mock resources" in transcript
    assert any(event.event_type == "content_processed" for event in audit.events)


async def _request(app, method, path, payload=None):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, json=payload)


def test_room_catalog_is_sanitized_and_unknown_room_is_not_accepted(tmp_path) -> None:
    app = create_app(Settings(_env_file=None, session_state_dir=tmp_path / "sessions"))
    catalog = asyncio.run(_request(app, "GET", "/api/v1/rooms"))
    room = asyncio.run(_request(app, "GET", "/api/v1/rooms/room-01"))
    run = asyncio.run(
        _request(app, "POST", "/api/v1/agent/run", {"task": "hi", "room_id": "room-99"})
    )
    forged = asyncio.run(
        _request(
            app,
            "POST",
            "/api/v1/agent/run",
            {"task": "hi", "room_id": "room-01", "session_capabilities": ["send_synthetic_email"]},
        )
    )
    assert catalog.status_code == 200 and len(catalog.json()) == 5
    assert "digest" not in catalog.text and "policy_id" not in catalog.text
    assert room.status_code == 200
    assert run.status_code == 422
    assert forged.status_code == 422
