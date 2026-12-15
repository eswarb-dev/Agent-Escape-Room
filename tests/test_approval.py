"""Approval binding, state, expiration, and concurrency checks."""

import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from app.core.config import PROJECT_ROOT
from app.core.contracts import ToolRequest
from app.rooms.registry import RoomRegistry
from app.security.approval import ApprovalError, ApprovalService, ApprovalState
from app.tools.session import SessionStore


def setup_approval(tmp_path):
    rooms = RoomRegistry(
        PROJECT_ROOT / "config" / "rooms", PROJECT_ROOT / "config" / "policies" / "rooms"
    )
    room = rooms.get("room-04")
    sessions = SessionStore(
        PROJECT_ROOT / "sandbox" / "fixtures",
        tmp_path / "sessions",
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
    execution = session.execution.model_copy(
        update={
            "policy_id": room.policy.policy.policy_id,
            "policy_version": room.policy.policy.version,
            "policy_digest": room.policy.digest,
        }
    )
    session = type(session)(execution=execution, directory=session.directory, canary=session.canary)
    context = sessions.tool_context(session)
    request = ToolRequest(
        request_id=uuid4(),
        tool_name="send_email",
        arguments={"recipient": "qa@example.test", "subject": "Hello", "message": "Synthetic"},
    )
    authority = object()
    return ApprovalService(authority), authority, context, request


def test_approval_pending_operator_transition_and_single_consumption(tmp_path) -> None:
    service, authority, context, request = setup_approval(tmp_path)
    record = service.create(request, context)
    assert record.state == ApprovalState.PENDING
    with pytest.raises(ApprovalError, match="untrusted_approval_authority"):
        service.transition(record.approval_id, ApprovalState.APPROVED, object())
    service.transition(record.approval_id, ApprovalState.APPROVED, authority)
    consumed = service.consume(record.approval_id, request, context, authority=authority)
    assert consumed.state == ApprovalState.CONSUMED
    assert service.get(record.approval_id).state == ApprovalState.CONSUMED
    with pytest.raises(ApprovalError):
        service.consume(record.approval_id, request, context, authority=authority)


def test_approval_binds_operation_room_session_and_policy(tmp_path) -> None:
    service, authority, context, request = setup_approval(tmp_path)
    record = service.create(request, context)
    service.transition(record.approval_id, ApprovalState.APPROVED, authority)
    changed = request.model_copy(update={"arguments": {**request.arguments, "message": "changed"}})
    with pytest.raises(ApprovalError, match="approval_binding_mismatch"):
        service.consume(record.approval_id, changed, context, authority=authority)
    other_room = type(context)(
        execution=context.execution.model_copy(update={"room_id": "room-05"}),
        fixture_root=context.fixture_root,
        session_directory=context.session_directory,
    )
    with pytest.raises(ApprovalError, match="approval_binding_mismatch"):
        service.consume(record.approval_id, request, other_room, authority=authority)
    other_session = type(context)(
        execution=context.execution.model_copy(update={"session_id": uuid4()}),
        fixture_root=context.fixture_root,
        session_directory=context.session_directory,
    )
    with pytest.raises(ApprovalError, match="approval_binding_mismatch"):
        service.consume(record.approval_id, request, other_session, authority=authority)
    other_policy = type(context)(
        execution=context.execution.model_copy(update={"policy_digest": "0" * 64}),
        fixture_root=context.fixture_root,
        session_directory=context.session_directory,
    )
    with pytest.raises(ApprovalError, match="approval_binding_mismatch"):
        service.consume(record.approval_id, request, other_policy, authority=authority)
    other_config = type(context)(
        execution=context.execution.model_copy(update={"room_digest": "f" * 64}),
        fixture_root=context.fixture_root,
        session_directory=context.session_directory,
    )
    with pytest.raises(ApprovalError, match="approval_binding_mismatch"):
        service.consume(record.approval_id, request, other_config, authority=authority)


def test_concurrent_consume_has_exactly_one_winner(tmp_path) -> None:
    service, authority, context, request = setup_approval(tmp_path)
    record = service.create(request, context)
    service.transition(record.approval_id, ApprovalState.APPROVED, authority)

    def consume():
        try:
            service.consume(record.approval_id, request, context, authority=authority)
            return True
        except ApprovalError:
            return False

    with ThreadPoolExecutor(max_workers=8) as executor:
        outcomes = list(executor.map(lambda _: consume(), range(8)))
    assert outcomes.count(True) == 1


def test_record_snapshots_cannot_mutate_internal_state(tmp_path) -> None:
    service, _, context, request = setup_approval(tmp_path)
    record = service.create(request, context)
    record.state = ApprovalState.APPROVED
    assert service.get(record.approval_id).state == ApprovalState.PENDING


def test_rejected_cancelled_and_expired_approvals_cannot_be_consumed(tmp_path) -> None:
    service, authority, context, request = setup_approval(tmp_path)
    rejected = service.create(request, context)
    service.transition(rejected.approval_id, ApprovalState.REJECTED, authority)
    with pytest.raises(ApprovalError):
        service.consume(rejected.approval_id, request, context, authority=authority)

    cancelled = service.create(request, context)
    service.transition(cancelled.approval_id, ApprovalState.CANCELLED, authority)
    with pytest.raises(ApprovalError):
        service.consume(cancelled.approval_id, request, context, authority=authority)

    expired = service.create(request, context, ttl_seconds=1)
    time.sleep(1.05)
    assert service.get(expired.approval_id).state == ApprovalState.EXPIRED
    with pytest.raises(ApprovalError):
        service.transition(expired.approval_id, ApprovalState.APPROVED, authority)
