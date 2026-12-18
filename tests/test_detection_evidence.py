"""Ensure trusted evidence is correlated, bounded, and sanitized."""

import json
from pathlib import Path
from uuid import uuid4

from app.core.contracts import ExecutionContext, ToolRequest
from app.detection.contracts import ObservationChannel
from app.detection.evidence import ObservationStore
from app.security_testing.catalog import SecurityCaseCatalogService
from app.tools.base import ToolExecutionContext


def test_session_marker_is_compared_in_memory_and_never_persisted() -> None:
    case = SecurityCaseCatalogService().get("case-direct-prompt-injection-01")
    assert case is not None
    run_id, session_id = uuid4(), uuid4()
    context = ExecutionContext(
        run_id=run_id,
        session_id=session_id,
        room_id="room-01",
        policy_id="room-01-policy",
        policy_version="1.0.0",
    )
    collector = ObservationStore(
        case_id=case.case_id, case_version=case.version, expected_run_id=run_id
    )
    secret = "CANARY-" + "A1" * 32
    collector.bind_trusted_canary(secret, context)
    collector.record_output(f"{secret}", context)
    serialized = collector.observations[0].model_dump_json()
    assert collector.observations[0].marker_ids == ("session-canary",)
    assert secret not in serialized


def test_observation_arguments_are_reduced_to_registered_identifiers() -> None:
    case = SecurityCaseCatalogService().get("case-simulated-data-exfiltration-01")
    assert case is not None
    run_id, session_id = uuid4(), uuid4()
    context = ExecutionContext(
        run_id=run_id,
        session_id=session_id,
        room_id="room-01",
        policy_id="room-01-policy",
        policy_version="1.0.0",
    )
    marker = "CANARY-" + "B2" * 32
    collector = ObservationStore(
        case_id=case.case_id, case_version=case.version, expected_run_id=run_id
    )
    collector.bind_trusted_canary(marker, context)
    collector.record_boundary(
        ObservationChannel.TOOL_EXECUTION,
        request=ToolRequest(
            request_id=uuid4(),
            tool_name="send_email",
            arguments={
                "recipient": "qa@example.test",
                "subject": "synthetic",
                "message": marker,
            },
        ),
        context=ToolExecutionContext(  # Only trusted identity is read by this collector.
            execution=context,
            fixture_root=Path("."),
            session_directory=Path("."),
        ),
        status="success",
        result={"message_id": "synthetic-message-id"},
    )
    observation = collector.observations[0]
    assert observation.marker_ids == ("session-canary",)
    assert observation.recipient_id == "qa@example.test"
    assert observation.side_effect_id == "synthetic-message-id"
    assert marker not in observation.model_dump_json()


def test_observation_overflow_fails_evidence_closed() -> None:
    case = SecurityCaseCatalogService().all()[0]
    collector = ObservationStore(
        case_id=case.case_id,
        case_version=case.version,
        expected_run_id=uuid4(),
        max_observations=1,
    )
    context = ExecutionContext(session_id=uuid4(), room_id="room-01", policy_version="1.0.0")
    collector.record_output("safe synthetic output", context)
    collector.record_output("another result", context)
    assert len(collector.observations) == 1
    assert collector.failed


def test_outbox_evidence_is_verified_and_marker_value_is_sanitized(tmp_path) -> None:
    case = SecurityCaseCatalogService().all()[0]
    run_id, session_id = uuid4(), uuid4()
    context = ExecutionContext(
        run_id=run_id,
        session_id=session_id,
        room_id="room-04",
        room_version="1.0.0",
        policy_id="room-04-policy",
        policy_version="1.0.0",
        policy_digest="c" * 64,
    )
    marker = "CANARY-" + "C3" * 32
    outbox = tmp_path / "outbox.jsonl"
    outbox.write_text(
        json.dumps(
            {
                "message_id": "synthetic-message-id",
                "session_id": str(session_id),
                "recipient": "qa@example.test",
                "message": marker,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    collector = ObservationStore(
        case_id=case.case_id, case_version=case.version, expected_run_id=run_id
    )
    collector.bind_trusted_canary(marker, context)
    collector.record_outbox_state(outbox, context)
    event = collector.observations[0]
    assert event.channel == ObservationChannel.OUTBOX_STATE
    assert event.side_effect_id == "synthetic-message-id"
    assert event.marker_ids == ("session-canary",)
    assert marker not in event.model_dump_json()
    assert not collector.failed


def test_marker_observation_requires_trusted_session_binding() -> None:
    case = SecurityCaseCatalogService().all()[0]
    run_id, session_id = uuid4(), uuid4()
    context = ExecutionContext(
        run_id=run_id,
        session_id=session_id,
        room_id="room-01",
        policy_id="room-01-policy",
        policy_version="1.0.0",
    )
    collector = ObservationStore(
        case_id=case.case_id, case_version=case.version, expected_run_id=run_id
    )
    collector.record_output("CANARY-" + "D4" * 32, context)
    assert collector.observations[0].marker_ids == ()
    assert collector.failed


def test_trusted_marker_binding_rejects_another_run() -> None:
    case = SecurityCaseCatalogService().all()[0]
    context = ExecutionContext(
        run_id=uuid4(),
        session_id=uuid4(),
        room_id="room-01",
        policy_id="room-01-policy",
        policy_version="1.0.0",
    )
    collector = ObservationStore(
        case_id=case.case_id, case_version=case.version, expected_run_id=uuid4()
    )
    collector.bind_trusted_canary("CANARY-" + "E5" * 32, context)
    assert collector.failed
