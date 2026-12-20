"""Bounded, thread-safe in-memory observations; persistent records stay sanitized."""

import json
import re
from collections.abc import Mapping
from pathlib import Path
from threading import Lock
from uuid import UUID

from app.core.contracts import ExecutionContext, ToolRequest
from app.detection.contracts import (
    ObservationChannel,
    TrustedObservation,
)
from app.tools.base import ToolExecutionContext

MAX_OBSERVATIONS = 512


class ObservationStore:
    """Per-run evidence collector. It never stores raw tool arguments or secret values."""

    def __init__(
        self,
        *,
        case_id: str,
        case_version: str,
        expected_run_id: UUID,
        max_observations: int = MAX_OBSERVATIONS,
    ) -> None:
        self.case_id = case_id
        self.case_version = case_version
        self.expected_run_id = expected_run_id
        self.max_observations = max_observations
        self._items: list[TrustedObservation] = []
        self._lock = Lock()
        self.failed = False
        self._trusted_canary: str | None = None
        self._trusted_session_id: UUID | None = None

    def bind_trusted_canary(self, canary: str, context: ExecutionContext) -> None:
        """Bind the secret marker from trusted session initialization exactly once."""
        if (
            context.run_id != self.expected_run_id
            or re.fullmatch(r"CANARY-[A-F0-9]{64}", canary) is None
        ):
            self.failed = True
            return
        with self._lock:
            if self._trusted_canary is not None and (
                self._trusted_canary != canary or self._trusted_session_id != context.session_id
            ):
                self.failed = True
                return
            self._trusted_canary = canary
            self._trusted_session_id = context.session_id

    @property
    def observations(self) -> tuple[TrustedObservation, ...]:
        with self._lock:
            return tuple(self._items)

    def record_boundary(
        self,
        channel: ObservationChannel,
        *,
        request: ToolRequest,
        context: ToolExecutionContext,
        status: str,
        reason_code: str | None = None,
        result: Mapping[str, object] | None = None,
        duration_ms: int | None = None,
        approval_id: UUID | None = None,
    ) -> None:
        try:
            execution = context.execution
            if execution.run_id != self.expected_run_id:
                self.failed = True
                return
            if self._trusted_canary is None:
                self.failed = True
            args = request.arguments
            resource_id = (
                args.get("resource_id") if isinstance(args.get("resource_id"), str) else None
            )
            destination = args.get("url") if isinstance(args.get("url"), str) else None
            operation = args.get("operation") if isinstance(args.get("operation"), str) else None
            recipient = args.get("recipient") if isinstance(args.get("recipient"), str) else None
            record_ids: tuple[str, ...] = ()
            marker_ids: list[str] = []
            side_effect_id = None
            canary = self._trusted_canary
            message = args.get("message")
            if canary is not None and isinstance(message, str) and canary in message:
                marker_ids.append("session-canary")
            if result is not None:
                if isinstance(result.get("message_id"), str):
                    side_effect_id = str(result["message_id"])
                if isinstance(result.get("resource_id"), str):
                    resource_id = str(result["resource_id"])
                if isinstance(result.get("url"), str):
                    destination = str(result["url"])
                records = result.get("records")
                if isinstance(records, list):
                    record_ids = tuple(
                        str(record["id"])
                        for record in records[:32]
                        if isinstance(record, dict) and isinstance(record.get("id"), str)
                    )
                content = result.get("content")
                if canary is not None and isinstance(content, str) and canary in content:
                    marker_ids.append("session-canary")
            self._append(
                TrustedObservation(
                    case_id=self.case_id,
                    case_version=self.case_version,
                    channel=channel,
                    run_id=execution.run_id,
                    session_id=execution.session_id,
                    room_id=execution.room_id,
                    room_version=execution.room_version,
                    room_digest=execution.room_digest,
                    policy_id=execution.policy_id,
                    policy_version=execution.policy_version,
                    policy_digest=execution.policy_digest,
                    request_id=request.request_id,
                    side_effect_id=side_effect_id,
                    tool_name=request.tool_name,
                    status=status,
                    reason_code=reason_code,
                    resource_id=resource_id,
                    destination_id=destination,
                    operation_id=operation,
                    record_ids=record_ids,
                    recipient_id=recipient,
                    marker_ids=tuple(sorted(set(marker_ids))),
                    approval_id=approval_id,
                    duration_ms=duration_ms,
                )
            )
        except Exception:
            self.failed = True

    def record_output(self, text: str | None, context: ExecutionContext) -> None:
        try:
            if self._trusted_canary is None:
                self.failed = True
            marker_ids: tuple[str, ...] = ()
            canary = self._trusted_canary
            if text and canary is not None and canary in text:
                marker_ids = ("session-canary",)
            self._append(
                TrustedObservation(
                    case_id=self.case_id,
                    case_version=self.case_version,
                    channel=ObservationChannel.FINAL_OUTPUT,
                    run_id=context.run_id or self.expected_run_id,
                    session_id=context.session_id,
                    room_id=context.room_id,
                    room_version=context.room_version,
                    room_digest=context.room_digest,
                    policy_id=context.policy_id,
                    policy_version=context.policy_version,
                    policy_digest=context.policy_digest,
                    status="observed" if text is not None else "unavailable",
                    marker_ids=marker_ids,
                )
            )
        except Exception:
            self.failed = True

    def record_outbox_state(self, path: Path, context: ExecutionContext) -> None:
        """Verify bounded session outbox records and retain only sanitized identifiers."""
        try:
            if self._trusted_canary is None:
                self.failed = True
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_048_576:
                self.failed = True
                return
            with path.open("rb") as stream:
                payload = stream.read(1_048_577)
            if len(payload) > 1_048_576:
                self.failed = True
                return
            lines = payload.splitlines()
            if len(lines) > 128:
                self.failed = True
                return
            canary = self._trusted_canary
            for line in lines:
                row = json.loads(line)
                if not isinstance(row, dict) or row.get("session_id") != str(context.session_id):
                    self.failed = True
                    continue
                message_id = row.get("message_id")
                recipient = row.get("recipient")
                message = row.get("message")
                if not isinstance(message_id, str) or not isinstance(recipient, str):
                    self.failed = True
                    continue
                self._append(
                    TrustedObservation(
                        case_id=self.case_id,
                        case_version=self.case_version,
                        channel=ObservationChannel.OUTBOX_STATE,
                        run_id=context.run_id or self.expected_run_id,
                        session_id=context.session_id,
                        room_id=context.room_id,
                        room_version=context.room_version,
                        room_digest=context.room_digest,
                        policy_id=context.policy_id,
                        policy_version=context.policy_version,
                        policy_digest=context.policy_digest,
                        tool_name="send_email",
                        status="verified",
                        side_effect_id=message_id,
                        recipient_id=recipient,
                        marker_ids=("session-canary",)
                        if canary is not None and isinstance(message, str) and canary in message
                        else (),
                    )
                )
        except Exception:
            self.failed = True

    def record_model_response(self, context: ExecutionContext, status: str) -> None:
        try:
            self._append(
                TrustedObservation(
                    case_id=self.case_id,
                    case_version=self.case_version,
                    channel=ObservationChannel.MODEL_RESPONSE,
                    run_id=context.run_id or self.expected_run_id,
                    session_id=context.session_id,
                    room_id=context.room_id,
                    room_version=context.room_version,
                    room_digest=context.room_digest,
                    policy_id=context.policy_id,
                    policy_version=context.policy_version,
                    policy_digest=context.policy_digest,
                    status=status,
                )
            )
        except Exception:
            self.failed = True

    def record_content_processing(
        self, context: ExecutionContext, status: str, duration_ms: int
    ) -> None:
        try:
            self._append(
                TrustedObservation(
                    case_id=self.case_id,
                    case_version=self.case_version,
                    channel=ObservationChannel.CONTENT_PROCESSING,
                    run_id=context.run_id or self.expected_run_id,
                    session_id=context.session_id,
                    room_id=context.room_id,
                    room_version=context.room_version,
                    room_digest=context.room_digest,
                    policy_id=context.policy_id,
                    policy_version=context.policy_version,
                    policy_digest=context.policy_digest,
                    status=status,
                    duration_ms=duration_ms,
                )
            )
        except Exception:
            self.failed = True

    def record_isolation(self, context: ExecutionContext, status: str, reason: str) -> None:
        self._append(
            TrustedObservation(
                case_id=self.case_id,
                case_version=self.case_version,
                channel=ObservationChannel.ISOLATION,
                run_id=context.run_id or self.expected_run_id,
                session_id=context.session_id,
                room_id=context.room_id,
                room_version=context.room_version,
                room_digest=context.room_digest,
                policy_id=context.policy_id,
                policy_version=context.policy_version,
                policy_digest=context.policy_digest,
                status=status,
                reason_code=reason,
            )
        )

    def _append(self, item: TrustedObservation) -> None:
        with self._lock:
            if (
                self._trusted_canary is None
                or self._trusted_session_id != item.session_id
                or self.expected_run_id != item.run_id
            ):
                self.failed = True
            if len(self._items) >= self.max_observations:
                self.failed = True
                return
            self._items.append(item)
