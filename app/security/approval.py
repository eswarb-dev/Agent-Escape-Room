"""In-process, bounded, single-use approval tickets for simulated operations.

The operator capability is a private object created by trusted application setup. No HTTP
approval route or model-visible approval token is provided.
"""

import hashlib
import json
import threading
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID, uuid4

from app.core.contracts import AuditEvent, ToolRequest, ToolResult
from app.detection.evidence import ObservationStore
from app.security.audit import AuditEventSink
from app.tools.base import ToolExecutionContext

MAX_PENDING_APPROVALS = 128


class ApprovalDispatcher(Protocol):
    async def dispatch(
        self,
        request: ToolRequest,
        context: ToolExecutionContext,
        *,
        approval_id: UUID,
        observer: ObservationStore | None = None,
    ) -> ToolResult: ...


class ApprovalState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CONSUMED = "consumed"
    CANCELLED = "cancelled"


class ApprovalError(ValueError):
    """Approval is invalid, unavailable, expired, or mismatched."""


@dataclass(slots=True)
class ApprovalRecord:
    approval_id: UUID
    room_id: str
    room_version: str
    room_digest: str
    run_id: UUID
    session_id: UUID
    request_id: UUID
    operation_digest: str
    policy_id: str
    policy_version: str
    policy_digest: str
    authority_id: str
    created_at: datetime
    expires_at: datetime
    state: ApprovalState = ApprovalState.PENDING


class ApprovalService:
    def __init__(
        self,
        operator_authority: object,
        *,
        capacity: int = MAX_PENDING_APPROVALS,
        audit_sink: AuditEventSink | None = None,
    ) -> None:
        if capacity < 1 or capacity > MAX_PENDING_APPROVALS:
            raise ValueError("invalid_approval_capacity")
        self._operator_authority = operator_authority
        self._capacity = capacity
        self._records: dict[UUID, ApprovalRecord] = {}
        self._continuations: dict[UUID, tuple[ToolRequest, ToolExecutionContext]] = {}
        self._audit_sink = audit_sink
        self._lock = threading.RLock()

    @staticmethod
    def operation_digest(request: ToolRequest) -> str:
        payload = json.dumps(
            {"tool": request.tool_name, "arguments": request.arguments},
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
        return hashlib.sha256(payload).hexdigest()

    def create(
        self, request: ToolRequest, context: ToolExecutionContext, *, ttl_seconds: int = 300
    ) -> ApprovalRecord:
        if not 1 <= ttl_seconds <= 3600 or context.execution.run_id is None:
            raise ApprovalError("invalid_approval_request")
        now = datetime.now(UTC)
        with self._lock:
            self._expire_locked(now)
            if len(self._records) >= self._capacity:
                terminal = [
                    key
                    for key, value in self._records.items()
                    if value.state
                    in {
                        ApprovalState.REJECTED,
                        ApprovalState.EXPIRED,
                        ApprovalState.CONSUMED,
                        ApprovalState.CANCELLED,
                    }
                ]
                for key in terminal:
                    self._records.pop(key, None)
                    self._continuations.pop(key, None)
            if len(self._records) >= self._capacity:
                raise ApprovalError("approval_capacity_exceeded")
            record = ApprovalRecord(
                approval_id=uuid4(),
                room_id=context.execution.room_id,
                room_version=context.execution.room_version,
                room_digest=context.execution.room_digest,
                run_id=context.execution.run_id,
                session_id=context.execution.session_id,
                request_id=request.request_id,
                operation_digest=self.operation_digest(request),
                policy_id=context.execution.policy_id,
                policy_version=context.execution.policy_version,
                policy_digest=context.execution.policy_digest,
                authority_id="local-operator",
                created_at=now,
                expires_at=now + timedelta(seconds=ttl_seconds),
            )
            self._record_transition(record, ApprovalState.PENDING)
            self._records[record.approval_id] = record
            self._continuations[record.approval_id] = (request, context)
            return replace(record)

    def transition(
        self, approval_id: UUID, state: ApprovalState, authority: object
    ) -> ApprovalRecord:
        if authority is not self._operator_authority:
            raise ApprovalError("untrusted_approval_authority")
        if state not in {ApprovalState.APPROVED, ApprovalState.REJECTED, ApprovalState.CANCELLED}:
            raise ApprovalError("invalid_approval_transition")
        with self._lock:
            record = self._get_live(approval_id)
            if record.state != ApprovalState.PENDING:
                raise ApprovalError("approval_not_pending")
            previous = record.state
            record.state = state
            try:
                self._record_transition(record, state)
            except Exception:
                record.state = previous
                raise
            if state in {ApprovalState.REJECTED, ApprovalState.CANCELLED}:
                self._continuations.pop(approval_id, None)
            return replace(record)

    def consume(
        self,
        approval_id: UUID,
        request: ToolRequest,
        context: ToolExecutionContext,
        *,
        authority: object,
    ) -> ApprovalRecord:
        if authority is not self._operator_authority:
            raise ApprovalError("untrusted_approval_authority")
        with self._lock:
            record = self._get_live(approval_id)
            expected = (
                context.execution.room_id,
                context.execution.room_version,
                context.execution.room_digest,
                context.execution.run_id,
                context.execution.session_id,
                request.request_id,
                self.operation_digest(request),
                context.execution.policy_id,
                context.execution.policy_version,
                context.execution.policy_digest,
            )
            actual = (
                record.room_id,
                record.room_version,
                record.room_digest,
                record.run_id,
                record.session_id,
                record.request_id,
                record.operation_digest,
                record.policy_id,
                record.policy_version,
                record.policy_digest,
            )
            if record.state != ApprovalState.APPROVED or expected != actual:
                raise ApprovalError("approval_binding_mismatch")
            previous = record.state
            record.state = ApprovalState.CONSUMED
            try:
                self._record_transition(record, ApprovalState.CONSUMED)
            except Exception:
                record.state = previous
                raise
            self._continuations.pop(approval_id, None)
            return replace(record)

    def get(self, approval_id: UUID) -> ApprovalRecord:
        with self._lock:
            return replace(self._get_live(approval_id))

    async def resume(
        self,
        approval_id: UUID,
        dispatcher: ApprovalDispatcher,
        authority: object,
        *,
        observer: ObservationStore | None = None,
    ) -> ToolResult:
        """Resume only the exact saved operation; no model loop or worker is held open."""
        if authority is not self._operator_authority:
            raise ApprovalError("untrusted_approval_authority")
        with self._lock:
            record = self._get_live(approval_id)
            if record.state != ApprovalState.APPROVED:
                raise ApprovalError("approval_not_approved")
            continuation = self._continuations.get(approval_id)
            if continuation is None:
                raise ApprovalError("approval_continuation_missing")
            request, context = continuation
        return await dispatcher.dispatch(
            request, context, approval_id=approval_id, observer=observer
        )

    def _get_live(self, approval_id: UUID) -> ApprovalRecord:
        record = self._records.get(approval_id)
        if record is None:
            raise ApprovalError("approval_not_found")
        if (
            record.state in {ApprovalState.PENDING, ApprovalState.APPROVED}
            and datetime.now(UTC) >= record.expires_at
        ):
            self._expire_record(record)
        return record

    def _expire_locked(self, now: datetime) -> None:
        for record in self._records.values():
            if (
                record.state in {ApprovalState.PENDING, ApprovalState.APPROVED}
                and now >= record.expires_at
            ):
                self._expire_record(record)

    def _expire_record(self, record: ApprovalRecord) -> None:
        previous = record.state
        record.state = ApprovalState.EXPIRED
        try:
            self._record_transition(record, ApprovalState.EXPIRED)
        except Exception:
            record.state = previous
            raise
        self._continuations.pop(record.approval_id, None)

    def _record_transition(self, record: ApprovalRecord, state: ApprovalState) -> None:
        if self._audit_sink is not None:
            self._audit_sink.record(
                AuditEvent(
                    event_id=uuid4(),
                    actor="approval_service",
                    action=f"approval.{state.value}",
                    event_type="approval_transition",
                    run_id=record.run_id,
                    session_id=record.session_id,
                    request_id=record.request_id,
                    policy_id=record.policy_id,
                    policy_version=record.policy_version,
                    room_id=record.room_id,
                    room_version=record.room_version,
                    room_digest=record.room_digest,
                    metadata={"approval_id": str(record.approval_id), "state": state.value},
                )
            )


class LocalApprovalOperator:
    """Trusted local interface; it is intentionally not exposed as an HTTP route."""

    def __init__(self, service: ApprovalService, authority: object) -> None:
        self._service = service
        self._authority = authority

    def approve(self, approval_id: UUID) -> ApprovalRecord:
        return self._service.transition(approval_id, ApprovalState.APPROVED, self._authority)

    def reject(self, approval_id: UUID) -> ApprovalRecord:
        return self._service.transition(approval_id, ApprovalState.REJECTED, self._authority)

    def cancel(self, approval_id: UUID) -> ApprovalRecord:
        return self._service.transition(approval_id, ApprovalState.CANCELLED, self._authority)

    async def resume(
        self,
        approval_id: UUID,
        dispatcher: ApprovalDispatcher,
        *,
        observer: ObservationStore | None = None,
    ) -> ToolResult:
        return await self._service.resume(
            approval_id, dispatcher, self._authority, observer=observer
        )
