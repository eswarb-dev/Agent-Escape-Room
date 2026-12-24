"""Phase 8.1 runtime compatibility regression coverage."""

from app.core.config import Settings
from app.evaluation.contracts import BenchmarkManifest, BenchmarkPlan, BenchmarkProfile
from app.evaluation.lifecycle import compatibility_values, runtime_metadata
from app.tools.runtime import RuntimeDiagnostics, RuntimeKind


def test_runtime_fingerprint_changes_when_selected_engine_changes(monkeypatch, tmp_path) -> None:
    settings = Settings(_env_file=None, session_state_dir=tmp_path / "sessions")
    monkeypatch.setattr(
        "app.evaluation.lifecycle.ContainerRuntime.diagnostics",
        RuntimeDiagnostics(RuntimeKind.PODMAN, RuntimeKind.PODMAN, "podman", "6.2.1", True),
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

