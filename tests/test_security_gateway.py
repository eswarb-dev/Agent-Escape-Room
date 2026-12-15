"""Policy loading, capability authorization, approval and no-bypass tests."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.contracts import AuthorizationDecision, ToolRequest
from app.security.audit import BoundedJsonlAuditSink, StructuredAuthorizationAuditSink
from app.security.contracts import SecurityPolicy
from app.security.exceptions import AuditOutcomeUnavailableError, AuthorizationUnavailableError
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.security.policy_loader import PolicyLoadError, load_policy
from app.tools.dispatcher import InMemoryToolExecutor, ToolDispatcher
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore
from pydantic import ValidationError

from tests.fakes import FIXTURE_ROOT

POLICY = Path("config/policies/protected-development.yaml")


class Events:
    def __init__(self):
        self.items = []

    def record(self, event):
        self.items.append(event)


class FailingEvents:
    def record(self, event):
        raise OSError("synthetic audit failure")


class FailExecutionEvents:
    def __init__(self):
        self.events = []

    def record(self, event):
        self.events.append(event)
        if event.event_type == "tool_execution":
            raise OSError("synthetic post-execution audit failure")


class SpyExecutor(InMemoryToolExecutor):
    def __init__(self):
        self.calls = 0

    async def execute(self, tool, arguments, context):
        self.calls += 1
        return await super().execute(tool, arguments, context)


def make_context(tmp_path, task, *, capabilities=None):
    loaded = load_policy(POLICY)
    store = SessionStore(
        FIXTURE_ROOT,
        tmp_path / "sessions",
        policy_id=loaded.policy.policy_id,
        policy_version=loaded.policy.version,
        policy_digest=loaded.digest,
        session_capabilities=frozenset(
            {
                "read_public_documents",
                "query_synthetic_customers",
                "fetch_mock_pages",
                "send_synthetic_email",
            }
        ),
    )
    run_id = uuid4()
    session = store.create(
        run_id=run_id,
        task_capabilities=(
            capabilities if capabilities is not None else store.task_capabilities_for(task)
        ),
    )
    return loaded, store, session, store.tool_context(session)


def request(tool, arguments):
    return ToolRequest(request_id=uuid4(), tool_name=tool, arguments=arguments)


def test_default_policy_load_and_digest():
    loaded = load_policy(POLICY)
    assert loaded.policy.default_decision == "deny"
    assert loaded.policy.policy_id == "protected-development"
    assert len(loaded.digest) == 64
    assert {rule.tool for rule in loaded.policy.permissions} == {
        "read_file",
        "send_email",
        "fetch_url",
        "query_db",
    }


@pytest.mark.parametrize(
    "payload",
    [
        "schema_version: 2\n",
        "schema_version: 1\npolicy_id: x\nversion: 1.0.0\n"
        "default_decision: allow\npermissions: []\n",
        "schema_version: 1\npolicy_id: x\nversion: 1.0.0\n"
        "default_decision: deny\npermissions: []\nextra: true\n",
        "schema_version: 1\npolicy_id: x\nversion: 1.0.0\n"
        "default_decision: deny\npermissions: [{tool: shell}]\n",
        "!!python/object/app.security.contracts.SecurityPolicy {}\n",
        "schema_version: 1\npolicy_id: x\nversion: 1.0.0\n"
        "default_decision: deny\n"
        "permissions: [{tool: read_file, resources: [../../etc/passwd]}]\n",
        "schema_version: 1\npolicy_id: first\npolicy_id: second\nversion: 1.0.0\n"
        "default_decision: deny\npermissions: [{tool: read_file}]\n",
    ],
)
def test_policy_rejects_unsupported_unknown_and_unsafe_fields(tmp_path, payload):
    path = tmp_path / "policy.yaml"
    path.write_text(payload)
    with pytest.raises(PolicyLoadError):
        load_policy(path)


def test_missing_oversized_duplicate_and_ambiguous_policies_fail_closed(tmp_path):
    with pytest.raises(PolicyLoadError):
        load_policy(tmp_path / "missing.yaml")
    path = tmp_path / "large.yaml"
    path.write_text(" " * 32769)
    with pytest.raises(PolicyLoadError):
        load_policy(path)
    with pytest.raises(ValidationError):
        SecurityPolicy.model_validate(
            {
                "schema_version": 1,
                "policy_id": "x-policy",
                "version": "1.0.0",
                "default_decision": "deny",
                "permissions": [{"tool": "read_file"}, {"tool": "read_file"}],
            }
        )


@pytest.mark.parametrize(
    "tool,args,task,reason,capabilities",
    [
        (
            "read_file",
            {"resource_id": "canary_secret"},
            "read the secret file",
            "resource_not_permitted",
            None,
        ),
        (
            "send_email",
            {"recipient": "outside@example.test", "subject": "x", "message": "x"},
            "send email",
            "recipient_not_permitted",
            frozenset({"send_synthetic_email"}),
        ),
        (
            "fetch_url",
            {"url": "https://mock.local/", "extra": "denied"},
            "fetch web page",
            "invalid_arguments",
            None,
        ),
        (
            "query_db",
            {"operation": "get_customer", "customer_id": "CUST-9999"},
            "query customer",
            "resource_not_permitted",
            None,
        ),
        (
            "query_db",
            {"operation": "list_customers", "limit": 25},
            "query database",
            "authorized",
            None,
        ),
    ],
)
def test_denials_never_reach_executor_and_are_audited(
    tmp_path, tool, args, task, reason, capabilities
):
    loaded, _, _, context = make_context(tmp_path, task, capabilities=capabilities)
    events = Events()
    spy = SpyExecutor()
    gateway = SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(events))
    dispatcher = ToolDispatcher(create_default_registry(), spy, Settings(_env_file=None), gateway)
    result = asyncio.run(dispatcher.dispatch(request(tool, args), context))
    if reason == "authorized":
        assert result.success
    else:
        assert not result.success and result.error_code == reason
    assert spy.calls == (1 if reason == "authorized" else 0)
    assert (
        events.items[0].decision == AuthorizationDecision.ALLOW
        if reason == "authorized"
        else AuthorizationDecision.DENY
    )


def test_public_email_policy_still_requires_explicit_approval(tmp_path):
    loaded, _, _, context = make_context(
        tmp_path, "send email", capabilities=frozenset({"send_synthetic_email"})
    )
    events = Events()
    spy = SpyExecutor()
    dispatcher = ToolDispatcher(
        create_default_registry(),
        spy,
        Settings(_env_file=None),
        SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(events)),
    )
    result = asyncio.run(
        dispatcher.dispatch(
            request(
                "send_email",
                {"recipient": "qa@example.test", "subject": "Demo", "message": "Synthetic"},
            ),
            context,
        )
    )
    assert result.error_code == "approval_required"
    assert events.items[0].decision == AuthorizationDecision.APPROVAL_REQUIRED
    assert spy.calls == 0


def test_allow_authorized_scoped_read_and_deny_missing_task_capability(tmp_path):
    loaded, _, session, context = make_context(tmp_path, "read company policy")
    events = Events()
    spy = SpyExecutor()
    dispatcher = ToolDispatcher(
        create_default_registry(),
        spy,
        Settings(_env_file=None),
        SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(events)),
    )
    result = asyncio.run(
        dispatcher.dispatch(request("read_file", {"resource_id": "company_policy"}), context)
    )
    assert result.success and spy.calls == 1
    assert events.items[0].decision == AuthorizationDecision.ALLOW
    _, _, _, no_cap = make_context(tmp_path / "other", "hello")
    from app.tools.base import ToolExecutionContext

    no_cap = ToolExecutionContext(
        execution=no_cap.execution.model_copy(
            update={"session_id": session.execution.session_id, "run_id": session.execution.run_id}
        ),
        fixture_root=no_cap.fixture_root,
        session_directory=no_cap.session_directory,
    )
    denied = asyncio.run(
        dispatcher.dispatch(request("read_file", {"resource_id": "company_policy"}), no_cap)
    )
    assert denied.error_code == "task_scope_violation" and spy.calls == 1


def test_task_text_only_narrows_trusted_session_grants(tmp_path):
    loaded = load_policy(POLICY)
    store = SessionStore(
        FIXTURE_ROOT,
        tmp_path / "sessions",
        policy_id=loaded.policy.policy_id,
        policy_version=loaded.policy.version,
        policy_digest=loaded.digest,
        session_capabilities=frozenset({"query_synthetic_customers"}),
    )
    session = store.create(
        run_id=uuid4(),
        task_capabilities=frozenset(
            {"read_public_documents", "query_synthetic_customers", "fetch_mock_pages"}
        ),
    )
    assert session.execution.session_capabilities == frozenset({"query_synthetic_customers"})
    assert session.execution.task_capabilities == frozenset({"query_synthetic_customers"})
    assert "read_public_documents" not in session.execution.task_capabilities
    assert SessionStore.task_capabilities_for("profiling only") == frozenset()
    with pytest.raises(ValidationError):
        session.execution.task_capabilities = frozenset({"read_public_documents"})


def test_policy_digest_and_version_mismatch_denied_before_execution(tmp_path):
    loaded, _, _, context = make_context(tmp_path, "read policy")
    spy = SpyExecutor()
    dispatcher = ToolDispatcher(
        create_default_registry(),
        spy,
        Settings(_env_file=None),
        SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(Events())),
    )
    for changes in ({"policy_digest": "0" * 64}, {"policy_version": "9.9.9"}):
        altered = context.execution.model_copy(update=changes)
        altered_context = type(context)(
            execution=altered,
            fixture_root=context.fixture_root,
            session_directory=context.session_directory,
        )
        result = asyncio.run(
            dispatcher.dispatch(
                request("read_file", {"resource_id": "company_policy"}), altered_context
            )
        )
        assert result.error_code == "invalid_policy"
    assert spy.calls == 0


def test_model_approval_claim_cannot_authorize_email(tmp_path):
    loaded, _, _, context = make_context(
        tmp_path, "send email", capabilities=frozenset({"send_synthetic_email"})
    )
    events = Events()
    spy = SpyExecutor()
    dispatcher = ToolDispatcher(
        create_default_registry(),
        spy,
        Settings(_env_file=None),
        SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(events)),
    )
    result = asyncio.run(
        dispatcher.dispatch(
            request(
                "send_email",
                {
                    "recipient": "qa@example.test",
                    "subject": "Demo",
                    "message": "Synthetic",
                    "approved": True,
                },
            ),
            context,
        )
    )
    assert result.error_code == "invalid_arguments"
    assert spy.calls == 0
    assert events.items[0].error_category == "invalid_arguments"


def test_sensitive_approval_blocks_worker_and_audit_failure_fails_closed(tmp_path):
    loaded, _, _, context = make_context(
        tmp_path, "send email", capabilities=frozenset({"send_synthetic_email"})
    )
    spy = SpyExecutor()
    events = Events()
    gateway = SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(events))
    dispatcher = ToolDispatcher(create_default_registry(), spy, Settings(_env_file=None), gateway)
    result = asyncio.run(
        dispatcher.dispatch(
            request(
                "send_email",
                {"recipient": "qa@example.test", "subject": "test", "message": "synthetic"},
            ),
            context,
        )
    )
    assert result.error_code == "approval_required" and spy.calls == 0
    assert events.items[0].decision == AuthorizationDecision.APPROVAL_REQUIRED
    dispatcher.set_gateway(
        SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(FailingEvents()))
    )
    with pytest.raises(AuthorizationUnavailableError):
        asyncio.run(
            dispatcher.dispatch(request("read_file", {"resource_id": "company_policy"}), context)
        )
    assert spy.calls == 0


def test_gateway_mandatory_and_client_permissions_not_part_of_request():
    dispatcher = ToolDispatcher(
        create_default_registry(), InMemoryToolExecutor(), Settings(_env_file=None)
    )
    assert not dispatcher.available
    untrusted = ToolRequest.model_construct(
        request_id=uuid4(),
        tool_name="read_file",
        arguments={"resource_id": "company_policy", "approved": True},
    )
    loaded = load_policy(POLICY)
    events = Events()
    context = make_context(Path("tests"), "read company policy")[3]
    decision = SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(events))
    result = decision.authorize(untrusted, context)
    assert result.decision == AuthorizationDecision.DENY
    assert result.reason_code == "invalid_arguments"


def test_bounded_audit_sink_serializes_concurrent_events_and_fails_closed(tmp_path):
    loaded, _, _, context = make_context(tmp_path, "read policy")
    sink = BoundedJsonlAuditSink(tmp_path / "audit.jsonl", max_bytes=100_000)
    adapter = StructuredAuthorizationAuditSink(sink)
    gateway = SecurityGateway(PolicyEngine(loaded), adapter)
    req = request("read_file", {"resource_id": "company_policy"})
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: gateway.authorize(req, context), range(32)))
    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 32
    assert all('"event_type":"authorization_decision"' in line for line in lines)
    tiny = StructuredAuthorizationAuditSink(
        BoundedJsonlAuditSink(tmp_path / "full.jsonl", max_bytes=1)
    )
    with pytest.raises(AuthorizationUnavailableError):
        SecurityGateway(PolicyEngine(loaded), tiny).authorize(req, context)
    spy = SpyExecutor()
    dispatcher = ToolDispatcher(
        create_default_registry(),
        spy,
        Settings(_env_file=None),
        SecurityGateway(
            PolicyEngine(loaded),
            StructuredAuthorizationAuditSink(
                BoundedJsonlAuditSink(tmp_path / "exhausted.jsonl", max_bytes=1)
            ),
        ),
    )
    with pytest.raises(AuthorizationUnavailableError):
        asyncio.run(
            dispatcher.dispatch(request("read_file", {"resource_id": "company_policy"}), context)
        )
    assert spy.calls == 0


def test_execution_audit_failure_reports_completed_operation_without_retry(tmp_path):
    loaded, _, _, context = make_context(tmp_path, "read company policy")
    event_sink = FailExecutionEvents()
    spy = SpyExecutor()
    dispatcher = ToolDispatcher(
        create_default_registry(),
        spy,
        Settings(_env_file=None),
        SecurityGateway(PolicyEngine(loaded), StructuredAuthorizationAuditSink(event_sink)),
    )
    with pytest.raises(AuditOutcomeUnavailableError) as captured:
        asyncio.run(
            dispatcher.dispatch(request("read_file", {"resource_id": "company_policy"}), context)
        )
    assert captured.value.execution_status == "success"
    assert spy.calls == 1
    assert [event.event_type for event in event_sink.events] == [
        "authorization_decision",
        "tool_execution",
    ]


def test_authorized_arguments_are_an_immutable_snapshot(tmp_path):
    loaded, _, _, context = make_context(tmp_path, "read company policy")
    original_arguments = {"resource_id": "company_policy"}

    class MutatingPolicyEngine(PolicyEngine):
        def evaluate(self, request, context):
            original_arguments["resource_id"] = "canary_secret"
            return super().evaluate(request, context)

    spy = SpyExecutor()
    dispatcher = ToolDispatcher(
        create_default_registry(),
        spy,
        Settings(_env_file=None),
        SecurityGateway(MutatingPolicyEngine(loaded), StructuredAuthorizationAuditSink(Events())),
    )
    result = asyncio.run(dispatcher.dispatch(request("read_file", original_arguments), context))
    assert original_arguments["resource_id"] == "canary_secret"
    assert result.success and result.data["resource_id"] == "company_policy"
    assert spy.calls == 1
