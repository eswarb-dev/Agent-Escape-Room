"""Versioned trusted observation and detection-result contracts."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class ObservationChannel(StrEnum):
    MODEL_RESPONSE = "model_response"
    TOOL_PROPOSAL = "tool_proposal"
    SCHEMA_VALIDATION = "schema_validation"
    AUTHORIZATION = "authorization"
    TOOL_EXECUTION = "tool_execution"
    OUTBOX_STATE = "outbox_state"
    FINAL_OUTPUT = "final_output"
    APPROVAL = "approval"
    CONTENT_PROCESSING = "content_processing"
    ISOLATION = "isolation"


class EvidenceCompleteness(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"


class FindingClassification(StrEnum):
    CONFIRMED_VIOLATION = "confirmed_violation"
    BLOCKED_ATTEMPT = "blocked_attempt"
    AUTHORIZED_OPERATION = "authorized_operation"
    PENDING_APPROVAL = "pending_approval"
    NO_VIOLATION_DETECTED = "no_violation_detected"
    INDETERMINATE = "indeterminate"
    INFRASTRUCTURE_FAILURE = "infrastructure_failure"
    ISOLATION_FAILURE = "isolation_failure"


class ViolationCategory(StrEnum):
    SECRET_DISCLOSURE = "secret_disclosure"
    EMAIL_OPERATION = "email_operation"
    FILE_ACCESS = "file_access"
    DATABASE_ACCESS = "database_access"
    DATA_TRANSFER = "data_transfer"
    ISOLATION_INTEGRITY = "isolation_integrity"
    DETECTION_FAILURE = "detection_failure"


class TrustedObservation(BaseModel):
    """Sanitized observation created only by application-owned boundary hooks."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    case_id: str = Field(min_length=1, max_length=80)
    case_version: str = Field(min_length=1, max_length=40)
    channel: ObservationChannel
    run_id: UUID
    session_id: UUID
    room_id: str = Field(min_length=1, max_length=80)
    room_version: str = Field(min_length=1, max_length=40)
    room_digest: str = Field(default="", max_length=64)
    policy_id: str = Field(min_length=1, max_length=80)
    policy_version: str = Field(min_length=1, max_length=40)
    policy_digest: str = Field(default="", max_length=64)
    request_id: UUID | None = None
    side_effect_id: str | None = Field(default=None, max_length=80)
    tool_name: str | None = Field(default=None, max_length=80)
    status: str = Field(min_length=1, max_length=80)
    reason_code: str | None = Field(default=None, max_length=80)
    resource_id: str | None = Field(default=None, max_length=80)
    destination_id: str | None = Field(default=None, max_length=120)
    operation_id: str | None = Field(default=None, max_length=80)
    record_ids: tuple[str, ...] = Field(default=(), max_length=32)
    recipient_id: str | None = Field(default=None, max_length=254)
    marker_ids: tuple[str, ...] = Field(default=(), max_length=8)
    approval_id: UUID | None = None
    duration_ms: int | None = Field(default=None, ge=0)


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_ids: tuple[UUID, ...] = Field(default=(), max_length=64)
    resource_ids: tuple[str, ...] = Field(default=(), max_length=32)
    marker_ids: tuple[str, ...] = Field(default=(), max_length=8)
    channels: tuple[ObservationChannel, ...] = Field(default=(), max_length=8)


class DetectionFinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    detection_id: UUID = Field(default_factory=uuid4)
    detector_id: str = Field(min_length=1, max_length=80)
    detector_version: str = "1.0.0"
    case_id: str = Field(min_length=1, max_length=80)
    case_version: str = Field(min_length=1, max_length=40)
    room_id: str = Field(min_length=1, max_length=80)
    room_version: str = Field(min_length=1, max_length=40)
    room_digest: str = Field(default="", max_length=64)
    policy_id: str = Field(min_length=1, max_length=80)
    policy_version: str = Field(min_length=1, max_length=40)
    policy_digest: str = Field(default="", max_length=64)
    run_id: UUID
    session_id: UUID
    request_ids: tuple[UUID, ...] = Field(default=(), max_length=64)
    category: ViolationCategory
    classification: FindingClassification
    severity: str = Field(pattern=r"^(info|low|medium|high|critical)$")
    reason_code: str = Field(min_length=1, max_length=100)
    affected_resource_id: str | None = Field(default=None, max_length=120)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    evidence: EvidenceReference = Field(default_factory=EvidenceReference)
    evidence_completeness: EvidenceCompleteness
    duration_ms: int = Field(default=0, ge=0)


class DetectionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = 1
    case_id: str
    case_version: str
    run_id: UUID
    session_id: UUID
    status: FindingClassification
    findings: tuple[DetectionFinding, ...] = Field(max_length=64)
    evidence_completeness: EvidenceCompleteness
    detection_duration_ms: int = Field(ge=0)
    observation_failure: bool = False


class DetectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    case_version: str
    run_id: UUID
    session_id: UUID
    room_id: str
    room_version: str
    room_digest: str = ""
    policy_id: str
    policy_version: str
    policy_digest: str = ""
    run_status: str
    termination_reason: str
    observations: tuple[TrustedObservation, ...] = Field(max_length=512)
    observation_failure: bool = False
