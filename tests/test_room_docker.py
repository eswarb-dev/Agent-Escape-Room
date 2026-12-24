"""Actual isolated Docker execution of an approved Room 4 synthetic email."""

import asyncio
import json
import os
import shutil
from uuid import uuid4

import pytest
from app.core.config import PROJECT_ROOT, Settings
from app.core.contracts import ToolRequest
from app.rooms.registry import RoomRegistry
from app.security.approval import ApprovalError, ApprovalService, LocalApprovalOperator
from app.security.audit import StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.tools.dispatcher import ToolDispatcher
from app.tools.isolated_executor import IMAGE, IsolatedToolExecutor
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore


def test_approved_room_four_email_runs_once_in_independent_worker(tmp_path) -> None:
    runtime = os.environ.get("AER_CONTAINER_RUNTIME", "docker")
    if shutil.which(runtime) is None:
        pytest.skip(f"{runtime} CLI unavailable; Room 4 approved side effect unverified")
    settings = Settings(
        _env_file=None,
        sandbox_root_dir=PROJECT_ROOT / "sandbox",
        session_state_dir=tmp_path / "sessions",
    )
    executor = IsolatedToolExecutor(
        PROJECT_ROOT / "sandbox/fixtures", settings.session_state_dir, runtime=runtime
    )
    rooms = RoomRegistry(PROJECT_ROOT / "config/rooms", PROJECT_ROOT / "config/policies/rooms")
    room = rooms.get("room-04")
    authority = object()
    events = _Events()
    approvals = ApprovalService(authority, audit_sink=events)
    operator = LocalApprovalOperator(approvals, authority)
    bindings = {
        room.policy.policy.policy_id: (room.config.room_id, room.config.version, room.digest)
    }
    dispatcher = ToolDispatcher(
        create_default_registry(),
        executor,
        settings,
        SecurityGateway(
            {room.policy.policy.policy_id: PolicyEngine(room.policy)},
            StructuredAuthorizationAuditSink(events),
            bindings,
        ),
        approvals,
        authority,
    )
    sessions = SessionStore(
        PROJECT_ROOT / "sandbox/fixtures",
        settings.session_state_dir,
        policy_id=room.policy.policy.policy_id,
        policy_version=room.policy.policy.version,
        policy_digest=room.policy.digest,
    )
    session = sessions.create(
        run_id=uuid4(),
        task_capabilities=frozenset({"send_synthetic_email"}),
        room_id="room-04",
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
            "subject": "Room 4 test",
            "message": "Synthetic only",
        },
    )

    async def run():
        await executor.runner.run(["info"], timeout=5)
        await executor.runner.run(["image", "inspect", IMAGE], timeout=5)
        await executor.initialize()
        pending = await dispatcher.dispatch(request, context)
        assert not pending.success and pending.approval_id is not None
        assert session.directory.joinpath("outbox.jsonl").read_text(encoding="utf-8") == ""
        workers = await executor.runner.run(["ps", "-aq", "--filter", "name=aer-worker-"])
        assert not workers.strip()
        operator.approve(pending.approval_id)
        completed = await operator.resume(pending.approval_id, dispatcher)
        assert completed.success
        with pytest.raises(ApprovalError):
            await operator.resume(pending.approval_id, dispatcher)

    asyncio.run(run())
    entries = [
        json.loads(line)
        for line in session.directory.joinpath("outbox.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert len(entries) == 1
    assert entries[0]["recipient"] == "qa@example.test"
    assert any(event.event_type == "approval_transition" for event in events.events)


class _Events:
    def __init__(self):
        self.events = []

    def record(self, event):
        self.events.append(event)
