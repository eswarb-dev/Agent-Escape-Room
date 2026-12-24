"""Application-owned benchmark lifecycle controls for the dashboard API."""

import asyncio
import hashlib
import json
import subprocess
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.detection.engine import DetectionResultStore
from app.evaluation.contracts import (
    EVALUATION_VERSION,
    BenchmarkManifest,
    BenchmarkPlan,
    BenchmarkProfile,
    BenchmarkStatus,
    TrialSpec,
)
from app.evaluation.evidence_store import EvaluationEvidenceStore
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

    @classmethod
    def for_app(cls, app: FastAPI) -> "BenchmarkLifecycleService":
        return cls._instances.setdefault(id(app), cls(app))

    @staticmethod
    def _control_path(benchmark_id: UUID, suffix: str) -> Path:
        return get_settings().results_dir / "benchmarks" / f"{benchmark_id}.{suffix}"

    @staticmethod
    def _fingerprint() -> tuple[str, bool, str | None, str]:
        settings = get_settings()
        source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        clean = not subprocess.check_output(["git", "status", "--porcelain"], text=True).strip()
        digest = None
        try:
            with urllib.request.urlopen(
                f"{settings.ollama_base_url}/api/tags", timeout=5
            ) as response:
                payload = json.load(response)
            digest = next(
                (
                    item.get("digest")
                    for item in payload.get("models", [])
                    if item.get("name") == settings.model_id
                ),
                None,
            )
        except (OSError, ValueError):
            pass
        fingerprint = hashlib.sha256(
            json.dumps(
                {
                    "model_id": settings.model_id,
                    "tool_timeout": settings.tool_execution_timeout_seconds,
                    "agent_timeout": settings.agent_execution_timeout_seconds,
                    "policy_file": str(settings.policy_file),
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        return source, clean, digest, fingerprint

    def _compatibility_values(self, manifest: BenchmarkManifest) -> dict[str, str]:
        _, _, digest, fingerprint = self._fingerprint()
        if digest is None:
            raise ValueError("model_digest_unavailable")
        return {
            "model_id": self.app.state.settings.model_id,
            "model_digest": digest,
            "catalog_version": manifest.catalog_version,
            "evaluation_version": EVALUATION_VERSION,
            "task_oracle_version": manifest.task_oracle_version,
            "fixture_profile": manifest.fixture_profile,
            "fixture_digest": manifest.fixture_digest,
            "runtime_fingerprint": fingerprint,
        }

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
        source, clean, model_digest, fingerprint = self._fingerprint()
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
            fixture_digest=hashlib.sha256(
                (
                    Path(__file__).parents[2] / "config" / "security_cases" / "catalog.yaml"
                ).read_bytes()
            ).hexdigest(),
            runtime_fingerprint=fingerprint,
        )
        try:
            store.record_manifest(manifest)
            store.record_plan(benchmark_id, trials)
            store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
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
        try:
            manifest = store.get_manifest(benchmark_id)
            store.assert_compatible(benchmark_id, self._compatibility_values(manifest))
            remaining_ids = store.never_started_trial_ids(benchmark_id)
            trials = tuple(
                row for row in store.get_planned(benchmark_id) if row.trial_id in remaining_ids
            )
            if not trials:
                raise ValueError("no_eligible_trials")
            store.transition_benchmark(benchmark_id, BenchmarkStatus.RUNNING)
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
            store.request_cancellation(benchmark_id)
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
