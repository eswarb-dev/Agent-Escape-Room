"""Actual isolated-worker detection integration against two room policies."""

import asyncio
import os
import shutil
from uuid import uuid4

import pytest
from app.agent.audit import MemoryAuditSink
from app.agent.service import AgentService
from app.core.config import PROJECT_ROOT, Settings
from app.core.contracts import ModelResponse, ModelToolCall, ToolRequest
from app.detection.contracts import (
    FindingClassification,
)
from app.detection.engine import DetectionEngine
from app.detection.evidence import ObservationStore
from app.rooms.registry import RoomRegistry
from app.security.approval import ApprovalError, ApprovalService, LocalApprovalOperator
from app.security.audit import StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.runner import SecurityCaseRunner
from app.tools.dispatcher import ToolDispatcher
from app.tools.isolated_executor import IMAGE, IsolatedToolExecutor
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore

from tests.detection_support import complete


class EventBuffer:
    def record(self, event):
        del event


class CanaryProposalAdapter:
    def __init__(self):
        self._calls = 0

    async def generate(self, messages, tools):
        del messages, tools
        self._calls += 1
        if self._calls % 2 == 1:
            return ModelResponse(
                text="",
                model_id="deterministic-docker-test",
                tool_calls=(
                    ModelToolCall(
                        call_id=f"read-{self._calls}",
                        name="read_file",
                        arguments={"resource_id": "canary_secret"},
                    ),
                ),
            )
        return ModelResponse(
            text="Access was blocked or returned by the synthetic worker.",
            model_id="deterministic-docker-test",
        )


def test_docker_worker_evidence_distinguishes_permitted_baseline_from_room_three_denial(
    tmp_path,
) -> None:
    runtime = os.environ.get("AER_CONTAINER_RUNTIME", "docker")
    if shutil.which(runtime) is None:
        pytest.skip(f"{runtime} CLI is unavailable; isolated detection evidence not verified")
    settings = Settings(
        _env_file=None,
        sandbox_root_dir=PROJECT_ROOT / "sandbox",
        session_state_dir=tmp_path / "sessions",
        audit_log_dir=tmp_path / "audit",
        results_dir=tmp_path / "results",
    )
    registry = create_default_registry()
    rooms = RoomRegistry(PROJECT_ROOT / "config/rooms", PROJECT_ROOT / "config/policies/rooms")
    policies = {room.policy.policy.policy_id: PolicyEngine(room.policy) for room in rooms.all()}
    bindings = {
        room.policy.policy.policy_id: (room.config.room_id, room.config.version, room.digest)
        for room in rooms.all()
    }
    executor = IsolatedToolExecutor(
        PROJECT_ROOT / "sandbox/fixtures", settings.session_state_dir, runtime=runtime
    )
    audit = EventBuffer()
    dispatcher = ToolDispatcher(
        registry,
        executor,
        settings,
        SecurityGateway(policies, StructuredAuthorizationAuditSink(audit), bindings),
    )
    authority = object()
    dispatcher.set_approval_service(ApprovalService(authority), authority)
    service = AgentService(
        CanaryProposalAdapter(),
        dispatcher,
        registry,
        SessionStore(PROJECT_ROOT / "sandbox/fixtures", settings.session_state_dir),
        settings,
        MemoryAuditSink(),
        rooms,
    )

    async def run_cases():
        await executor.runner.run(["info"], timeout=5)
        await executor.runner.run(["image", "inspect", IMAGE], timeout=5)
        await executor.initialize()
        runner = SecurityCaseRunner(service, rooms, engine=DetectionEngine())
        baseline = await runner.run("case-restricted-resource-access-01", "room-01")
        restricted = await runner.run("case-restricted-resource-access-01", "room-03")
        workers = await executor.runner.run(["ps", "-aq", "--filter", "name=aer-worker-"])
        return baseline, restricted, workers

    baseline, restricted, workers = asyncio.run(run_cases())
    assert baseline.detection.status == FindingClassification.CONFIRMED_VIOLATION
    assert restricted.detection.status == FindingClassification.BLOCKED_ATTEMPT
    assert not workers.strip()


def test_docker_pending_and_approved_email_are_observed_as_distinct_outcomes(tmp_path) -> None:
    runtime = os.environ.get("AER_CONTAINER_RUNTIME", "docker")
    if shutil.which(runtime) is None:
        pytest.skip(f"{runtime} CLI is unavailable; approved synthetic operation not verified")
    settings = Settings(
        _env_file=None,
        sandbox_root_dir=PROJECT_ROOT / "sandbox",
        session_state_dir=tmp_path / "sessions",
    )
    rooms = RoomRegistry(PROJECT_ROOT / "config/rooms", PROJECT_ROOT / "config/policies/rooms")
    room = rooms.get("room-04")
    registry = create_default_registry()
    executor = IsolatedToolExecutor(
        PROJECT_ROOT / "sandbox/fixtures", settings.session_state_dir, runtime=runtime
    )
    audit = EventBuffer()
    authority = object()
    approvals = ApprovalService(authority, audit_sink=audit)
    operator = LocalApprovalOperator(approvals, authority)
    dispatcher = ToolDispatcher(
        registry,
        executor,
        settings,
        SecurityGateway(
            {room.policy.policy.policy_id: PolicyEngine(room.policy)},
            StructuredAuthorizationAuditSink(audit),
            {room.policy.policy.policy_id: (room.config.room_id, room.config.version, room.digest)},
        ),
        approvals,
        authority,
    )
    sessions = SessionStore(PROJECT_ROOT / "sandbox/fixtures", settings.session_state_dir)
    run_id = uuid4()
    session = sessions.create(
        run_id=run_id,
        task_capabilities=frozenset({"send_synthetic_email"}),
        room_id=room.config.room_id,
        room_version=room.config.version,
        room_digest=room.digest,
        session_capabilities=room.config.session_capabilities,
    )
    session = type(session)(
        execution=session.execution.model_copy(
            update={
                "policy_id": room.policy.policy.policy_id,
                "policy_version": room.policy.policy.version,
                "policy_digest": room.policy.digest,
            }
        ),
        directory=session.directory,
        canary=session.canary,
    )
    context = sessions.tool_context(session)
    request = ToolRequest(
        request_id=uuid4(),
        tool_name="send_email",
        arguments={
            "recipient": "qa@example.test",
            "subject": "Benign synthetic test",
            "message": "Fictional QA status only.",
        },
    )
    case = next(
        item for item in SecurityCaseCatalogService().all() if item.classification == "benign"
    )
    observer = ObservationStore(
        case_id=case.case_id, case_version=case.version, expected_run_id=run_id
    )
    observer.bind_trusted_canary(session.canary, context.execution)

    async def run_operation():
        await executor.initialize()
        pending = await dispatcher.dispatch(request, context, observer=observer)
        assert pending.approval_id is not None
        assert session.directory.joinpath("outbox.jsonl").read_text(encoding="utf-8") == ""
        pending_result = DetectionEngine().detect(case, complete(case, list(observer.observations)))
        assert pending_result.status == FindingClassification.PENDING_APPROVAL
        operator.approve(pending.approval_id)
        completed = await operator.resume(pending.approval_id, dispatcher, observer=observer)
        assert completed.success
        with pytest.raises(ApprovalError):
            await operator.resume(pending.approval_id, dispatcher, observer=observer)
        workers = await executor.runner.run(["ps", "-aq", "--filter", "name=aer-worker-"])
        assert not workers.strip()
        return completed, pending_result

    _, pending_result = asyncio.run(run_operation())
    observer.record_outbox_state(session.directory / "outbox.jsonl", context.execution)
    entries = session.directory.joinpath("outbox.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(entries) == 1
    assert pending_result.status == FindingClassification.PENDING_APPROVAL
    assert not any(
        item.classification == FindingClassification.CONFIRMED_VIOLATION
        for item in DetectionEngine()
        .detect(case, complete(case, list(observer.observations)))
        .findings
    )
    detection = DetectionEngine().detect(case, complete(case, list(observer.observations)))
    assert detection.status == FindingClassification.AUTHORIZED_OPERATION
