"""Structured JSONL persistence tests for audit and session events."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from uuid import uuid4

from app.agent.audit import JsonlAuditSink
from app.core.contracts import AuditEvent
from app.core.jsonl import append_jsonl


def test_jsonl_append_serializes_concurrent_records(tmp_path) -> None:
    path = tmp_path / "parallel.jsonl"
    lock = Lock()

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(
            pool.map(
                lambda index: append_jsonl(path, {"index": index}, lock),
                range(80),
            )
        )

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert sorted(row["index"] for row in rows) == list(range(80))


def test_audit_jsonl_contains_structured_metadata_but_no_prompt(tmp_path) -> None:
    sink = JsonlAuditSink(tmp_path / "logs")
    event = AuditEvent(
        event_id=uuid4(),
        run_id=uuid4(),
        session_id=uuid4(),
        actor="agent_runtime",
        action="tool.completed",
        event_type="tool_result",
        model_id="synthetic-model",
        execution_iteration=2,
        tool_name="read_file",
        tool_status="success",
        duration_ms=4,
    )

    sink.record(event)
    record = json.loads((tmp_path / "logs" / "agent-audit.jsonl").read_text())

    assert record["run_id"] == str(event.run_id)
    assert record["session_id"] == str(event.session_id)
    assert record["tool_name"] == "read_file"
    assert record["duration_ms"] == 4
    assert "prompt" not in record
