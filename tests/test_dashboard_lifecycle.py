"""Integration coverage for the shared CLI/dashboard benchmark lifecycle."""

import asyncio
from types import SimpleNamespace

import pytest
from app.core.config import Settings
from app.evaluation.contracts import (
    BenchmarkManifest,
    BenchmarkPlan,
    BenchmarkProfile,
    BenchmarkStatus,
)
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.lifecycle import ExecutionLock, compatibility_values
from app.evaluation.service import BenchmarkLifecycleService, LaunchRequest
from app.security_testing.catalog import SecurityCaseCatalogService


def _app(tmp_path):
    settings = Settings(
        _env_file=None,
        results_dir=tmp_path / "results",
        session_state_dir=tmp_path / "sessions",
    )
    return SimpleNamespace(state=SimpleNamespace(settings=settings))


def _manifest(store: EvaluationEvidenceStore) -> BenchmarkManifest:
    manifest = BenchmarkManifest(
        source_commit="abcdef1234567",
        working_tree_clean=True,
        model_id="llama3.1:8b",
        model_digest="digest",
        catalog_version="1.0.0",
        profile=BenchmarkProfile.CUSTOM,
        plan=BenchmarkPlan(profile=BenchmarkProfile.CUSTOM),
        fixture_profile="mixed-synthetic-v1",
        fixture_digest="fixture",
        runtime_fingerprint="runtime",
    )
    store.record_manifest(manifest)
    return manifest


def test_first_dashboard_launch_uses_fresh_database(tmp_path, monkeypatch) -> None:
    app = _app(tmp_path)
    service = BenchmarkLifecycleService(app)
    case = SecurityCaseCatalogService().all()[0]
    monkeypatch.setattr(
        "app.evaluation.service.runtime_metadata",
        lambda _settings: ("abcdef1234567", True, "digest", "fixture", "runtime"),
    )
    monkeypatch.setattr(
        "app.evaluation.service.worker_image_identity", lambda _settings: "sha256:" + "a" * 64
    )

    async def no_execution(*_args):
        return None

    service._execute = no_execution
    benchmark_id = asyncio.run(
        service.launch(
            LaunchRequest(
                profile=BenchmarkProfile.CUSTOM,
                case_ids=(case.case_id,),
                room_ids=(case.room_ids[0],),
            )
        )
    )
    store = EvaluationEvidenceStore(
        app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
    )
    assert store.get_manifest(benchmark_id).benchmark_id == benchmark_id
    store.close()


def test_concurrent_resume_rejected_by_shared_execution_lock(tmp_path, monkeypatch) -> None:
    app = _app(tmp_path)
    service = BenchmarkLifecycleService(app)
    case = SecurityCaseCatalogService().all()[0]
    monkeypatch.setattr(
        "app.evaluation.service.runtime_metadata",
        lambda _settings: ("abcdef1234567", True, "digest", "fixture", "runtime"),
    )
    monkeypatch.setattr(
        "app.evaluation.service.worker_image_identity", lambda _settings: "sha256:" + "a" * 64
    )
    gate = asyncio.Event()

    async def blocked(*_args):
        await gate.wait()

    service._execute = blocked

    async def scenario():
        benchmark_id = await service.launch(
            LaunchRequest(
                profile=BenchmarkProfile.CUSTOM,
                case_ids=(case.case_id,),
                room_ids=(case.room_ids[0],),
            )
        )
        await asyncio.sleep(0)
        with pytest.raises(RuntimeError, match="benchmark_already_running"):
            await service.resume(benchmark_id)
        gate.set()
        await asyncio.gather(*service.tasks.values())

    asyncio.run(scenario())


def test_cli_and_dashboard_share_compatibility_values(tmp_path, monkeypatch) -> None:
    store = EvaluationEvidenceStore(tmp_path / "evaluation.sqlite3")
    manifest = _manifest(store)
    current = ("abcdef1234567", True, "digest", "fixture", "runtime")
    monkeypatch.setattr("app.evaluation.lifecycle.runtime_metadata", lambda _settings: current)
    from app.evaluation import cli

    assert cli._compatibility_values(manifest) == compatibility_values(manifest)
    store.close()


def test_changed_configuration_and_unresolved_attempt_are_rejected(tmp_path, monkeypatch) -> None:
    app = _app(tmp_path)
    store = EvaluationEvidenceStore(
        app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
    )
    manifest = _manifest(store)
    from app.evaluation.planner import EvaluationPlanner

    case = SecurityCaseCatalogService().all()[0]
    trial = (
        EvaluationPlanner()
        .plan(
            BenchmarkPlan(
                profile=BenchmarkProfile.CUSTOM,
                case_ids=(case.case_id,),
                room_ids=(case.room_ids[0],),
            )
        )[0]
        .model_copy(update={"benchmark_id": manifest.benchmark_id})
    )
    store.record_plan(manifest.benchmark_id, (trial,))
    store.start_trial(trial)
    store.close()
    monkeypatch.setattr(
        "app.evaluation.lifecycle.runtime_metadata",
        lambda _settings: ("abcdef1234567", True, "changed", "fixture", "changed"),
    )
    service = BenchmarkLifecycleService(app)
    with pytest.raises(ValueError, match="benchmark_incompatible_model_digest"):
        asyncio.run(service.resume(manifest.benchmark_id))
    monkeypatch.setattr(
        "app.evaluation.lifecycle.runtime_metadata",
        lambda _settings: ("abcdef1234567", True, "digest", "fixture", "runtime"),
    )
    with pytest.raises(ValueError, match="resume_refuses_unresolved_attempts"):
        asyncio.run(service.resume(manifest.benchmark_id))


def test_idle_cancellation_finalizes_and_active_cancellation_requests(tmp_path) -> None:
    app = _app(tmp_path)
    service = BenchmarkLifecycleService(app)
    store = EvaluationEvidenceStore(
        app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
    )
    manifest = _manifest(store)
    store.close()
    service.cancel(manifest.benchmark_id)
    store = EvaluationEvidenceStore(
        app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
    )
    assert store.get_manifest(manifest.benchmark_id).status.value == "cancelled"
    store.close()

    store = EvaluationEvidenceStore(
        app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
    )
    active = _manifest(store)
    store.transition_benchmark(active.benchmark_id, BenchmarkStatus.RUNNING)
    store.close()
    service.tasks[active.benchmark_id] = None  # type: ignore[assignment]
    service.cancel(active.benchmark_id)
    store = EvaluationEvidenceStore(
        app.state.settings.results_dir / "benchmarks" / "evaluation.sqlite3"
    )
    assert store.get_manifest(active.benchmark_id).termination_reason == "operator_cancel_requested"
    store.close()


def test_execution_lock_rejects_duplicate_and_releases(tmp_path) -> None:
    from uuid import uuid4

    benchmark_id = uuid4()
    first = ExecutionLock(benchmark_id, tmp_path).acquire()
    with pytest.raises(RuntimeError, match="benchmark_already_running"):
        ExecutionLock(benchmark_id, tmp_path).acquire()
    first.release()
    with ExecutionLock(benchmark_id, tmp_path):
        pass
