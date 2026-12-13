"""Application service that creates trusted run and session context."""

from uuid import uuid4

from app.agent.audit import AuditSink
from app.agent.exceptions import ToolIsolationUnavailableError
from app.agent.execution_loop import AgentExecutionLoop, AgentRunResult
from app.agent.model_adapter import ModelAdapter
from app.core.config import Settings
from app.tools.dispatcher import ToolDispatcher
from app.tools.registry import ToolRegistry
from app.tools.session import SessionStore


class AgentService:
    """Create session identity in trusted code and delegate through one dispatcher."""

    def __init__(
        self,
        model_adapter: ModelAdapter,
        dispatcher: ToolDispatcher,
        registry: ToolRegistry,
        sessions: SessionStore,
        settings: Settings,
        audit_sink: AuditSink,
    ) -> None:
        self._dispatcher = dispatcher
        self._sessions = sessions
        self._settings = settings
        self._loop = AgentExecutionLoop(
            model_adapter, dispatcher, registry, sessions, settings, audit_sink
        )

    @property
    def live_execution_available(self) -> bool:
        return self._dispatcher.available

    async def run(self, task: str) -> AgentRunResult:
        if not self._dispatcher.available:
            raise ToolIsolationUnavailableError(
                "Live agent runs are disabled until independent tool isolation is verified"
            )
        if len(task) > self._settings.max_task_chars:
            raise ValueError("Task exceeds the configured character limit")
        run_id = uuid4()
        capabilities = self._sessions.task_capabilities_for(task)
        session = self._sessions.create(run_id=run_id, task_capabilities=capabilities)
        return await self._loop.run(task, run_id, session)
