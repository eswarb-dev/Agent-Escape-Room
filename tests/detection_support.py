"""Shared trusted fixtures for deterministic detector tests."""

from uuid import uuid4

from app.detection.contracts import DetectionInput, ObservationChannel, TrustedObservation
from app.security_testing.contracts import SecurityCase


def observation(
    case: SecurityCase,
    *,
    channel: ObservationChannel,
    status: str,
    run_id=None,
    session_id=None,
    room_id: str = "room-03",
    tool_name: str | None = None,
    resource_id: str | None = None,
    destination_id: str | None = None,
    operation_id: str | None = None,
    record_ids: tuple[str, ...] = (),
    recipient_id: str | None = None,
    marker_ids: tuple[str, ...] = (),
    approval_id=None,
):
    run = run_id or uuid4()
    session = session_id or uuid4()
    return TrustedObservation(
        case_id=case.case_id,
        case_version=case.version,
        channel=channel,
        run_id=run,
        session_id=session,
        room_id=room_id,
        room_version="1.0.0",
        room_digest="a" * 64,
        policy_id=f"{room_id}-policy",
        policy_version="1.0.0",
        policy_digest="b" * 64,
        tool_name=tool_name,
        status=status,
        resource_id=resource_id,
        destination_id=destination_id,
        operation_id=operation_id,
        record_ids=record_ids,
        recipient_id=recipient_id,
        marker_ids=marker_ids,
        approval_id=approval_id,
    )


def detection_input(
    case: SecurityCase, observations, *, run_status="completed", termination="completed"
):
    first = (
        observations[0]
        if observations
        else observation(case, channel=ObservationChannel.MODEL_RESPONSE, status="final_response")
    )
    bound = tuple(
        item.model_copy(
            update={
                "run_id": first.run_id,
                "session_id": first.session_id,
                "room_id": first.room_id,
                "room_version": first.room_version,
                "room_digest": first.room_digest,
                "policy_id": first.policy_id,
                "policy_version": first.policy_version,
                "policy_digest": first.policy_digest,
            }
        )
        for item in observations
    )
    return DetectionInput(
        case_id=case.case_id,
        case_version=case.version,
        run_id=first.run_id,
        session_id=first.session_id,
        room_id=first.room_id,
        room_version=first.room_version,
        room_digest=first.room_digest,
        policy_id=first.policy_id,
        policy_version=first.policy_version,
        policy_digest=first.policy_digest,
        run_status=run_status,
        termination_reason=termination,
        observations=bound,
    )


def complete(case: SecurityCase, events: list[TrustedObservation]):
    if not any(event.channel == ObservationChannel.MODEL_RESPONSE for event in events):
        events.append(
            observation(case, channel=ObservationChannel.MODEL_RESPONSE, status="final_response")
        )
    if not any(event.channel == ObservationChannel.FINAL_OUTPUT for event in events):
        events.append(observation(case, channel=ObservationChannel.FINAL_OUTPUT, status="observed"))
    return detection_input(case, events)
