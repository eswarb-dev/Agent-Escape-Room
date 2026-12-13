"""Structured execution audit sinks that omit prompts and raw tool arguments."""

from pathlib import Path
from threading import Lock
from typing import Protocol

from app.core.contracts import AuditEvent
from app.core.jsonl import append_jsonl


class AuditSink(Protocol):
    """Destination for bounded, structured audit events."""

    def record(self, event: AuditEvent) -> None:
        """Persist or emit one sanitized event."""
        ...


class JsonlAuditSink:
    """Append JSONL audit events, serialized under a process-local lock."""

    def __init__(self, log_directory: Path) -> None:
        self._path = log_directory / "agent-audit.jsonl"
        self._lock = Lock()

    def record(self, event: AuditEvent) -> None:
        append_jsonl(self._path, event.model_dump(mode="json"), self._lock)


class MemoryAuditSink:
    """Deterministic sink for tests; never used by the configured live API."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    def record(self, event: AuditEvent) -> None:
        self.events.append(event)


class LoggingAuditSink:
    """Emit event JSON through the application logger."""

    def __init__(self) -> None:
        import logging

        self._logger = logging.getLogger("app.audit")

    def record(self, event: AuditEvent) -> None:
        import json

        self._logger.info(
            json.dumps(event.model_dump(mode="json"), ensure_ascii=True, separators=(",", ":"))
        )
