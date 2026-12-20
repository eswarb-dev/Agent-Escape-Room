"""Trusted, deterministic task-completion oracle primitives."""

from dataclasses import dataclass
from typing import Any

from app.evaluation.contracts import TaskOutcome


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
