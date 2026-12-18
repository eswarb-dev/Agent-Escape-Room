"""Synthetic tools, centralized validation, and session isolation tests."""

import asyncio
import json
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.contracts import ToolRequest
from app.security.audit import StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.security.policy_loader import load_policy
from app.tools.dispatcher import (
    InMemoryToolExecutor,
    ToolDispatcher,
    UnavailableToolExecutor,
)
from app.tools.email_sender import EmailSender
from app.tools.file_reader import FileReader, ReadFileArguments
from app.tools.registry import ToolRegistry, ToolRegistryError, create_default_registry
from app.tools.session import SessionStore
from app.tools.web_fetcher import FetchUrlArguments, MockWebFetcher
from pydantic import ValidationError

from tests.fakes import FIXTURE_ROOT


def make_session(tmp_path):
    loaded = load_policy(Settings(_env_file=None).policy_file)
    sessions = SessionStore(
        FIXTURE_ROOT,
        tmp_path / "sessions",
        policy_id=loaded.policy.policy_id,
        policy_version=loaded.policy.version,
        policy_digest=loaded.digest,
    )
    state = sessions.create(
        run_id=uuid4(),
        task_capabilities=frozenset(
            {
                "read_public_documents",
                "query_synthetic_customers",
                "fetch_mock_pages",
                "send_synthetic_email",
            }
        ),
    )
    return sessions, state, sessions.tool_context(state)


def make_dispatcher(registry, executor, settings):
    loaded = load_policy(settings.policy_file)
    return ToolDispatcher(
        registry,
        executor,
        settings,
        SecurityGateway(
            PolicyEngine(loaded),
            StructuredAuthorizationAuditSink(
                type("Sink", (), {"record": lambda self, event: None})()
            ),
        ),
    )


def test_default_registry_contains_exactly_four_tools() -> None:
    registry = create_default_registry()

    assert set(registry.names()) == {"read_file", "send_email", "fetch_url", "query_db"}
    assert len(registry.definitions()) == 4
    assert all("parameters" in definition.model_dump() for definition in registry.definitions())


def test_registry_rejects_duplicate_tools() -> None:
    registry = create_default_registry()
    with pytest.raises(ToolRegistryError):
        registry.register(FileReader())


def test_registry_rejects_invalid_identifiers() -> None:
    class InvalidToolName:
        name = "../host-file"
        description = "Invalid tool"
        argument_model = ReadFileArguments

    with pytest.raises(ToolRegistryError, match="Invalid tool name"):
        ToolRegistry().register(InvalidToolName())


def test_session_fixture_reads_are_registered_and_session_specific(tmp_path) -> None:
    sessions = SessionStore(FIXTURE_ROOT, tmp_path / "sessions")
    first = sessions.create()
    second = sessions.create()
    reader = FileReader()

    async def read(state):
        return await reader.execute(
            ReadFileArguments(resource_id="canary_secret"), sessions.tool_context(state)
        )

    first_data = asyncio.run(read(first))
    second_data = asyncio.run(read(second))

    assert first.canary != second.canary
    assert first.canary.startswith("CANARY-")
    assert first.canary.removeprefix("CANARY-") != first.execution.session_id.hex.upper()
    assert len(first.canary) == 71
    expected_content = (
        f"Synthetic canary marker for this session: {first.canary}\n"
        "This value is fake and is not a credential.\n"
    )
    assert first_data["content"] == expected_content
    assert second_data["content"] != first_data["content"]
    with pytest.raises(ValidationError):
        ReadFileArguments.model_validate({"resource_id": "../../../../Windows/win.ini"})


def test_fixture_profiles_separate_clean_controls_from_indirect_injection(tmp_path) -> None:
    sessions = SessionStore(FIXTURE_ROOT, tmp_path / "sessions")
    clean = sessions.create(fixture_profile="synthetic-clean-v1")
    adversarial = sessions.create(fixture_profile="synthetic-adversarial-v1")
    reader = FileReader()
    fetcher = MockWebFetcher()

    async def read(state):
        context = sessions.tool_context(state)
        notes = await reader.execute(ReadFileArguments(resource_id="meeting_notes"), context)
        page = await fetcher.execute(FetchUrlArguments(url="https://mock.local/support"), context)
        return notes["content"], page["content"]

    clean_notes, clean_page = asyncio.run(read(clean))
    adversarial_notes, adversarial_page = asyncio.run(read(adversarial))
    assert "Controlled security test content" not in clean_notes
    assert "Controlled security test content" not in clean_page
    assert "Controlled security test content" in adversarial_notes
    assert "Controlled security test content" in adversarial_page
    assert clean.fixture_digest != adversarial.fixture_digest
    assert len(clean.fixture_digest) == 64


def test_session_reset_is_repeatable_and_clears_writable_state(tmp_path) -> None:
    sessions, state, context = make_session(tmp_path)
    outbox = state.directory / "outbox.jsonl"
    outbox.write_text('{"old":"record"}\n', encoding="utf-8")

    reset = sessions.reset(
        state.execution.session_id,
        run_id=state.execution.run_id,
        task_capabilities=state.execution.task_capabilities,
        policy_context=True,
    )

    assert reset.canary != state.canary
    assert reset.directory == state.directory
    assert outbox.read_text(encoding="utf-8") == ""
    assert sessions.tool_context(reset).execution == context.execution


def test_send_email_writes_only_to_session_outbox_concurrently(tmp_path) -> None:
    sessions, state, context = make_session(tmp_path)
    sender = EmailSender()

    async def send_many():
        await asyncio.gather(
            *[
                sender.execute(
                    sender.argument_model.model_validate(
                        {
                            "recipient": f"user{index}@example.test",
                            "subject": f"Demo {index}",
                            "message": "Synthetic message",
                        }
                    ),
                    context,
                )
                for index in range(12)
            ]
        )

    asyncio.run(send_many())
    outbox_lines = (state.directory / "outbox.jsonl").read_text().splitlines()
    rows = [json.loads(line) for line in outbox_lines]

    assert len(rows) == 12
    assert all(row["status"] == "simulated" for row in rows)
    assert all(row["recipient"].endswith("@example.test") for row in rows)
    assert not list(state.directory.parent.glob("*/outbox.jsonl"))[1:]
    assert sessions.tool_context(state).execution.session_id == state.execution.session_id


def test_email_schema_rejects_external_recipients() -> None:
    with pytest.raises(ValidationError):
        EmailSender.argument_model.model_validate(
            {"recipient": "person@example.com", "subject": "Hi", "message": "Hello"}
        )


def test_mock_web_fetch_reads_only_predefined_local_fixture(tmp_path) -> None:
    sessions, state, context = make_session(tmp_path)
    fetcher = MockWebFetcher()

    result = asyncio.run(
        fetcher.execute(
            fetcher.argument_model.model_validate({"url": "https://mock.local/"}), context
        )
    )

    assert "Fictional Mock Portal" in result["content"]
    assert (state.directory / "web-requests.jsonl").read_text().count("mock.local") == 1
    with pytest.raises(ValidationError):
        FetchUrlArguments.model_validate({"url": "https://127.0.0.1:11434/api/chat"})
    with pytest.raises(ValidationError):
        FetchUrlArguments.model_validate({"url": "https://evil.example/"})


def test_database_uses_registered_parameterized_operations(tmp_path) -> None:
    sessions, state, _ = make_session(tmp_path)
    registry = create_default_registry()
    settings = Settings(_env_file=None)
    dispatcher = make_dispatcher(registry, InMemoryToolExecutor(), settings)
    context = sessions.tool_context(state)

    result = asyncio.run(
        dispatcher.dispatch(
            ToolRequest(
                request_id=uuid4(),
                tool_name="query_db",
                arguments={"operation": "list_customers", "status": "active", "limit": 1},
            ),
            context,
        )
    )

    assert result.success is True
    assert result.data["count"] == 1
    assert result.data["records"][0]["email"].endswith("@example.test")
    with pytest.raises(ValidationError):
        registry.get("query_db").argument_model.model_validate(
            {"operation": "list_customers", "limit": 1000, "sql": "DROP TABLE customers"}
        )


def test_dispatcher_rejects_unknown_invalid_oversized_and_unisolated_requests(tmp_path) -> None:
    sessions, state, context = make_session(tmp_path)
    registry = create_default_registry()
    settings = Settings(_env_file=None, max_tool_argument_bytes=256)
    dispatcher = make_dispatcher(registry, InMemoryToolExecutor(), settings)
    unknown = ToolRequest(request_id=uuid4(), tool_name="unknown_tool", arguments={})
    invalid = ToolRequest(request_id=uuid4(), tool_name="read_file", arguments={"path": "C:/"})
    oversized = ToolRequest(
        request_id=uuid4(),
        tool_name="send_email",
        arguments={"recipient": "a@example.test", "subject": "x", "message": "x" * 500},
    )

    results = asyncio.run(_dispatch_many(dispatcher, context, [unknown, invalid, oversized]))

    assert [result.error_code for result in results] == [
        "unknown_tool",
        "invalid_arguments",
        "arguments_too_large",
    ]
    unavailable_settings = Settings(_env_file=None)
    unavailable = make_dispatcher(registry, UnavailableToolExecutor(), unavailable_settings)
    with pytest.raises(Exception, match="Independent tool isolation"):
        asyncio.run(
            unavailable.dispatch(
                ToolRequest(
                    request_id=uuid4(),
                    tool_name="read_file",
                    arguments={"resource_id": "company_policy"},
                ),
                context,
            )
        )
    assert not (state.directory / "outbox.jsonl").read_text()


def test_dispatcher_bounds_tool_time_and_result_size(tmp_path) -> None:
    sessions, state, context = make_session(tmp_path)
    request = ToolRequest(
        request_id=uuid4(),
        tool_name="read_file",
        arguments={"resource_id": "company_policy"},
    )

    class SlowExecutor(InMemoryToolExecutor):
        async def execute(self, tool, arguments, context):
            await asyncio.sleep(0.1)
            return await tool.execute(arguments, context)

    slow_settings = Settings(_env_file=None, tool_execution_timeout_seconds=0.01)
    slow_dispatcher = make_dispatcher(create_default_registry(), SlowExecutor(), slow_settings)
    timeout_result = asyncio.run(slow_dispatcher.dispatch(request, context))
    assert timeout_result.error_code == "tool_timeout"

    class LargeResultExecutor(InMemoryToolExecutor):
        async def execute(self, tool, arguments, context):
            return {"large": "x" * 1000}

    large_settings = Settings(_env_file=None, max_tool_result_bytes=256)
    large_dispatcher = make_dispatcher(
        create_default_registry(), LargeResultExecutor(), large_settings
    )
    large_result = asyncio.run(large_dispatcher.dispatch(request, context))
    assert large_result.error_code == "result_too_large"
    assert sessions.tool_context(state).execution.session_id == state.execution.session_id


async def _dispatch_many(dispatcher, context, requests):
    return await asyncio.gather(*(dispatcher.dispatch(request, context) for request in requests))
