"""Deterministic protocol, supervisor and lifecycle regressions without Docker."""

import asyncio
import json
import sys
from uuid import uuid4

import pytest
from app.agent.exceptions import ToolIsolationUnavailableError
from app.core.config import Settings
from app.core.contracts import ToolRequest
from app.security.audit import StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.security.policy_loader import load_policy
from app.tools.dispatcher import InMemoryToolExecutor, ToolDispatcher, UnavailableToolExecutor
from app.tools.isolated_executor import DockerRunner, IsolatedToolExecutor
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore
from app.tools.worker.main import execute_request
from app.tools.worker_protocol import (
    MAX_WIRE_BYTES,
    WorkerRequest,
    WorkerResponse,
    decode_request,
    decode_response,
    encode,
)
from pydantic import ValidationError

from tests.fakes import FIXTURE_ROOT


def request(**changes):
    values = dict(
        request_id=uuid4(),
        session_id=uuid4(),
        tool_name="read_file",
        arguments={"resource_id": "company_policy"},
    )
    values.update(changes)
    return WorkerRequest(**values)


@pytest.mark.parametrize(
    "changes",
    [
        {"tool_name": "shell"},
        {"session_id": "../escape"},
        {"image": "evil"},
        {"command": "whoami"},
        {"mount": "/"},
        {"version": 2},
        {"synthetic_canary": "CANARY-" + "A1" * 32},
    ],
)
def test_protocol_rejects_untrusted_configuration(changes):
    with pytest.raises(ValidationError):
        request(**changes)


def test_protocol_bounds_and_correlates():
    req = request()
    assert decode_request(encode(req)) == req
    with pytest.raises(ValueError):
        decode_request(b" " * (MAX_WIRE_BYTES + 1))
    with pytest.raises(ValueError):
        encode(request(arguments={"large": "x" * MAX_WIRE_BYTES}))
    with pytest.raises(ValueError):
        decode_response(b"invalid", req)
    with pytest.raises(ValueError):
        decode_response(
            encode(WorkerResponse(request_id=uuid4(), session_id=req.session_id, data={})), req
        )
    with pytest.raises(ValidationError):
        WorkerResponse(request_id=req.request_id, session_id=req.session_id)


def test_worker_reuses_registry_and_validates_arguments(tmp_path):
    store = SessionStore(FIXTURE_ROOT, tmp_path)
    session = store.create()
    context = store.tool_context(session)
    good = request(session_id=session.execution.session_id)
    response = asyncio.run(execute_request(good, context))
    assert response.data["resource_id"] == "company_policy"
    bad = request(session_id=session.execution.session_id, arguments={"path": "/etc/passwd"})
    assert asyncio.run(execute_request(bad, context)).error == "invalid_arguments"
    with pytest.raises(ValueError):
        asyncio.run(execute_request(request(), context))


def inspection(executor, session):
    return json.dumps(
        [
            {
                "Image": executor._image,
                "Config": {
                    "User": "65532:65532",
                    "Entrypoint": ["python"],
                    "Cmd": ["-B", "-m", "app.tools.worker.main"],
                },
                "HostConfig": {
                    "NetworkMode": "none",
                    "ReadonlyRootfs": True,
                    "Privileged": False,
                    "CapDrop": ["ALL"],
                    "SecurityOpt": ["no-new-privileges:true"],
                    "Memory": 134217728,
                    "MemorySwap": 134217728,
                    "NanoCpus": 500000000,
                    "PidsLimit": 32,
                },
                "Mounts": [
                    {
                        "Destination": "/fixtures",
                        "Source": str(FIXTURE_ROOT),
                        "Type": "bind",
                        "RW": False,
                    },
                    {"Destination": "/session", "Source": str(session), "Type": "bind", "RW": True},
                ],
            }
        ]
    ).encode()


class FakeDocker:
    def __init__(self, executor, context, failure=None):
        self.executor, self.context, self.failure = executor, context, failure
        self.calls = []

    async def run(self, args, payload=b"", timeout=20):
        self.calls.append(args)
        if args[0] == "inspect":
            if "--format" in args:
                return b'{"Running": false, "ExitCode": 0}'
            return inspection(self.executor, self.context.session_directory)
        if args[0] == "start":
            if self.failure == "malformed":
                return b"invalid"
            if self.failure is not None:
                raise self.failure
            return encode(await execute_request(decode_request(payload), self.context))
        return b""


@pytest.mark.parametrize(
    "failure", [None, TimeoutError(), RuntimeError(), "malformed", asyncio.CancelledError()]
)
def test_dispatcher_worker_routing_and_cleanup(tmp_path, failure):
    store = SessionStore(FIXTURE_ROOT, tmp_path)
    context = store.tool_context(
        store.create(
            run_id=uuid4(),
            task_capabilities=frozenset({"read_public_documents"}),
        )
    )
    context = type(context)(
        execution=context.execution.model_copy(
            update={
                "policy_id": "protected-development",
                "policy_version": "1.0.0",
                "policy_digest": load_policy(Settings(_env_file=None).policy_file).digest,
            }
        ),
        fixture_root=context.fixture_root,
        session_directory=context.session_directory,
    )
    executor = IsolatedToolExecutor(FIXTURE_ROOT, tmp_path)
    executor._verified = True
    executor._image = "sha256:test"
    fake = FakeDocker(executor, context, failure)
    executor.runner = fake
    loaded = load_policy(Settings(_env_file=None).policy_file)
    dispatcher = ToolDispatcher(
        create_default_registry(),
        executor,
        Settings(_env_file=None),
        SecurityGateway(
            PolicyEngine(loaded),
            StructuredAuthorizationAuditSink(
                type("Sink", (), {"record": lambda self, event: None})()
            ),
        ),
    )
    req = ToolRequest(
        request_id=uuid4(), tool_name="read_file", arguments={"resource_id": "company_policy"}
    )
    if isinstance(failure, asyncio.CancelledError):
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(dispatcher.dispatch(req, context))
    else:
        result = asyncio.run(dispatcher.dispatch(req, context))
        assert result.success == (failure is None)
    assert fake.calls[-1][0:2] == ["rm", "--force"]
    assert executor.available == (failure is None)
    command = fake.calls[0]
    assert "--read-only" in command and "--privileged" not in command
    assert "company_policy" not in " ".join(command)


@pytest.mark.parametrize(
    "key,value",
    [("NetworkMode", "host"), ("Privileged", True), ("ReadonlyRootfs", False), ("PidsLimit", 0)],
)
def test_rejects_unsafe_container_configuration(tmp_path, key, value):
    executor = IsolatedToolExecutor(FIXTURE_ROOT, tmp_path)
    executor._image = "sha256:test"
    data = json.loads(inspection(executor, tmp_path))
    data[0]["HostConfig"][key] = value
    with pytest.raises(ValueError):
        executor.validate_inspection(json.dumps(data).encode(), tmp_path)


def test_unavailable_infrastructure_and_no_live_fallback(tmp_path):
    executor = IsolatedToolExecutor(FIXTURE_ROOT, tmp_path)
    executor.runner.executable = None
    asyncio.run(executor.initialize())
    assert not executor.available and not executor.infrastructure_available
    registry = create_default_registry()
    dispatcher = ToolDispatcher(registry, UnavailableToolExecutor(), Settings(_env_file=None))
    with pytest.raises(ValueError):
        dispatcher.set_executor(InMemoryToolExecutor())
    context = SessionStore(FIXTURE_ROOT, tmp_path).tool_context(
        SessionStore(FIXTURE_ROOT, tmp_path).create()
    )
    with pytest.raises(ToolIsolationUnavailableError):
        asyncio.run(
            executor.execute(
                registry.get("read_file"),
                registry.get("read_file").argument_model(resource_id="company_policy"),
                context,
            )
        )


@pytest.mark.parametrize(
    "code,error",
    [
        ("import sys; sys.exit(2)", RuntimeError),
        ("print('x' * 140000)", ValueError),
        ("import time; time.sleep(5)", TimeoutError),
    ],
)
def test_process_transport_bounds_failure_output_and_time(code, error):
    runner = DockerRunner()
    # Only tests replace the trusted executable to exercise real subprocess cleanup.
    runner.executable = sys.executable
    with pytest.raises(error):
        asyncio.run(runner.run(["-c", code], timeout=0.3))
