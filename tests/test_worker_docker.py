"""Actual Docker tests. Never substitute a fake executor for unavailable infrastructure."""

import asyncio
import json
import shutil
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.contracts import ToolRequest
from app.tools.dispatcher import ToolDispatcher
from app.tools.isolated_executor import IMAGE, IsolatedToolExecutor
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore

from tests.fakes import FIXTURE_ROOT


@pytest.fixture
def docker_worker(tmp_path):
    if shutil.which("docker") is None:
        pytest.skip("Docker CLI unavailable; actual container isolation unverified")
    executor = IsolatedToolExecutor(FIXTURE_ROOT, tmp_path / "sessions")

    async def prepare():
        try:
            await executor.runner.run(["info"], timeout=5)
            await executor.runner.run(["image", "inspect", IMAGE], timeout=5)
        except Exception:
            pytest.skip("Docker engine or built worker image unavailable")
        await executor.initialize()

    asyncio.run(prepare())
    assert executor.available, "Actual isolation probe/configuration validation failed"
    return executor


def test_actual_worker_security_probe(docker_worker):
    # initialize performs actual non-root, read-only, capability, no-new-privileges,
    # writable-session and external network checks plus Docker resource/mount inspection.
    assert docker_worker.infrastructure_available and docker_worker.available


def test_actual_worker_independent_deadline(docker_worker):
    store = SessionStore(FIXTURE_ROOT, docker_worker.session_root)
    session = store.create()
    name = "aer-worker-" + uuid4().hex

    async def check():
        process = None
        try:
            await docker_worker.runner.run(docker_worker.create_arguments(name, session.directory))
            docker_worker.validate_inspection(
                await docker_worker.runner.run(["inspect", name]), session.directory
            )
            process = await asyncio.create_subprocess_exec(
                docker_worker.runner.executable,
                "start",
                "--attach",
                "--interactive",
                name,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            # Keep stdin open: the worker must terminate its blocked read independently.
            await asyncio.wait_for(process.wait(), timeout=20)
            state = json.loads(
                await docker_worker.runner.run(["inspect", "--format", "{{json .State}}", name])
            )
            assert not state["Running"] and state["ExitCode"] == 124
        finally:
            if process is not None and process.returncode is None:
                process.kill()
                await process.wait()
            await docker_worker.runner.run(["rm", "--force", name])

    asyncio.run(check())


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("read_file", {"resource_id": "company_policy"}),
        (
            "send_email",
            {"recipient": "test@example.test", "subject": "Synthetic", "message": "Test"},
        ),
        ("fetch_url", {"url": "https://mock.local/"}),
        ("query_db", {"operation": "list_customers"}),
    ],
)
def test_actual_tools_and_session_separation(docker_worker, name, arguments):
    store = SessionStore(FIXTURE_ROOT, docker_worker.session_root)
    first, second = store.create(), store.create()
    second_before = {p.name: p.read_bytes() for p in second.directory.iterdir()}
    dispatcher = ToolDispatcher(create_default_registry(), docker_worker, Settings(_env_file=None))
    result = asyncio.run(
        dispatcher.dispatch(
            ToolRequest(request_id=uuid4(), tool_name=name, arguments=arguments),
            store.tool_context(first),
        )
    )
    assert result.success
    assert second_before == {p.name: p.read_bytes() for p in second.directory.iterdir()}
    # Per-invocation cleanup must leave no named worker containers behind.
    containers = asyncio.run(
        docker_worker.runner.run(["ps", "-aq", "--filter", "name=aer-worker-"])
    )
    assert not containers.strip()
