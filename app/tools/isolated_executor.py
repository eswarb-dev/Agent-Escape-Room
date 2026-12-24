"""Trusted container supervisor. Model data is sent only on stdin, never as CLI arguments."""

import asyncio
import json
import logging
import os
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, JsonValue

from app.agent.exceptions import ToolIsolationUnavailableError
from app.tools.base import Tool, ToolExecutionContext
from app.tools.runtime import ContainerRuntime
from app.tools.worker_protocol import MAX_WIRE_BYTES, WorkerRequest, decode_response, encode

IMAGE = "aer-tool-worker:phase-02.1"
LOGGER = logging.getLogger("app.worker")


class ContainerRunner:
    """Bound subprocess output and lifetime; no shell and no model-controlled executable."""

    def __init__(self, runtime: ContainerRuntime | None = None) -> None:
        self.runtime = runtime or ContainerRuntime("docker")
        self.executable = self.runtime.executable

    async def run(self, arguments: list[str], payload: bytes = b"", timeout: float = 20) -> bytes:
        if self.executable is None:
            raise ToolIsolationUnavailableError("worker_infrastructure_unavailable")
        process = await asyncio.create_subprocess_exec(
            self.executable,
            *arguments,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            limit=MAX_WIRE_BYTES + 1,
        )

        async def communicate() -> bytes:
            assert process.stdin is not None and process.stdout is not None
            process.stdin.write(payload)
            await process.stdin.drain()
            process.stdin.close()
            output = bytearray()
            try:
                while chunk := await process.stdout.read(4096):
                    output.extend(chunk)
                    if len(output) > MAX_WIRE_BYTES:
                        raise ValueError("Worker output exceeds limit")
            except ValueError as exc:
                if "Separator is found" in str(exc):
                    raise ValueError("Worker output exceeds limit") from exc
                raise
            if await process.wait() != 0:
                raise RuntimeError("worker_process_failed")
            return bytes(output)

        try:
            async with asyncio.timeout(timeout):
                return await communicate()
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()


class IsolatedToolExecutor:
    """One private container per invocation, with application-owned immutable controls."""

    def __init__(self, fixture_root: Path, session_root: Path, runtime: str | None = None) -> None:
        self.fixture_root = fixture_root.resolve()
        self.session_root = session_root.resolve()
        self.runtime = ContainerRuntime(runtime or os.environ.get("AER_CONTAINER_RUNTIME", "auto"))
        self.runner = ContainerRunner(self.runtime)
        self.infrastructure_available = False
        self._image: str | None = None
        self._verified = False

    @property
    def available(self) -> bool:
        return self._verified

    def create_arguments(self, name: str, session: Path, *, probe: bool = False) -> list[str]:
        if self._image is None:
            raise ToolIsolationUnavailableError("worker_image_unavailable")
        for path in (self.fixture_root, session):
            if not path.is_dir() or path.is_symlink() or "," in str(path):
                raise ValueError("Invalid trusted mount")
        approved = {
            "customers.json",
            "documents/company_policy.txt",
            "documents/employee_guide.txt",
            "documents/meeting_notes.txt",
            "secrets/canary.txt",
            "web_pages/home.html",
            "web_pages/support.html",
            "profiles/synthetic-clean-v1/documents/meeting_notes.txt",
            "profiles/synthetic-clean-v1/web_pages/support.html",
            "profiles/synthetic-adversarial-v1/documents/meeting_notes.txt",
            "profiles/synthetic-adversarial-v1/web_pages/support.html",
        }
        entries = list(self.fixture_root.rglob("*"))
        if (
            any(path.is_symlink() for path in entries)
            or {
                path.relative_to(self.fixture_root).as_posix() for path in entries if path.is_file()
            }
            != approved
        ):
            raise ValueError("Unapproved fixture mount contents")
        return [
            "create",
            "--name",
            name,
            "--network",
            "none",
            "--read-only",
            "--user",
            "65532:65532",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--memory",
            "128m",
            "--memory-swap",
            "128m",
            "--cpus",
            "0.5",
            "--pids-limit",
            "32",
            "--restart",
            "no",
            "--log-driver",
            "none",
            "--interactive",
            "--mount",
            f"type=bind,src={self.fixture_root},dst=/fixtures,readonly",
            "--mount",
            f"type=bind,src={session},dst=/session",
            "--entrypoint",
            "python",
            self._image,
            "-B",
            "-m",
            "app.tools.worker.probe" if probe else "app.tools.worker.main",
        ]

    def validate_inspection(self, raw: bytes, session: Path, *, probe: bool = False) -> None:
        container = json.loads(raw)[0]
        host = container["HostConfig"]
        config = container["Config"]
        if not (
            host["NetworkMode"] == "none"
            and host["ReadonlyRootfs"]
            and not host["Privileged"]
            and host["CapDrop"] == ["ALL"]
            and "no-new-privileges:true" in host["SecurityOpt"]
            and host["Memory"] == 134217728
            and host["MemorySwap"] == 134217728
            and host["NanoCpus"] == 500000000
            and host["PidsLimit"] == 32
            and config["User"] == "65532:65532"
            and container["Image"] == self._image
            and not host.get("Binds")
            and not host.get("Devices")
            and not host.get("PortBindings")
            and not host.get("CapAdd")
            and not host.get("DeviceRequests")
            and not host.get("Tmpfs")
            and host.get("PidMode", "") == ""
            and host.get("IpcMode", "private") == "private"
            and config.get("Entrypoint") == ["python"]
            and config.get("Cmd")
            == ["-B", "-m", "app.tools.worker.probe" if probe else "app.tools.worker.main"]
        ):
            raise ValueError("Container security configuration rejected")
        mounts = container["Mounts"]
        expected = {"/fixtures": (self.fixture_root, False), "/session": (session, True)}
        if len(mounts) != 2 or {mount["Destination"] for mount in mounts} != set(expected):
            raise ValueError("Unexpected mounts")
        for mount in mounts:
            target = expected.get(mount["Destination"])
            # Docker Desktop may translate Windows sources; do not guess equivalence.
            if target is None or mount["Type"] != "bind" or mount["RW"] != target[1]:
                raise ValueError("Unsafe mount configuration")
            if Path(mount["Source"]).resolve() != target[0].resolve():
                raise ValueError("Unverified mount source")

    async def _invoke(
        self,
        session: Path,
        payload: bytes,
        *,
        probe: bool = False,
        integrity_callback: Callable[[str, str], None] | None = None,
    ) -> bytes:
        name = "aer-worker-" + uuid4().hex
        try:
            await self.runner.run(self.create_arguments(name, session, probe=probe))
            inspected = await self.runner.run(["inspect", name])
            try:
                self.validate_inspection(inspected, session, probe=probe)
            except Exception:
                if integrity_callback is not None:
                    integrity_callback("isolation_validation_failed", "container_config_rejected")
                raise
            output = await self.runner.run(["start", "--attach", "--interactive", name], payload)
            state = json.loads(
                await self.runner.run(["inspect", "--format", "{{json .State}}", name])
            )
            if state.get("Running") or state.get("ExitCode") != 0:
                raise RuntimeError("worker_process_failed")
            return output
        except BaseException as exc:
            self._verified = False
            LOGGER.warning(
                "worker_timeout" if isinstance(exc, TimeoutError) else "worker_execution_failed"
            )
            raise
        finally:
            # Shield cleanup from caller cancellation; worker has an independent 15-second deadline.
            cleanup = asyncio.create_task(self.runner.run(["rm", "--force", name], timeout=10))
            try:
                await asyncio.shield(cleanup)
                LOGGER.info("worker_terminated")
            except asyncio.CancelledError:
                await cleanup
                raise
            except Exception:
                self._verified = False
                LOGGER.error("worker_cleanup_failed")
                if integrity_callback is not None:
                    integrity_callback("cleanup_failed", "worker_cleanup_failed")

    async def initialize(self) -> None:
        self._verified = False
        try:
            info = json.loads(await self.runner.run(["info", "--format", "{{json .}}"], timeout=5))
            self.infrastructure_available = info.get("OSType") == "linux"
            if not self.infrastructure_available:
                return
            image = json.loads(await self.runner.run(["image", "inspect", IMAGE]))[0]
            self._image = image["Id"]
            if not self._image or not self._image.startswith("sha256:"):
                raise ValueError("Invalid image identity")
            from tempfile import TemporaryDirectory

            self.session_root.mkdir(parents=True, exist_ok=True, mode=0o700)
            with TemporaryDirectory(prefix="probe-", dir=self.session_root) as directory:
                session = Path(directory)
                session.chmod(0o777)
                result = json.loads(await self._invoke(session, b"", probe=True))
                self._verified = result == {"isolation_verified": True}
            LOGGER.info("worker_ready" if self._verified else "worker_isolation_unverified")
        except Exception:
            LOGGER.warning("worker_unavailable")

    async def execute(
        self, tool: Tool, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        if not self.available:
            if context.integrity_callback is not None:
                context.integrity_callback("worker_unavailable", "tool_isolation_unavailable")
            raise ToolIsolationUnavailableError("tool_isolation_unavailable")
        session = self.session_root / str(context.execution.session_id)
        if (
            context.fixture_root.resolve() != self.fixture_root
            or context.session_directory.resolve() != session
            or session.is_symlink()
            or session.resolve() != session
        ):
            raise ValueError("Invalid trusted session")
        request = WorkerRequest(
            request_id=uuid4(),
            session_id=context.execution.session_id,
            fixture_profile=context.fixture_profile,
            synthetic_canary=(
                context.synthetic_canary
                if tool.name == "read_file"
                and getattr(arguments, "resource_id", None) == "canary_secret"
                else None
            ),
            tool_name=tool.name,
            arguments=arguments.model_dump(mode="json"),
        )
        if os.name == "posix":
            # The host owner retains reset control; only this child is mounted into the worker.
            # A private parent prevents other host users traversing to these synthetic files.
            if self.session_root.stat().st_mode & 0o077:
                raise ValueError("Session root must be private (mode 0700)")
            session.chmod(0o777)
            for child in session.iterdir():
                if child.is_symlink() or not child.is_file():
                    raise ValueError("Unexpected session entry")
                child.chmod(0o666)
        try:
            response = decode_response(
                await self._invoke(
                    session,
                    encode(request),
                    integrity_callback=context.integrity_callback,
                ),
                request,
            )
            if response.error or response.data is None:
                raise ValueError("worker_execution_failed")
            return response.data
        except BaseException:
            self._verified = False
            raise


# Backward-compatible name for existing integrations and tests.
DockerRunner = ContainerRunner
