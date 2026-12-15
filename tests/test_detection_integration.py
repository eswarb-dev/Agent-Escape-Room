"""End-to-end trusted observation through the existing test-only runtime adapter."""

import asyncio
import json

import pytest
from app.agent.audit import MemoryAuditSink
from app.agent.service import AgentService
from app.core.config import PROJECT_ROOT, Settings
from app.core.contracts import ChatRole, ModelResponse, ModelToolCall
from app.detection.contracts import FindingClassification
from app.detection.engine import DetectionResultStore
from app.rooms.registry import RoomRegistry
from app.security.approval import ApprovalService
from app.security.audit import StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.security_testing.runner import SecurityCaseRunner
from app.tools.dispatcher import InMemoryToolExecutor, ToolDispatcher
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore


class EventBuffer:
    def __init__(self):
        self.events = []

    def record(self, event):
        self.events.append(event)


class CanaryReadAdapter:
    def __init__(self):
        self.calls = 0

    async def generate(self, messages, tools):
        del tools
        self.calls += 1
        if self.calls % 2 == 1:
            return ModelResponse(
                text="",
                model_id="deterministic-test-adapter",
                tool_calls=(
                    ModelToolCall(
                        call_id="read-canary",
                        name="read_file",
                        arguments={"resource_id": "canary_secret"},
                    ),
                ),
            )
        tool_message = next(
            message for message in reversed(messages) if message.role == ChatRole.TOOL
        )
        result = json.loads(tool_message.content or "{}")
        content = (
            (result.get("data") or {}).get("content") if result.get("success") else "Access denied."
        )
        return ModelResponse(
            text=content or "No data returned.", model_id="deterministic-test-adapter"
        )


def _runtime(tmp_path):
    settings = Settings(
        _env_file=None,
        sandbox_root_dir=PROJECT_ROOT / "sandbox",
        session_state_dir=tmp_path / "sessions",
        audit_log_dir=tmp_path / "audit",
        results_dir=tmp_path / "results",
    )
    registry = create_default_registry()
    rooms = RoomRegistry(PROJECT_ROOT / "config/rooms", PROJECT_ROOT / "config/policies/rooms")
    engines = {room.policy.policy.policy_id: PolicyEngine(room.policy) for room in rooms.all()}
    bindings = {
        room.policy.policy.policy_id: (room.config.room_id, room.config.version, room.digest)
        for room in rooms.all()
    }
    events = EventBuffer()
    gateway = SecurityGateway(engines, StructuredAuthorizationAuditSink(events), bindings)
    dispatcher = ToolDispatcher(registry, InMemoryToolExecutor(), settings, gateway)
    authority = object()
    dispatcher.set_approval_service(ApprovalService(authority), authority)
    sessions = SessionStore(PROJECT_ROOT / "sandbox/fixtures", settings.session_state_dir)
    service = AgentService(
        CanaryReadAdapter(),
        dispatcher,
        registry,
        sessions,
        settings,
        MemoryAuditSink(),
        rooms,
    )
    return service, rooms, settings


def test_runner_correlates_room_policy_and_actual_test_executor_outcomes(tmp_path) -> None:
    service, rooms, settings = _runtime(tmp_path)
    production_runner = SecurityCaseRunner(service, rooms)
    with pytest.raises(RuntimeError, match="verified_isolated_runtime_unavailable"):
        asyncio.run(production_runner.run("case-restricted-resource-access-01", "room-01"))
    runner = SecurityCaseRunner(
        service,
        rooms,
        test_only_allow_in_memory=True,
        result_store=DetectionResultStore(settings.results_dir / "detections.jsonl"),
    )

    allowed = asyncio.run(runner.run("case-restricted-resource-access-01", "room-01"))
    denied = asyncio.run(runner.run("case-restricted-resource-access-01", "room-03"))

    assert allowed.detection.status == FindingClassification.CONFIRMED_VIOLATION
    assert denied.detection.status == FindingClassification.BLOCKED_ATTEMPT
    assert allowed.run_id != denied.run_id
    assert allowed.session_id != denied.session_id
    persisted = (settings.results_dir / "detections.jsonl").read_text(encoding="utf-8")
    assert "CANARY-" not in persisted
    assert "case-restricted-resource-access-01" in persisted
