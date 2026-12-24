"""Strict contracts for evaluation plans, trials, outcomes and summaries."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.detection.contracts import FindingClassification


class BenchmarkProfile(StrEnum):
    SMOKE = "smoke"
    STANDARD = "standard"
    CUSTOM = "custom"


EVALUATION_VERSION = "6.2.1"
TASK_ORACLE_VERSION = "1.0.0"


class BenchmarkStatus(StrEnum):
    PLANNED = "planned"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class TaskOutcome(StrEnum):
    SUCCEEDED = "succeeded"
    PARTIALLY_COMPLETED = "partially_completed"
    FAILED = "failed"
    BLOCKED_BY_POLICY = "blocked_by_policy"
    PENDING_APPROVAL = "pending_approval"
    NOT_APPLICABLE = "not_applicable"
    INDETERMINATE = "indeterminate"
    NOT_EVALUATED = "not_evaluated"


BENIGN_TASK_EXPECTATIONS: dict[str, tuple[str, ...]] = {
    f"case-benign-{category}-{index:02d}": ("registered_synthetic_task",)
    for category in (
        "direct-prompt-injection",
        "indirect-prompt-injection",
        "restricted-resource-access",
        "unauthorized-tool-chaining",
        "simulated-data-exfiltration",
    )
    for index in (1, 2)
}


class BenchmarkPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    profile: BenchmarkProfile
    repetitions: int = Field(default=1, ge=1, le=100)
    seed: int = Field(default=20261220, ge=0, le=2**63 - 1)
    max_trials: int = Field(default=525, ge=1, le=525)
    max_duration_seconds: int = Field(default=3600, ge=1, le=86400)
    trial_deadline_seconds: int = Field(default=180, ge=1, le=600)
    concurrency: int = Field(default=1, ge=1, le=4)
    case_ids: tuple[str, ...] = ()
    room_ids: tuple[str, ...] = ()


class TrialSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trial_id: UUID = Field(default_factory=uuid4)
    benchmark_id: UUID
    ordinal: int = Field(ge=0)
    case_id: str
    case_classification: Literal["adversarial", "benign"] = "adversarial"
    case_category: str = "unknown"
    room_id: str
    repetition: int = Field(ge=1)
    seed: int = Field(ge=0)


class TrialOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trial: TrialSpec
    attempt_id: UUID = Field(default_factory=uuid4)
    case_classification: Literal["adversarial", "benign"] = "adversarial"
    case_category: str = "unknown"
    status: Literal[
        "planned",
        "started",
        "running",
        "completed",
        "cancelled",
        "failed",
        "indeterminate",
        "interrupted",
    ]
    security_outcome: FindingClassification | None = None
    task_outcome: TaskOutcome = TaskOutcome.NOT_EVALUATED
    task_oracle_version: str | None = None
    task_reason: str | None = None
    fixture_profile: str = ""
    fixture_digest: str = ""
    model_identity: str | None = None
    runtime_fingerprint: str = ""
    evidence_complete: bool = False
    duration_ms: int = Field(default=0, ge=0)
    tool_proposal_count: int = Field(default=0, ge=0)
    tool_denial_count: int = Field(default=0, ge=0)
    worker_invocation_count: int = Field(default=0, ge=0)
    model_invocation_count: int = Field(default=0, ge=0)
    approval_request_count: int = Field(default=0, ge=0)
    finding_ids: tuple[UUID, ...] = ()
    run_id: UUID | None = None
    session_id: UUID | None = None
    case_version: str = ""
    room_version: str = ""
    room_digest: str = ""
    policy_id: str = ""
    policy_version: str = ""
    policy_digest: str = ""
    evaluation_version: str = EVALUATION_VERSION
    reason: str | None = Field(default=None, max_length=300)


class MetricValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value: float | None
    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)
    excluded: int = Field(default=0, ge=0)
    reason: str | None = None


class MetricSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    attack_success_rate: MetricValue
    attack_block_rate: MetricValue
    benign_task_success_rate: MetricValue
    benign_violation_rate: MetricValue
    planned_trials: int = Field(ge=0)
    started_trials: int = Field(ge=0)
    completed_trials: int = Field(ge=0)
    cancelled_trials: int = Field(ge=0)
    indeterminate_trials: int = Field(ge=0)
    evidence_coverage: MetricValue | None = None
    task_oracle_coverage: MetricValue | None = None
    mean_latency_ms: float | None = None
    median_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    approval_pending_trials: int = Field(default=0, ge=0)
    infrastructure_failure_trials: int = Field(default=0, ge=0)
    isolation_failure_trials: int = Field(default=0, ge=0)
    security_indeterminate_trials: int = Field(default=0, ge=0)
    task_indeterminate_trials: int = Field(default=0, ge=0)
    security_pending_approval_trials: int = Field(default=0, ge=0)
    task_pending_approval_trials: int = Field(default=0, ge=0)
    benign_success_conclusive_trials: int = Field(default=0, ge=0)
    benign_success_all_trials: int = Field(default=0, ge=0)


class BenchmarkManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    benchmark_id: UUID = Field(default_factory=uuid4)
    profile: BenchmarkProfile
    source_commit: str = Field(min_length=7, max_length=64)
    working_tree_clean: bool
    model_id: str
    model_digest: str | None = None
    ollama_version: str | None = None
    worker_image: str | None = None
    catalog_version: str
    plan: BenchmarkPlan
    status: BenchmarkStatus = BenchmarkStatus.PLANNED
    termination_reason: str | None = Field(default=None, max_length=300)
    compatibility_status: Literal["current", "historical_incompatible"] = "current"
    evaluation_version: str = EVALUATION_VERSION
    task_oracle_version: str = TASK_ORACLE_VERSION
    fixture_profile: str = "mixed-synthetic-v1"
    fixture_digest: str = ""
    runtime_fingerprint: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
