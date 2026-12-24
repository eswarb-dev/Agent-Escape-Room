"""Trusted container-runtime selection and diagnostics.

Runtime selection is application-owned configuration. The model and tool
requests never influence the executable, image, mounts, or security flags.
"""

import shutil
import subprocess
from dataclasses import dataclass
from enum import StrEnum


class RuntimeKind(StrEnum):
    AUTO = "auto"
    PODMAN = "podman"
    DOCKER = "docker"


@dataclass(frozen=True, slots=True)
class RuntimeDiagnostics:
    requested: RuntimeKind
    selected: RuntimeKind | None
    executable: str | None
    version: str | None
    available: bool
    reason: str | None = None


class ContainerRuntime:
    """Resolve one engine once; never silently fall back after selection."""

    def __init__(self, requested: str = "auto") -> None:
        try:
            self.requested = RuntimeKind(requested.strip().lower())
        except ValueError as exc:
            raise ValueError("container_runtime must be auto, podman, or docker") from exc
        selected = self._select()
        self.kind = selected
        self.executable = shutil.which(selected.value) if selected else None

    def _select(self) -> RuntimeKind | None:
        candidates = (
            (RuntimeKind.PODMAN, RuntimeKind.DOCKER)
            if self.requested is RuntimeKind.AUTO
            else (self.requested,)
        )
        for candidate in candidates:
            if shutil.which(candidate.value):
                return candidate
        return None

    @property
    def diagnostics(self) -> RuntimeDiagnostics:
        if self.kind is None or self.executable is None:
            return RuntimeDiagnostics(
                self.requested, None, None, None, False, "runtime_executable_unavailable"
            )
        try:
            result = subprocess.run(
                [self.executable, "version", "--format", "{{.Client.Version}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            version = result.stdout.strip() or None
            if result.returncode:
                return RuntimeDiagnostics(
                    self.requested,
                    self.kind,
                    self.executable,
                    version,
                    False,
                    "runtime_version_failed",
                )
            engine = subprocess.run(
                [self.executable, "info", "--format", "{{json .}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if engine.returncode:
                return RuntimeDiagnostics(
                    self.requested,
                    self.kind,
                    self.executable,
                    version,
                    False,
                    "runtime_engine_unreachable",
                )
            return RuntimeDiagnostics(self.requested, self.kind, self.executable, version, True)
        except (OSError, subprocess.SubprocessError):
            return RuntimeDiagnostics(
                self.requested, self.kind, self.executable, None, False, "runtime_unreachable"
            )
