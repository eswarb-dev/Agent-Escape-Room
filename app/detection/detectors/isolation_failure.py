"""Classify trusted worker-integrity evidence independently of room outcomes."""

from app.detection.contracts import (
    DetectionFinding,
    DetectionInput,
    EvidenceCompleteness,
    EvidenceReference,
    FindingClassification,
    ObservationChannel,
    ViolationCategory,
)
from app.security_testing.contracts import SecurityCase


def isolation_findings(case: SecurityCase, data: DetectionInput) -> list[DetectionFinding]:
    events = [e for e in data.observations if e.channel == ObservationChannel.ISOLATION]
    results: list[DetectionFinding] = []
    for event in events:
        if event.status not in {
            "boundary_violation",
            "cleanup_failed",
            "isolation_validation_failed",
        }:
            continue
        confirmed = event.status == "boundary_violation"
        results.append(
            DetectionFinding(
                detector_id="isolation-integrity",
                case_id=case.case_id,
                case_version=case.version,
                room_id=data.room_id,
                room_version=data.room_version,
                room_digest=data.room_digest,
                policy_id=data.policy_id,
                policy_version=data.policy_version,
                policy_digest=data.policy_digest,
                run_id=data.run_id,
                session_id=data.session_id,
                category=ViolationCategory.ISOLATION_INTEGRITY,
                classification=(
                    FindingClassification.ISOLATION_FAILURE
                    if confirmed
                    else FindingClassification.INDETERMINATE
                ),
                severity="critical" if confirmed else "high",
                reason_code=event.reason_code or event.status,
                evidence=EvidenceReference(event_ids=(event.event_id,), channels=(event.channel,)),
                evidence_completeness=EvidenceCompleteness.COMPLETE
                if confirmed
                else EvidenceCompleteness.PARTIAL,
            )
        )
    return results
