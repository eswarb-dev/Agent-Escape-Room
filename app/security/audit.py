"""Typed authorization audit interface with fail-closed recording."""

import json
import os
import threading
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from app.core.contracts import AuditEvent, AuthorizationResult, ToolRequest
from app.tools.base import ToolExecutionContext


class AuditEventSink(Protocol):
    def record(self, event: AuditEvent) -> None: ...


class AuthorizationAuditSink(Protocol):
    def record_authorization(self, result: AuthorizationResult, *, status: str) -> None: ...

    def record_execution(
        self,
        request: ToolRequest,
        context: ToolExecutionContext,
        *,
        status: str,
        duration_ms: int,
        policy_id: str,
        policy_version: str,
    ) -> None: ...


class StructuredAuthorizationAuditSink:
    def __init__(self, event_sink: AuditEventSink) -> None:
        self._sink = event_sink

    def record_authorization(self, result: AuthorizationResult, *, status: str) -> None:
        event = AuditEvent(
            event_id=result.decision_id,
            occurred_at=result.occurred_at,
            actor="security_gateway",
            action=f"authorization.{result.decision.value}",
            event_type="authorization_decision",
            decision=result.decision,
            request_id=result.request_id,
            run_id=result.run_id,
            session_id=result.session_id,
            tool_name=result.tool_name,
            tool_status=status,
            error_category=result.reason_code,
            metadata={"policy_id": result.policy_id, "policy_version": result.policy_version},
            policy_id=result.policy_id,
            policy_version=result.policy_version,
            room_id=result.room_id,
            room_version=result.room_version,
            room_digest=result.room_digest or None,
            decision_id=result.decision_id,
        )
        self._sink.record(event)

    def record_execution(
        self,
        request: ToolRequest,
        context: ToolExecutionContext,
        *,
        status: str,
        duration_ms: int,
        policy_id: str,
        policy_version: str,
    ) -> None:
        event = AuditEvent(
            event_id=uuid4(),
            actor="tool_dispatcher",
            action="tool.execution",
            event_type="tool_execution",
            request_id=request.request_id,
            run_id=context.execution.run_id,
            session_id=context.execution.session_id,
            tool_name=request.tool_name,
            tool_status=status,
            duration_ms=duration_ms,
            policy_id=policy_id,
            policy_version=policy_version,
            room_id=context.execution.room_id,
            room_version=context.execution.room_version,
            room_digest=context.execution.room_digest or None,
        )
        self._sink.record(event)


class BoundedJsonlAuditSink:
    """Thread-safe append-only local event sink with a bounded file size."""

    def __init__(self, path: Path, *, max_bytes: int = 8_388_608) -> None:
        self.path = path
        self.max_bytes = max_bytes
        self._lock = threading.Lock()

    def record(self, event: AuditEvent) -> None:
        payload = (json.dumps(event.model_dump(mode="json"), separators=(",", ":")) + "\n").encode()
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            current = self.path.stat().st_size if self.path.exists() else 0
            if current + len(payload) > self.max_bytes:
                raise OSError("audit_capacity_exceeded")
            with self.path.open("ab") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
