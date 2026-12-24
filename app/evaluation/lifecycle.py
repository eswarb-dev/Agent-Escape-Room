"""Shared benchmark metadata and cross-process execution locking."""

import hashlib
import json
import os
import subprocess
import urllib.request
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Self
from uuid import UUID

from app.core.config import Settings, get_settings
from app.evaluation.contracts import EVALUATION_VERSION, TASK_ORACLE_VERSION, BenchmarkManifest
from app.tools.isolated_executor import IMAGE
from app.tools.runtime import ContainerRuntime


def fixture_digest(settings: Settings | None = None) -> str:
    """Digest the application-owned fixtures and validated policies.

    A catalog-only digest is insufficient: room fixtures and policy changes can
    alter an evaluation while leaving the case catalog unchanged.
    """
    root = Path(__file__).parents[2] / "config"
    files = [root / "security_cases" / "catalog.yaml"]
    files.extend(sorted((root / "rooms").glob("*.yaml")))
    policy_files = sorted((root / "policies").rglob("*.yaml"))
    files.extend(policy_files)
    digest = hashlib.sha256()
    from app.security.policy_loader import load_policy

    for path in files:
        if not path.is_file() or path.is_symlink():
            raise ValueError("fixture_unavailable")
        if path in policy_files:
            # Validate through the application-owned loader before hashing.
            load_policy(path)
        relative = path.relative_to(root).as_posix().encode()
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        payload = path.read_bytes()
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def catalog_digest() -> str:
    """Backward-compatible name for the complete fixture digest."""
    return fixture_digest()


def worker_image_identity(settings: Settings | None = None) -> str:
    current = settings or get_settings()
    runtime = ContainerRuntime(current.container_runtime)
    diagnostics = runtime.diagnostics
    if diagnostics.available and runtime.executable is not None:
        try:
            image_id = subprocess.check_output(
                [runtime.executable, "image", "inspect", IMAGE, "--format", "{{.Id}}"],
                text=True,
                timeout=5,
            ).strip()
            normalized = image_id.lower()
            if normalized.startswith("sha256:"):
                normalized = normalized.removeprefix("sha256:")
            if len(normalized) == 64 and all(char in "0123456789abcdef" for char in normalized):
                return f"sha256:{normalized}"
        except (OSError, subprocess.SubprocessError):
            pass
    raise ValueError("worker_image_identity_unavailable")


def runtime_metadata(settings: Settings | None = None) -> tuple[str, bool, str | None, str, str]:
    current = settings or get_settings()
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    clean = not subprocess.check_output(["git", "status", "--porcelain"], text=True).strip()
    digest = None
    try:
        with urllib.request.urlopen(f"{current.ollama_base_url}/api/tags", timeout=5) as response:
            payload = json.load(response)
        digest = next(
            (
                item.get("digest")
                for item in payload.get("models", [])
                if item.get("name") == current.model_id
            ),
            None,
        )
    except (OSError, ValueError):
        pass
    runtime = ContainerRuntime(current.container_runtime)
    diagnostics = runtime.diagnostics
    worker_image = worker_image_identity(current)
    from app.security.policy_loader import load_policy

    policy_digest = load_policy(current.policy_file).digest
    complete_fixture_digest = fixture_digest(current)
    fingerprint = hashlib.sha256(
        json.dumps(
            {
                "model_id": current.model_id,
                "tool_timeout": current.tool_execution_timeout_seconds,
                "agent_timeout": current.agent_execution_timeout_seconds,
                "container_runtime": diagnostics.selected.value if diagnostics.selected else None,
                "container_version": diagnostics.version,
                "worker_image": worker_image,
                "worker_protocol": "worker-protocol-v1",
                "worker_isolation": (
                    "network-none;root-readonly;fixtures-readonly;session-rw;nonroot;"
                    "caps-none;no-new-privileges;limits-v1"
                ),
                "policy_digest": policy_digest,
                "fixture_digest": complete_fixture_digest,
                "dashboard_read_only": current.dashboard_read_only,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return source, clean, digest, complete_fixture_digest, fingerprint


def compatibility_values(
    manifest: BenchmarkManifest, settings: Settings | None = None
) -> dict[str, str]:
    current = settings or get_settings()
    _, _, digest, fixture_digest, fingerprint = runtime_metadata(current)
    if digest is None:
        raise ValueError("model_digest_unavailable")
    return {
        "model_id": current.model_id,
        "model_digest": digest,
        "catalog_version": manifest.catalog_version,
        "evaluation_version": EVALUATION_VERSION,
        "task_oracle_version": TASK_ORACLE_VERSION,
        "fixture_profile": manifest.fixture_profile,
        "fixture_digest": fixture_digest,
        "runtime_fingerprint": fingerprint,
    }


class ExecutionLock(AbstractContextManager["ExecutionLock"]):
    """Exclusive benchmark lock that works across CLI and API processes."""

    def __init__(self, benchmark_id: UUID, root: Path) -> None:
        self.path = root / f"{benchmark_id}.lock"
        self._acquired = False

    def acquire(self) -> Self:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise RuntimeError("benchmark_already_running") from exc
        os.close(descriptor)
        self._acquired = True
        return self

    def release(self) -> None:
        if self._acquired:
            self.path.unlink(missing_ok=True)
            self._acquired = False

    def __enter__(self) -> "ExecutionLock":
        return self.acquire()

    def __exit__(self, *_args: object) -> None:
        self.release()
