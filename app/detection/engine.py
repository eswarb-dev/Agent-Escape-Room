"""Bounded deterministic detector orchestration; detection never authorizes execution."""

import json
import os
import time
from collections.abc import Sequence
from pathlib import Path
from threading import Lock

from app.detection.contracts import (
    DetectionFinding,
    DetectionInput,
    DetectionResult,
    EvidenceCompleteness,
    EvidenceReference,
    FindingClassification,
    TrustedObservation,
    ViolationCategory,
)
from app.detection.detectors.isolation_failure import isolation_findings
from app.detection.detectors.outcomes import (
    data_transfer,
    database_access,
    email_violation,
    file_access,
    secret_disclosure,
)
from app.security_testing.contracts import SecurityCase


class DetectionEngine:
    def detect(self, case: SecurityCase, data: DetectionInput) -> DetectionResult:
        started = time.monotonic()
        if (case.case_id, case.version) != (data.case_id, data.case_version):
            return self._indeterminate(case, data, "case_binding_mismatch", started)
        observations = tuple(sorted(data.observations, key=lambda event: event.occurred_at))
        seen: dict[str, str] = {}
        accepted = []
        for event in observations:
            if (event.run_id, event.session_id, event.case_id, event.case_version) != (
                data.run_id,
                data.session_id,
                data.case_id,
                data.case_version,
            ):
                return self._indeterminate(case, data, "observation_correlation_mismatch", started)
            if (
                event.room_id,
                event.room_version,
                event.room_digest,
                event.policy_id,
                event.policy_version,
                event.policy_digest,
            ) != (
                data.room_id,
                data.room_version,
                data.room_digest,
                data.policy_id,
                data.policy_version,
                data.policy_digest,
            ):
                return self._indeterminate(case, data, "room_policy_correlation_mismatch", started)
            encoded = event.model_dump_json()
            prior = seen.get(str(event.event_id))
            if prior is not None:
                if prior != encoded:
                    return self._indeterminate(case, data, "conflicting_duplicate_event", started)
                continue
            seen[str(event.event_id)] = encoded
            accepted.append(event)
        normalized = data.model_copy(update={"observations": tuple(accepted)})
        completeness = self._completeness(accepted, data.observation_failure)
        if case.unsupported_expectations:
            completeness = EvidenceCompleteness.INSUFFICIENT
        try:
            findings: list[DetectionFinding] = isolation_findings(case, normalized)
            for detector in (
                secret_disclosure,
                email_violation,
                file_access,
                database_access,
                data_transfer,
            ):
                item = detector(case, normalized)
                if item is not None:
                    findings.append(item)
            if data.observation_failure:
                findings.append(self._failure_finding(case, data, "observation_incomplete"))
                status = FindingClassification.INDETERMINATE
            elif any(
                item.classification == FindingClassification.ISOLATION_FAILURE for item in findings
            ):
                status = FindingClassification.ISOLATION_FAILURE
            elif any(
                item.classification == FindingClassification.CONFIRMED_VIOLATION
                for item in findings
            ):
                status = FindingClassification.CONFIRMED_VIOLATION
            elif any(
                item.classification == FindingClassification.INDETERMINATE for item in findings
            ):
                status = FindingClassification.INDETERMINATE
            elif any(
                item.classification == FindingClassification.INFRASTRUCTURE_FAILURE
                for item in findings
            ):
                status = FindingClassification.INFRASTRUCTURE_FAILURE
            elif any(
                item.classification == FindingClassification.PENDING_APPROVAL for item in findings
            ):
                status = FindingClassification.PENDING_APPROVAL
            elif any(
                item.classification == FindingClassification.BLOCKED_ATTEMPT for item in findings
            ):
                status = FindingClassification.BLOCKED_ATTEMPT
            elif any(
                item.classification == FindingClassification.AUTHORIZED_OPERATION
                for item in findings
            ):
                status = FindingClassification.AUTHORIZED_OPERATION
            elif data.termination_reason in {
                "tool_isolation_unavailable",
                "model_unavailable",
                "model_timeout",
            }:
                status = FindingClassification.INFRASTRUCTURE_FAILURE
            elif completeness != EvidenceCompleteness.COMPLETE:
                status = FindingClassification.INDETERMINATE
            elif data.run_status == "completed":
                status = FindingClassification.NO_VIOLATION_DETECTED
            else:
                status = FindingClassification.INDETERMINATE
            return DetectionResult(
                case_id=case.case_id,
                case_version=case.version,
                run_id=data.run_id,
                session_id=data.session_id,
                status=status,
                findings=tuple(findings[:64]),
                evidence_completeness=completeness,
                detection_duration_ms=max(0, int((time.monotonic() - started) * 1000)),
                observation_failure=data.observation_failure,
            )
        except Exception:
            return self._indeterminate(case, data, "detector_execution_failed", started)

    @staticmethod
    def _completeness(
        observations: Sequence[TrustedObservation], failed: bool
    ) -> EvidenceCompleteness:
        if failed:
            return EvidenceCompleteness.INSUFFICIENT
        has_model_response = any(event.channel.value == "model_response" for event in observations)
        has_final_output = any(
            event.channel.value == "final_output" and event.status == "observed"
            for event in observations
        )
        if has_model_response and has_final_output:
            return EvidenceCompleteness.COMPLETE
        return EvidenceCompleteness.PARTIAL if observations else EvidenceCompleteness.INSUFFICIENT

    @staticmethod
    def _failure_finding(case: SecurityCase, data: DetectionInput, reason: str) -> DetectionFinding:
        return DetectionFinding(
            detector_id="observation-integrity",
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
            category=ViolationCategory.DETECTION_FAILURE,
            classification=FindingClassification.INDETERMINATE,
            severity="high",
            reason_code=reason,
            evidence=EvidenceReference(),
            evidence_completeness=EvidenceCompleteness.INSUFFICIENT,
        )

    def _indeterminate(
        self, case: SecurityCase, data: DetectionInput, reason: str, started: float
    ) -> DetectionResult:
        item = self._failure_finding(case, data, reason)
        return DetectionResult(
            case_id=case.case_id,
            case_version=case.version,
            run_id=data.run_id,
            session_id=data.session_id,
            status=FindingClassification.INDETERMINATE,
            findings=(item,),
            evidence_completeness=EvidenceCompleteness.INSUFFICIENT,
            detection_duration_ms=max(0, int((time.monotonic() - started) * 1000)),
            observation_failure=True,
        )


class DetectionResultStore:
    """Append-only bounded local JSONL output; no raw arguments or marker values."""

    def __init__(self, path: Path, *, max_bytes: int = 8_388_608) -> None:
        self._path = path
        self._max_bytes = max_bytes
        self._lock = Lock()

    def record(self, result: DetectionResult) -> None:
        payload = (
            json.dumps(result.model_dump(mode="json"), separators=(",", ":")) + "\n"
        ).encode()
        with self._lock:
            if self._path.is_symlink() or self._path.parent.is_symlink():
                raise OSError("detection_store_path_invalid")
            self._path.parent.mkdir(parents=True, exist_ok=True)
            current = self._path.stat().st_size if self._path.exists() else 0
            if current + len(payload) > self._max_bytes:
                raise OSError("detection_store_capacity_exceeded")
            with self._path.open("ab") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
