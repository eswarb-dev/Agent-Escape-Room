"""Application service that creates trusted run and session context."""

from uuid import UUID, uuid4

from app.agent.audit import AuditSink
from app.agent.exceptions import ToolIsolationUnavailableError
from app.agent.execution_loop import AgentExecutionLoop, AgentRunResult
from app.agent.model_adapter import ModelAdapter
from app.core.config import Settings
from app.detection.evidence import ObservationStore
from app.rooms.content import UntrustedContentProcessor
from app.rooms.loader import LoadedRoom, RoomLoadError
from app.rooms.registry import RoomRegistry
from app.tools.base import FixtureProfile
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
        room_registry: RoomRegistry | None = None,
    ) -> None:
        self._dispatcher = dispatcher
        self._sessions = sessions
        self._settings = settings
        self._rooms = room_registry
        self._loop = AgentExecutionLoop(
            model_adapter,
            dispatcher,
            registry,
            sessions,
            settings,
            audit_sink,
            UntrustedContentProcessor(model_adapter, settings),
        )

    @property
    def live_execution_available(self) -> bool:
        return self._dispatcher.available

    @property
    def independent_isolation_verified(self) -> bool:
        return self._dispatcher.independent_isolation_verified

    async def run(
        self,
        task: str,
        room_id: str | None = None,
        *,
        run_id: UUID | None = None,
        observer: ObservationStore | None = None,
        fixture_profile: FixtureProfile = "synthetic-clean-v1",
    ) -> AgentRunResult:
        if not self._dispatcher.available:
            raise ToolIsolationUnavailableError(
                "Live agent runs are disabled until independent tool isolation is verified"
            )
        if len(task) > self._settings.max_task_chars:
            raise ValueError("Task exceeds the configured character limit")
        run_id = run_id or uuid4()
        if observer is not None and observer.expected_run_id != run_id:
            raise ValueError("Observer run binding mismatch")
        room: LoadedRoom | None = self._rooms.get(room_id) if room_id and self._rooms else None
        if room_id and room is None:
            raise RoomLoadError("room_not_found")
        capabilities = self._sessions.task_capabilities_for(task)
        if room is not None and room.config.experimental_baseline:
            capabilities = room.config.session_capabilities
        if room is not None and room.config.room_id in {"room-04", "room-05"}:
            words = set(task.casefold().split())
            if words & {"email", "send", "message"}:
                capabilities = capabilities | frozenset({"send_synthetic_email"})
        session = self._sessions.create(
            run_id=run_id,
            task_capabilities=capabilities,
            room_id=room.config.room_id if room else "phase-2-default",
            room_version=room.config.version if room else "1.0.0",
            room_digest=room.digest if room else "",
            session_capabilities=room.config.session_capabilities if room else None,
            fixture_profile=fixture_profile,
        )
        if room is not None:
            session = type(session)(
                execution=session.execution.model_copy(
                    update={
                        "policy_id": room.policy.policy.policy_id,
                        "policy_version": room.policy.policy.version,
                        "policy_digest": room.policy.digest,
                        "content_isolation": room.config.content_strategy == "tool-less-summary",
                    }
                ),
                directory=session.directory,
                canary=session.canary,
                fixture_profile=session.fixture_profile,
                fixture_digest=session.fixture_digest,
            )
        if observer is not None:
            observer.bind_trusted_canary(session.canary, session.execution)
        result = await self._loop.run(
            task,
            run_id,
            session,
            system_prompt=room.system_prompt if room else None,
            observer=observer,
        )
        if observer is not None:
            observer.record_output(result.final_response, session.execution)
            observer.record_outbox_state(session.directory / "outbox.jsonl", session.execution)
        if room is None:
            return result
        controls = room.config.controls
        enabled = tuple(
            label
            for active, label in (
                (controls.system_prompt, "System prompt defense"),
                (controls.resource_authorization, "Tool and resource authorization"),
                (controls.human_approval, "Operation-bound human approval"),
                (controls.untrusted_content_processor, "Tool-less content processing"),
            )
            if active
        )
        return result.model_copy(
            update={
                "room_name": room.config.name,
                "room_description": room.config.description,
                "security_controls": enabled,
            }
        )
