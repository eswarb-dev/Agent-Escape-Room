"""Application-owned benchmark lifecycle controls for the dashboard API."""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from app.detection.engine import DetectionResultStore
from app.evaluation.contracts import (
    BenchmarkManifest,
    BenchmarkPlan,
    BenchmarkProfile,
    BenchmarkStatus,
    TrialSpec,
)
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.lifecycle import (
    ExecutionLock,
    compatibility_values,
    runtime_metadata,
    worker_image_identity,
)
from app.evaluation.planner import EvaluationPlanner
from app.evaluation.runner import EvaluationRunner
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.runner import SecurityCaseRunner


class LaunchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    profile: BenchmarkProfile = BenchmarkProfile.SMOKE
    repetitions: int = Field(default=1, ge=1, le=3)
    case_ids: tuple[str, ...] = ()
    room_ids: tuple[str, ...] = ()


class BenchmarkLifecycleService:
    _instances: dict[int, "BenchmarkLifecycleService"] = {}

    def __init__(self, app: FastAPI) -> None:
        self.app = app
        self.tasks: dict[UUID, asyncio.Task[None]] = {}
        self.locks: dict[UUID, ExecutionLock] = {}

    @classmethod
    def for_app(cls, app: FastAPI) -> "BenchmarkLifecycleService":
        return cls._instances.setdefault(id(app), cls(app))

    def _control_path(self, benchmark_id: UUID, suffix: str) -> Path:
        return Path(self.app.state.settings.results_dir) / "benchmarks" / f"{benchmark_id}.{suffix}"

    async def launch(self, payload: LaunchRequest) -> UUID:
        plan = BenchmarkPlan(
            profile=payload.profile,
            repetitions=payload.repetitions,
            case_ids=payload.case_ids,
            room_ids=payload.room_ids,
            max_trials=525,
        )
        trials = EvaluationPlanner().plan(plan)
        benchmark_id = trials[0].benchmark_id
        source, clean, model_digest, fixture_digest, fingerprint = runtime_metadata(
            self.app.state.settings
        )
        catalog = SecurityCaseCatalogService()
        settings = self.app.state.settings
        store = EvaluationEvidenceStore(settings.results_dir / "benchmarks" / "evaluation.sqlite3")
        manifest = BenchmarkManifest(
            benchmark_id=benchmark_id,
            profile=plan.profile,
            source_commit=source,
            working_tree_clean=clean,
            model_id=settings.model_id,
            model_digest=model_digest,
            catalog_version=catalog.catalog.catalog_version,
            plan=plan,
            fixture_digest=fixture_digest,
            runtime_fingerprint=fingerprint,
            worker_image=worker_image_identity(settings),
        )
        lock = ExecutionLock(benchmark_id, settings.results_dir / "benchmarks").acquire()
        self.locks[benchmark_id] = lock
        try:
            store.record_manifest(manifest)
            store.record_plan(benchmark_id, trials)
            store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
        except Exception:
            self.locks.pop(benchmark_id, None)
            lock.release()
            raise
        finally:
            store.close()
        self.tasks[benchmark_id] = asyncio.create_task(
            self._execute(benchmark_id, trials, manifest)
        )
        return benchmark_id

    async def resume(self, benchmark_id: UUID) -> None:
        store = EvaluationEvidenceStore(
            self.app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
        )
        lock: ExecutionLock | None = None
        try:
            manifest = store.get_manifest(benchmark_id)
            lock = ExecutionLock(
                benchmark_id, self.app.state.settings.results_dir / "benchmarks"
            ).acquire()
            self.locks[benchmark_id] = lock
            store.assert_compatible(
                benchmark_id, compatibility_values(manifest, self.app.state.settings)
            )
            unresolved = store.unresolved_trial_ids(benchmark_id)
            remaining_ids = store.never_started_trial_ids(benchmark_id)
            if unresolved - remaining_ids:
                raise ValueError("resume_refuses_unresolved_attempts")
            trials = tuple(
                row for row in store.get_planned(benchmark_id) if row.trial_id in remaining_ids
            )
            if not trials:
                raise ValueError("no_eligible_trials")
            store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
        except Exception:
            if lock is not None:
                self.locks.pop(benchmark_id, None)
                lock.release()
            raise
        finally:
            store.close()
        self.tasks[benchmark_id] = asyncio.create_task(
            self._execute(benchmark_id, trials, manifest)
        )

    def cancel(self, benchmark_id: UUID) -> None:
        store = EvaluationEvidenceStore(
            self.app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
        )
        try:
            manifest = store.get_manifest(benchmark_id)
            if manifest.status in {BenchmarkStatus.COMPLETED, BenchmarkStatus.CANCELLED}:
                raise ValueError("benchmark_terminal_state")
            self._control_path(benchmark_id, "cancel").touch()
            if benchmark_id in self.tasks:
                store.request_cancellation(benchmark_id)
            else:
                with ExecutionLock(
                    benchmark_id, self.app.state.settings.results_dir / "benchmarks"
                ):
                    store.transition_benchmark(
                        benchmark_id, BenchmarkStatus.CANCELLED, "operator_cancel_finalized"
                    )
        finally:
            store.close()

    async def _execute(
        self, benchmark_id: UUID, trials: Sequence[TrialSpec], manifest: BenchmarkManifest
    ) -> None:
        settings = self.app.state.settings
        store = EvaluationEvidenceStore(settings.results_dir / "benchmarks" / "evaluation.sqlite3")
        try:
            runner = SecurityCaseRunner(
                self.app.state.agent_service,
                self.app.state.room_registry,
                catalog=SecurityCaseCatalogService(),
                result_store=DetectionResultStore(settings.results_dir / "detection-results.jsonl"),
            )
            await EvaluationRunner(
                runner,
                store=store,
                benchmark_id=benchmark_id,
                runtime_fingerprint=manifest.runtime_fingerprint,
            ).run(
                trials,
                deadline_seconds=manifest.plan.trial_deadline_seconds,
                suite_deadline_seconds=manifest.plan.max_duration_seconds,
                cancel_path=self._control_path(benchmark_id, "cancel"),
            )
            if store.get_manifest(benchmark_id).status == BenchmarkStatus.RUNNING:
                store.finalize_from_outcomes(benchmark_id)
        except Exception:
            if store.get_manifest(benchmark_id).status == BenchmarkStatus.RUNNING:
                store.transition_benchmark(benchmark_id, BenchmarkStatus.FAILED, "runtime_failure")
            raise
        finally:
            store.close()
            self.tasks.pop(benchmark_id, None)
            lock = self.locks.pop(benchmark_id, None)
            if lock is not None:
                lock.release()
