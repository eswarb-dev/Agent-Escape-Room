"""Deterministic container-runtime selection tests."""

from app.tools.runtime import ContainerRuntime, RuntimeKind


def test_explicit_runtime_does_not_fallback(monkeypatch) -> None:
    def which(name: str) -> str | None:
        return None if name == "podman" else "docker"

    monkeypatch.setattr("app.tools.runtime.shutil.which", which)
    runtime = ContainerRuntime("podman")
    assert runtime.kind is None
    assert not runtime.diagnostics.available
    assert runtime.diagnostics.reason == "runtime_executable_unavailable"


def test_auto_prefers_podman(monkeypatch) -> None:
    monkeypatch.setattr("app.tools.runtime.shutil.which", lambda name: f"C:/{name}.exe")
    runtime = ContainerRuntime("auto")
    assert runtime.kind is RuntimeKind.PODMAN
    assert runtime.executable == "C:/podman.exe"


def test_invalid_runtime_is_rejected() -> None:
    try:
        ContainerRuntime("containerd")
    except ValueError as exc:
        assert "auto, podman, or docker" in str(exc)
    else:
        raise AssertionError("invalid runtime was accepted")
