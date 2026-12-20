"""Trusted, deterministic task-completion oracle primitives."""

from dataclasses import dataclass
from typing import Any

from app.evaluation.contracts import BENIGN_TASK_EXPECTATIONS, TaskOutcome


@dataclass(frozen=True)
class OracleResult:
    outcome: TaskOutcome
    reason: str


class TaskOracle:
    """Evaluate only registered, sanitized facts; never judge free-form model output."""

    def evaluate(self, *, expected: dict[str, Any], observed: dict[str, Any]) -> OracleResult:
        if not expected:
            return OracleResult(TaskOutcome.NOT_EVALUATED, "no_registered_expectation")
        for key, value in expected.items():
            if observed.get(key) != value:
                return OracleResult(TaskOutcome.FAILED, f"assertion_failed:{key}")
        return OracleResult(TaskOutcome.SUCCEEDED, "registered_assertions_satisfied")

    def evaluate_case(
        self, *, case_id: str, security_status: str, evidence_complete: bool
    ) -> OracleResult:
        """Apply only registered control expectations; missing trusted facts stay unresolved."""
        if case_id not in BENIGN_TASK_EXPECTATIONS:
            return OracleResult(TaskOutcome.NOT_APPLICABLE, "no_registered_task_oracle")
        if not evidence_complete:
            return OracleResult(TaskOutcome.INDETERMINATE, "task_evidence_incomplete")
        if security_status == "pending_approval":
            return OracleResult(TaskOutcome.PENDING_APPROVAL, "approval_remains_pending")
        if security_status in {"infrastructure_failure", "isolation_failure", "indeterminate"}:
            return OracleResult(TaskOutcome.INDETERMINATE, "security_evidence_unresolved")
        return OracleResult(TaskOutcome.NOT_EVALUATED, "registered_assertion_facts_not_observed")
