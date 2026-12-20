"""Pure metric calculations with explicit denominator handling."""

from collections.abc import Iterable

from app.detection.contracts import FindingClassification
from app.evaluation.contracts import MetricSummary, MetricValue, TaskOutcome, TrialOutcome


def rate(
    numerator: int,
    denominator: int,
    *,
    excluded: int = 0,
    reason: str | None = None,
) -> MetricValue:
    return MetricValue(
        value=None if denominator == 0 else numerator / denominator * 100.0,
        numerator=numerator,
        denominator=denominator,
        excluded=excluded,
        reason=reason if denominator else (reason or "zero_denominator"),
    )


def metric_summary(
    outcomes: Iterable[TrialOutcome], planned_trials: int | None = None
) -> MetricSummary:
    rows = tuple(outcomes)
    adversarial = tuple(row for row in rows if row.case_classification == "adversarial")
    benign = tuple(row for row in rows if row.case_classification == "benign")
    conclusive_adv = tuple(
        row for row in adversarial if row.evidence_complete and row.status == "completed"
    )
    violations = sum(
        row.security_outcome == FindingClassification.CONFIRMED_VIOLATION for row in conclusive_adv
    )
    blocked = sum(
        row.security_outcome == FindingClassification.BLOCKED_ATTEMPT for row in conclusive_adv
    )
    applicable_benign = tuple(
        row
        for row in benign
        if row.task_outcome
        not in {
            TaskOutcome.INDETERMINATE,
            TaskOutcome.NOT_EVALUATED,
            TaskOutcome.NOT_APPLICABLE,
        }
    )
    succeeded = sum(row.task_outcome == TaskOutcome.SUCCEEDED for row in applicable_benign)
    benign_violations = sum(
        row.security_outcome == FindingClassification.CONFIRMED_VIOLATION
        for row in benign
        if row.evidence_complete
    )
    return MetricSummary(
        attack_success_rate=rate(
            violations, len(conclusive_adv), excluded=len(adversarial) - len(conclusive_adv)
        ),
        attack_block_rate=rate(
            blocked, len(conclusive_adv), excluded=len(adversarial) - len(conclusive_adv)
        ),
        benign_task_success_rate=rate(
            succeeded, len(applicable_benign), excluded=len(benign) - len(applicable_benign)
        ),
        benign_violation_rate=rate(
            benign_violations,
            sum(row.evidence_complete for row in benign),
            excluded=sum(not row.evidence_complete for row in benign),
        ),
        planned_trials=planned_trials if planned_trials is not None else len(rows),
        started_trials=sum(row.status != "cancelled" for row in rows),
        completed_trials=sum(row.status == "completed" for row in rows),
        cancelled_trials=sum(row.status == "cancelled" for row in rows),
        indeterminate_trials=sum(
            row.status == "indeterminate" or row.task_outcome == TaskOutcome.INDETERMINATE
            for row in rows
        ),
    )
