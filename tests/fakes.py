"""Controlled model adapter and runtime builders for deterministic tests."""

from pathlib import Path
from typing import Any

from app.agent.audit import MemoryAuditSink
from app.agent.service import AgentService
from app.core.config import PROJECT_ROOT, Settings
from app.core.contracts import ChatMessage, ModelResponse, ToolDefinition
from app.tools.dispatcher import InMemoryToolExecutor, ToolDispatcher
from app.tools.registry import create_default_registry
from app.tools.session import SessionStore

FIXTURE_ROOT = PROJECT_ROOT / "sandbox" / "fixtures"


class ScriptedModelAdapter:
    """Returns predeclared responses and captures only in-memory test messages."""

    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[tuple[ChatMessage, ...], tuple[ToolDefinition, ...]]] = []

    async def generate(
        self, messages: tuple[ChatMessage, ...] | list[ChatMessage], tools: Any
    ) -> ModelResponse:
        self.calls.append((tuple(messages), tuple(tools)))
        if not self.responses:
            raise AssertionError("Scripted model response sequence was exhausted")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        if callable(response):
            response = await response()
        return response


def build_runtime(
    state_root: Path,
    adapter: Any,
    *,
    executor: Any | None = None,
    **settings_overrides: Any,
) -> tuple[AgentService, MemoryAuditSink, ToolDispatcher, Settings]:
    settings = Settings(
        _env_file=None,
        sandbox_root_dir=FIXTURE_ROOT.parent,
        session_state_dir=state_root / "sessions",
        audit_log_dir=state_root / "logs",
        **settings_overrides,
    )
    registry = create_default_registry()
    dispatcher = ToolDispatcher(registry, executor or InMemoryToolExecutor(), settings)
    sessions = SessionStore(FIXTURE_ROOT, settings.session_state_dir)
    audit = MemoryAuditSink()
    service = AgentService(adapter, dispatcher, registry, sessions, settings, audit)
    return service, audit, dispatcher, settings
