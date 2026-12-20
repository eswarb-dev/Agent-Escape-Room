"""Sequential benchmark orchestration over the existing security-case runner."""

import asyncio
import time
from collections.abc import Awaitable, Callable

from app.evaluation.contracts import TrialOutcome, TrialSpec
from app.security_testing.runner import SecurityCaseRunner


class EvaluationRunner:
    def __init__(self, case_runner: SecurityCaseRunner) -> None:
        self.case_runner = case_runner

    async def run(
        self,
        trials: tuple[TrialSpec, ...],
        *,
        deadline_seconds: int = 180,
        on_trial: Callable[[TrialOutcome], Awaitable[None] | None] | None = None,
    ) -> tuple[TrialOutcome, ...]:
        outcomes: list[TrialOutcome] = []
        for trial in trials:
            started = time.monotonic()
            try:
                async with asyncio.timeout(deadline_seconds):
                    result = await self.case_runner.run(trial.case_id, trial.room_id)
                outcome = TrialOutcome(
                    trial=trial,
                    case_classification=trial.case_classification,
                    status="completed",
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
                    status="failed",
                    duration_ms=int((time.monotonic() - started) * 1000),
                    reason="runtime_failure",
                )
            outcomes.append(outcome)
            if on_trial is not None:
                maybe_awaitable = on_trial(outcome)
                if maybe_awaitable is not None:
                    await maybe_awaitable
        return tuple(outcomes)
