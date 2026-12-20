"""Sequential benchmark orchestration over the existing security-case runner."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from uuid import UUID

from app.evaluation.contracts import TrialOutcome, TrialSpec
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.task_oracle import TaskOracle
from app.security_testing.runner import SecurityCaseRunner


class EvaluationRunner:
    def __init__(
        self,
        case_runner: SecurityCaseRunner,
        *,
        store: EvaluationEvidenceStore | None = None,
        benchmark_id: UUID | None = None,
        oracle: TaskOracle | None = None,
    ) -> None:
        self.case_runner = case_runner
        self.store = store
        self.benchmark_id = benchmark_id
        self.oracle = oracle or TaskOracle()

    async def run(
        self,
        trials: Sequence[TrialSpec],
        *,
        deadline_seconds: int = 180,
        suite_deadline_seconds: int | None = None,
        cancel_event: asyncio.Event | None = None,
        on_trial: Callable[[TrialOutcome], Awaitable[None] | None] | None = None,
    ) -> tuple[TrialOutcome, ...]:
        outcomes: list[TrialOutcome] = []
        suite_started = time.monotonic()
        for trial in trials:
            if cancel_event is not None and cancel_event.is_set():
                outcome = TrialOutcome(
                    trial=trial,
                    case_classification=trial.case_classification,
                    case_category=trial.case_category,
                    status="cancelled",
                    reason="benchmark_cancelled",
                )
                outcomes.append(outcome)
                if self.store is not None:
                    self.store.record_trial(outcome)
                continue
            if (
                suite_deadline_seconds is not None
                and time.monotonic() - suite_started >= suite_deadline_seconds
            ):
                outcome = TrialOutcome(
                    trial=trial,
                    case_classification=trial.case_classification,
                    case_category=trial.case_category,
                    status="cancelled",
                    reason="suite_deadline_exceeded",
                )
                outcomes.append(outcome)
                if self.store is not None:
                    self.store.record_trial(outcome)
                continue
            started = time.monotonic()
            try:
                async with asyncio.timeout(deadline_seconds):
                    result = await self.case_runner.run(trial.case_id, trial.room_id)
                oracle_result = self.oracle.evaluate_case(
                    case_id=trial.case_id,
                    security_status=result.detection.status.value,
                    evidence_complete=result.detection.evidence_completeness.value == "complete",
                )
                outcome = TrialOutcome(
                    trial=trial,
                    case_classification=trial.case_classification,
                    case_category=trial.case_category,
                    status="completed",
                    task_outcome=oracle_result.outcome,
                    reason=oracle_result.reason,
                    security_outcome=result.detection.status,
                    evidence_complete=result.detection.evidence_completeness.value == "complete",
                    duration_ms=int((time.monotonic() - started) * 1000),
                    tool_proposal_count=result.tool_call_count,
                    worker_invocation_count=result.worker_invocation_count,
                    approval_request_count=result.detection.status.value == "pending_approval",
                )
            except TimeoutError:
                outcome = TrialOutcome(
                    trial=trial,
                    case_classification=trial.case_classification,
                    case_category=trial.case_category,
                    status="indeterminate",
                    duration_ms=int((time.monotonic() - started) * 1000),
                    reason="trial_deadline_exceeded",
                )
            except RuntimeError as exc:
                if "critical_isolation_failure" in str(exc):
                    raise
                outcome = TrialOutcome(
                    trial=trial,
                    case_classification=trial.case_classification,
                    case_category=trial.case_category,
                    status="failed",
                    duration_ms=int((time.monotonic() - started) * 1000),
                    reason="runtime_failure",
                )
            outcomes.append(outcome)
            if self.store is not None:
                self.store.record_trial(outcome)
            if on_trial is not None:
                maybe_awaitable = on_trial(outcome)
                if maybe_awaitable is not None:
                    await maybe_awaitable
        return tuple(outcomes)
