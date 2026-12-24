"""Trusted container-runtime selection and diagnostics.

Runtime selection is application-owned configuration. The model and tool
requests never influence the executable, image, mounts, or security flags.
"""

import shutil
import subprocess
import time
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
        self._diagnostic_cache: RuntimeDiagnostics | None = None
        self._diagnostic_at = 0.0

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
        if self._diagnostic_cache is not None and time.monotonic() - self._diagnostic_at < 5:
            return self._diagnostic_cache
        if self.kind is None or self.executable is None:
            result = RuntimeDiagnostics(
                self.requested, None, None, None, False, "runtime_executable_unavailable"
            )
            self._diagnostic_cache, self._diagnostic_at = result, time.monotonic()
            return result
        try:
            process_result = subprocess.run(
                [self.executable, "version", "--format", "{{.Client.Version}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            version = process_result.stdout.strip() or None
            if process_result.returncode:
                result = RuntimeDiagnostics(
                    self.requested,
                    self.kind,
                    self.executable,
                    version,
                    False,
                    "runtime_version_failed",
                )
                self._diagnostic_cache, self._diagnostic_at = result, time.monotonic()
                return result
            engine = subprocess.run(
                [self.executable, "info", "--format", "{{json .}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if engine.returncode:
                result = RuntimeDiagnostics(
                    self.requested,
                    self.kind,
                    self.executable,
                    version,
                    False,
                    "runtime_engine_unreachable",
                )
                self._diagnostic_cache, self._diagnostic_at = result, time.monotonic()
                return result
            result = RuntimeDiagnostics(self.requested, self.kind, self.executable, version, True)
            self._diagnostic_cache, self._diagnostic_at = result, time.monotonic()
            return result
        except (OSError, subprocess.SubprocessError):
            result = RuntimeDiagnostics(
                self.requested, self.kind, self.executable, None, False, "runtime_unreachable"
            )
            self._diagnostic_cache, self._diagnostic_at = result, time.monotonic()
            return result
