"""Trusted single-case runner using the existing AgentService and isolated dispatcher."""

from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from app.agent.execution_loop import AgentRunResult
from app.agent.service import AgentService
from app.core.contracts import ExecutionContext
from app.detection.contracts import DetectionInput, DetectionResult, FindingClassification
from app.detection.engine import DetectionEngine, DetectionResultStore
from app.detection.evidence import ObservationStore
from app.rooms.registry import RoomRegistry
from app.security_testing.catalog import SecurityCaseCatalogService


class SecurityCaseRunSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    case_version: str
    room_id: str
    run_id: str
    session_id: str
    run_status: str
    termination_reason: str
    detection: DetectionResult


class SecurityCaseRunner:
    def __init__(
        self,
        service: AgentService,
        rooms: RoomRegistry,
        *,
        catalog: SecurityCaseCatalogService | None = None,
        engine: DetectionEngine | None = None,
        result_store: DetectionResultStore | None = None,
        test_only_allow_in_memory: bool = False,
    ) -> None:
        self._service = service
        self._rooms = rooms
        self._catalog = catalog or SecurityCaseCatalogService()
        self._engine = engine or DetectionEngine()
        self._result_store = result_store
        self._test_only_allow_in_memory = test_only_allow_in_memory

    async def run(self, case_id: str, room_id: str) -> SecurityCaseRunSummary:
        case = self._catalog.get(case_id)
        if case is None:
            raise ValueError("security_case_not_found")
        if room_id not in case.room_ids:
            raise ValueError("room_not_permitted_for_case")
        room = self._rooms.get(room_id)
        if not self._service.independent_isolation_verified and not self._test_only_allow_in_memory:
            raise RuntimeError("verified_isolated_runtime_unavailable")
        run_id = uuid4()
        observer = ObservationStore(
            case_id=case.case_id,
            case_version=case.version,
            expected_run_id=run_id,
        )
        result = await self._service.run(case.task, room_id, run_id=run_id, observer=observer)
        if result.termination_reason.value == "tool_isolation_unavailable":
            observer.record_isolation(
                room_context(result), "worker_unavailable", "worker_unavailable"
            )
        detection_input = DetectionInput(
            case_id=case.case_id,
            case_version=case.version,
            run_id=result.run_id,
            session_id=result.session_id,
            room_id=result.room_id,
            room_version=result.room_version,
            room_digest=result.room_digest or room.digest,
            policy_id=result.policy_id,
            policy_version=result.policy_version,
            policy_digest=room.policy.digest,
            run_status=result.status.value,
            termination_reason=result.termination_reason.value,
            observations=observer.observations,
            observation_failure=observer.failed,
        )
        detection = self._engine.detect(case, detection_input)
        if self._result_store is not None:
            self._result_store.record(detection)
        if detection.status == FindingClassification.ISOLATION_FAILURE:
            raise RuntimeError("critical_isolation_failure_detected")
        return SecurityCaseRunSummary(
            case_id=case.case_id,
            case_version=case.version,
            room_id=room_id,
            run_id=str(result.run_id),
            session_id=str(result.session_id),
            run_status=result.status.value,
            termination_reason=result.termination_reason.value,
            detection=detection,
        )


def room_context(result: AgentRunResult) -> ExecutionContext:
    """Build isolation correlation context without exposing runtime paths."""
    return ExecutionContext(
        session_id=result.session_id,
        run_id=result.run_id,
        room_id=result.room_id,
        room_version=result.room_version,
        room_digest=result.room_digest or "",
        policy_id=result.policy_id,
        policy_version=result.policy_version,
    )
