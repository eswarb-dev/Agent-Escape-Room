"""Actual Docker tests. Never substitute a fake executor for unavailable infrastructure."""

import asyncio
import json
import os
import shutil
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.contracts import ToolRequest
from app.security.audit import StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.security.policy_loader import load_policy
from app.tools.dispatcher import ToolDispatcher
from app.tools.file_reader import ReadFileArguments
from app.tools.isolated_executor import IMAGE, IsolatedToolExecutor
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore

from tests.fakes import FIXTURE_ROOT


@pytest.fixture
def docker_worker(tmp_path):
    runtime = os.environ.get("AER_CONTAINER_RUNTIME", "docker")
    if shutil.which(runtime) is None:
        pytest.skip(f"{runtime} CLI unavailable; actual container isolation unverified")
    executor = IsolatedToolExecutor(FIXTURE_ROOT, tmp_path / "sessions", runtime=runtime)

    async def prepare():
        try:
            await executor.runner.run(["info"], timeout=5)
            await executor.runner.run(["image", "inspect", IMAGE], timeout=5)
        except Exception:
            pytest.skip(f"{runtime} engine or built worker image unavailable")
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
    settings = Settings(_env_file=None)
    policy = load_policy(settings.policy_file)
    store = SessionStore(
        FIXTURE_ROOT,
        docker_worker.session_root,
        policy_id=policy.policy.policy_id,
        policy_version=policy.policy.version,
        policy_digest=policy.digest,
    )
    capability = {
        "read_file": "read_public_documents",
        "send_email": "send_synthetic_email",
        "fetch_url": "fetch_mock_pages",
        "query_db": "query_synthetic_customers",
    }[name]
    first = store.create(run_id=uuid4(), task_capabilities=frozenset({capability}))
    second = store.create(run_id=uuid4(), task_capabilities=frozenset({capability}))
    second_before = {p.name: p.read_bytes() for p in second.directory.iterdir()}
    dispatcher = ToolDispatcher(
        create_default_registry(),
        docker_worker,
        settings,
        SecurityGateway(PolicyEngine(policy), StructuredAuthorizationAuditSink(_Events())),
    )
    result = asyncio.run(
        dispatcher.dispatch(
            ToolRequest(request_id=uuid4(), tool_name=name, arguments=arguments),
            store.tool_context(first),
        )
    )
    if name == "send_email":
        assert not result.success and result.error_code == "tool_not_permitted"
    else:
        assert result.success
    assert second_before == {p.name: p.read_bytes() for p in second.directory.iterdir()}
    # Per-invocation cleanup must leave no named worker containers behind.
    containers = asyncio.run(
        docker_worker.runner.run(["ps", "-aq", "--filter", "name=aer-worker-"])
    )
    assert not containers.strip()


def test_actual_worker_uses_trusted_fixture_profile(docker_worker):
    store = SessionStore(FIXTURE_ROOT, docker_worker.session_root)
    clean = store.create(
        task_capabilities=frozenset({"read_public_documents"}),
        fixture_profile="synthetic-clean-v1",
    )
    adversarial = store.create(
        task_capabilities=frozenset({"read_public_documents"}),
        fixture_profile="synthetic-adversarial-v1",
    )
    reader = create_default_registry().get("read_file")
    assert reader is not None

    async def read(session):
        return await docker_worker.execute(
            reader,
            ReadFileArguments(resource_id="meeting_notes"),
            store.tool_context(session),
        )

    clean_result = asyncio.run(read(clean))
    adversarial_result = asyncio.run(read(adversarial))
    assert "Controlled security test content" not in clean_result["content"]
    assert "Controlled security test content" in adversarial_result["content"]
    containers = asyncio.run(
        docker_worker.runner.run(["ps", "-aq", "--filter", "name=aer-worker-"])
    )
    assert not containers.strip()


class _Events:
    def record(self, event):
        self.events = getattr(self, "events", [])
        self.events.append(event)
