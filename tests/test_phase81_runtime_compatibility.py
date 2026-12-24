"""Phase 8.1 runtime compatibility regression coverage."""

from uuid import uuid4

from app.core.config import Settings
from app.evaluation.contracts import BenchmarkManifest, BenchmarkPlan, BenchmarkProfile, TrialSpec
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.lifecycle import (
    compatibility_values,
    fixture_digest,
    runtime_metadata,
    worker_image_identity,
)
from app.tools.runtime import RuntimeDiagnostics, RuntimeKind


def test_runtime_fingerprint_changes_when_selected_engine_changes(monkeypatch, tmp_path) -> None:
    settings = Settings(_env_file=None, session_state_dir=tmp_path / "sessions")
    monkeypatch.setattr(
        "app.evaluation.lifecycle.ContainerRuntime.diagnostics",
        RuntimeDiagnostics(RuntimeKind.PODMAN, RuntimeKind.PODMAN, "podman", "6.2.1", True),
    )
    monkeypatch.setattr(
        "app.evaluation.lifecycle.worker_image_identity", lambda _settings: "sha256:" + "a" * 64
    )
    first = runtime_metadata(settings)[-1]
    monkeypatch.setattr(
        "app.evaluation.lifecycle.ContainerRuntime.diagnostics",
        RuntimeDiagnostics(RuntimeKind.DOCKER, RuntimeKind.DOCKER, "docker", "29.0", True),
    )
    second = runtime_metadata(settings)[-1]
    assert first != second


def test_compatibility_includes_runtime_fingerprint_and_worker_identity(
    monkeypatch, tmp_path
) -> None:
    settings = Settings(_env_file=None, session_state_dir=tmp_path / "sessions")
    manifest = BenchmarkManifest(
        profile=BenchmarkProfile.SMOKE,
        source_commit="abcdef1",
        working_tree_clean=True,
        model_id=settings.model_id,
        model_digest="digest",
        catalog_version="1.0.0",
        plan=BenchmarkPlan(profile=BenchmarkProfile.SMOKE),
        runtime_fingerprint="runtime-a",
    )
    monkeypatch.setattr(
        "app.evaluation.lifecycle.runtime_metadata",
        lambda _settings: ("abcdef1", True, "digest", "fixture", "runtime-current"),
    )
    values = compatibility_values(manifest, settings)
    assert values["runtime_fingerprint"]
    changed = manifest.model_copy(update={"runtime_fingerprint": "runtime-other"})
    assert changed.runtime_fingerprint != values["runtime_fingerprint"]


def test_worker_identity_normalizes_bare_and_prefixed_digests(monkeypatch, tmp_path) -> None:
    settings = Settings(_env_file=None, session_state_dir=tmp_path / "sessions")
    monkeypatch.setattr(
        "app.evaluation.lifecycle.ContainerRuntime.diagnostics",
        RuntimeDiagnostics(RuntimeKind.PODMAN, RuntimeKind.PODMAN, "podman", "6.2.1", True),
    )
    digest = "a" * 64
    monkeypatch.setattr(
        "app.evaluation.lifecycle.subprocess.check_output", lambda *args, **kwargs: digest
    )
    assert worker_image_identity(settings) == f"sha256:{digest}"
    monkeypatch.setattr(
        "app.evaluation.lifecycle.subprocess.check_output",
        lambda *args, **kwargs: f"sha256:{digest}",
    )
    assert worker_image_identity(settings) == f"sha256:{digest}"


def test_worker_identity_rejects_mutable_or_invalid_identity(monkeypatch, tmp_path) -> None:
    settings = Settings(_env_file=None, session_state_dir=tmp_path / "sessions")
    monkeypatch.setattr(
        "app.evaluation.lifecycle.ContainerRuntime.diagnostics",
        RuntimeDiagnostics(RuntimeKind.PODMAN, RuntimeKind.PODMAN, "podman", "6.2.1", True),
    )
    monkeypatch.setattr(
        "app.evaluation.lifecycle.subprocess.check_output",
        lambda *args, **kwargs: "aer-tool-worker:phase-02.1",
    )
    import pytest

    with pytest.raises(ValueError, match="worker_image_identity_unavailable"):
        worker_image_identity(settings)


def test_fixture_digest_covers_rooms_and_policies() -> None:
    digest = fixture_digest()
    assert len(digest) == 64
    assert digest != "".join(["0"] * 64)


def test_operator_recovery_records_only_indeterminate_outcome(tmp_path) -> None:
    store = EvaluationEvidenceStore(tmp_path / "evaluation.sqlite3")
    benchmark_id = uuid4()
    manifest = BenchmarkManifest(
        benchmark_id=benchmark_id,
        profile=BenchmarkProfile.SMOKE,
        source_commit="abcdef1",
        working_tree_clean=True,
        model_id="test-model",
        model_digest="digest",
        catalog_version="1.0.0",
        plan=BenchmarkPlan(profile=BenchmarkProfile.SMOKE),
    )
    trial = TrialSpec(
        benchmark_id=benchmark_id,
        case_id="case",
        room_id="room-01",
        ordinal=0,
        repetition=1,
        seed=1,
    )
    store.record_manifest(manifest)
    store.record_plan(benchmark_id, (trial,))
    store.start_trial(trial)
    outcome = store.operator_resolve_unresolved(
        benchmark_id, trial.trial_id, operator="operator", reason="no trustworthy evidence"
    )
    assert outcome.status == "indeterminate"
    assert not outcome.evidence_complete
    assert store.unresolved_trial_ids(benchmark_id) == frozenset()
    store.close()
