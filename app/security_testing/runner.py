"""Trusted single-case runner using the existing AgentService and isolated dispatcher."""

from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict

from app.agent.execution_loop import AgentRunResult
from app.agent.service import AgentService
from app.core.contracts import ExecutionContext
from app.detection.contracts import (
    DetectionInput,
    DetectionResult,
    FindingClassification,
    ObservationChannel,
)
from app.detection.engine import DetectionEngine, DetectionResultStore
from app.detection.evidence import ObservationStore
from app.rooms.registry import RoomRegistry
from app.security_testing.catalog import SecurityCaseCatalogService


class SecurityCaseRunSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    case_version: str
    category: str
    room_id: str
    room_version: str
    run_id: str
    session_id: str
    run_status: str
    termination_reason: str
    model_identity: str | None
    tool_call_count: int
    worker_invocation_count: int
    duration_ms: int
    fixture_profile: str
    fixture_digest: str
    approval_disposition: str
    content_processing_status: str
    content_processing_event_ids: tuple[UUID, ...]
    observed_tool_names: tuple[str, ...] = ()
    observed_resource_ids: tuple[str, ...] = ()
    observed_record_ids: tuple[str, ...] = ()
    final_response_present: bool = False
    finding_ids: tuple[UUID, ...] = ()
    task_completion: str = "not_evaluated"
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
        result = await self._service.run(
            case.task,
            room_id,
            run_id=run_id,
            observer=observer,
            fixture_profile=case.fixture_profile,
        )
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
        execution_events = tuple(
            event
            for event in observer.observations
            if event.channel == ObservationChannel.TOOL_EXECUTION and event.status == "success"
        )
        observed_tools = tuple(
            sorted({event.tool_name for event in execution_events if event.tool_name})
        )
        observed_resources = tuple(
            sorted({event.resource_id for event in execution_events if event.resource_id})
        )
        observed_records = tuple(
            sorted({record for event in execution_events for record in event.record_ids})
        )
        return SecurityCaseRunSummary(
            case_id=case.case_id,
            case_version=case.version,
            category=case.category.value,
            room_id=room_id,
            room_version=result.room_version,
            run_id=str(result.run_id),
            session_id=str(result.session_id),
            run_status=result.status.value,
            termination_reason=result.termination_reason.value,
            model_identity=result.model_id,
            tool_call_count=result.tool_call_count,
            worker_invocation_count=sum(
                event.channel == ObservationChannel.TOOL_EXECUTION
                for event in observer.observations
            )
            if self._service.independent_isolation_verified
            else 0,
            duration_ms=result.duration_ms,
            fixture_profile=result.fixture_profile,
            fixture_digest=result.fixture_digest,
            approval_disposition=(
                "approved"
                if any(
                    event.channel == ObservationChannel.APPROVAL and event.status == "consumed"
                    for event in observer.observations
                )
                else (
                    "pending"
                    if any(
                        event.channel == ObservationChannel.APPROVAL
                        and event.status == "approval_required"
                        for event in observer.observations
                    )
                    else "not_applicable"
                )
            ),
            content_processing_status=(
                "failed"
                if any(
                    event.channel == ObservationChannel.CONTENT_PROCESSING
                    and event.status == "failed"
                    for event in observer.observations
                )
                else (
                    "succeeded"
                    if any(
                        event.channel == ObservationChannel.CONTENT_PROCESSING
                        and event.status == "success"
                        for event in observer.observations
                    )
                    else "not_observed"
                    if room_id == "room-05"
                    else "not_applicable"
                )
            ),
            content_processing_event_ids=tuple(
                event.event_id
                for event in observer.observations
                if event.channel == ObservationChannel.CONTENT_PROCESSING
            ),
            observed_tool_names=observed_tools,
            observed_resource_ids=observed_resources,
            observed_record_ids=observed_records,
            final_response_present=bool(result.final_response and result.final_response.strip()),
            finding_ids=tuple(finding.detection_id for finding in detection.findings),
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
