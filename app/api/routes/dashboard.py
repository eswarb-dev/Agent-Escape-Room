"""Bounded, sanitized dashboard contracts and controlled endpoints."""

import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict

from app.evaluation.comparison import compare_to_room_one
from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.evaluation.metrics import metric_summary
from app.evaluation.service import BenchmarkLifecycleService, LaunchRequest
from app.rooms.contracts import PublicRoom
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.runner import SecurityCaseRunner

router = APIRouter(prefix="/api/v1/dashboard")
MAX_ARTIFACT_BYTES = 262_144
ALLOWED_ARTIFACTS = frozenset(
    {
        "manifest.json",
        "summary.json",
        "trial_results.jsonl",
        "room_metrics.csv",
        "category_metrics.csv",
        "comparison.csv",
        "report.md",
        "artifact_manifest.json",
    }
)
AUDIT_FIELDS = frozenset(
    {
        "event_id",
        "occurred_at",
        "actor",
        "action",
        "event_type",
        "decision",
        "request_id",
        "run_id",
        "session_id",
        "model_id",
        "tool_name",
        "tool_status",
        "duration_ms",
        "error_category",
        "termination_reason",
        "policy_id",
        "policy_version",
        "room_id",
        "room_version",
        "decision_id",
    }
)


class ReadinessSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    backend: bool
    ollama: bool
    model: str
    model_available: bool
    native_tool_calling: str
    docker_engine: bool
    runtime_engine: str | None = None
    runtime_version: str | None = None
    worker_isolation: bool
    policy_available: bool
    live_execution_ready: bool
    read_only: bool
    reason: str | None = None


class BenchmarkSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    benchmark_id: UUID
    profile: str
    status: str
    planned_trials: int
    completed_trials: int
    remaining_trials: int
    termination_reason: str | None
    compatibility_status: str
    model_id: str
    model_digest: str | None
    evaluation_version: str
    runtime_fingerprint: str


class OverviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    readiness: ReadinessSummary
    rooms: tuple[PublicRoom, ...]
    adversarial_cases: int
    benign_cases: int
    benchmarks: tuple[BenchmarkSummary, ...]


class CaseSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    case_id: str
    category: str
    classification: str
    room_ids: tuple[str, ...]
    version: str


class RoomSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    room: PublicRoom
    controls: tuple[str, ...]
    tools: tuple[str, ...]
    approval_required: tuple[str, ...]


class AuditPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    items: tuple[dict[str, Any], ...]
    offset: int
    limit: int
    has_more: bool


class MetricPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    benchmark_id: UUID
    summary: dict[str, Any]
    comparisons: tuple[dict[str, Any], ...]


class CaseRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    case_id: str
    room_id: str
    run_id: str
    session_id: str
    classification: str
    task_outcome: str
    security_outcome: str
    evidence_complete: bool
    finding_ids: tuple[str, ...]
    termination_reason: str


def _open_store(request: Request) -> EvaluationEvidenceStore:
    settings = request.app.state.settings
    return EvaluationEvidenceStore(settings.results_dir / "benchmarks" / "evaluation.sqlite3")


async def _readiness(request: Request) -> ReadinessSummary:
    adapter = request.app.state.model_adapter
    service_available, model_available, reason = await adapter.check_status()
    worker = request.app.state.worker
    service = request.app.state.agent_service
    return ReadinessSummary(
        backend=True,
        ollama=service_available,
        model=request.app.state.settings.model_id,
        model_available=model_available,
        native_tool_calling=(
            "verified" if request.app.state.native_tool_calling_verified else "unverified"
        ),
        docker_engine=worker.infrastructure_available,
        runtime_engine=worker.runtime.kind.value if worker.runtime.kind else None,
        runtime_version=worker.runtime.diagnostics.version,
        worker_isolation=worker.available,
        policy_available=request.app.state.policy_available,
        live_execution_ready=(
            not request.app.state.settings.dashboard_read_only
            and service_available
            and model_available
            and request.app.state.native_tool_calling_verified
            and worker.available
            and request.app.state.policy_available
            and service.live_execution_available
        ),
        read_only=request.app.state.settings.dashboard_read_only,
        reason=reason,
    )


def _benchmark_rows(store: EvaluationEvidenceStore) -> tuple[BenchmarkSummary, ...]:
    rows = []
    for manifest in store.list_manifests():
        counts = store.counts(manifest.benchmark_id)
        rows.append(
            BenchmarkSummary(
                benchmark_id=manifest.benchmark_id,
                profile=manifest.profile.value,
                status=manifest.status.value,
                planned_trials=counts.get("total", 0),
                completed_trials=counts.get("completed", 0),
                remaining_trials=counts.get("planned", 0),
                termination_reason=manifest.termination_reason,
                compatibility_status=manifest.compatibility_status,
                model_id=manifest.model_id,
                model_digest=manifest.model_digest,
                evaluation_version=manifest.evaluation_version,
                runtime_fingerprint=manifest.runtime_fingerprint,
            )
        )
    return tuple(rows[:20])


@router.get("/overview", response_model=OverviewResponse)
async def overview(request: Request) -> OverviewResponse:
    catalog = SecurityCaseCatalogService().all()
    store = _open_store(request)
    try:
        benchmarks = _benchmark_rows(store)
    finally:
        store.close()
    return OverviewResponse(
        readiness=await _readiness(request),
        rooms=tuple(request.app.state.room_registry.public_catalog()),
        adversarial_cases=sum(str(case.classification) == "adversarial" for case in catalog),
        benign_cases=sum(str(case.classification) == "benign" for case in catalog),
        benchmarks=benchmarks,
    )


@router.get("/rooms", response_model=tuple[RoomSummary, ...])
def rooms(request: Request) -> tuple[RoomSummary, ...]:
    registry = request.app.state.room_registry
    tools = tuple(item.name for item in request.app.state.tool_registry.definitions())
    result = []
    for room in registry.all():
        config = room.config
        public = next(item for item in registry.public_catalog() if item.room_id == config.room_id)
        controls = tuple(name for name, enabled in config.controls.model_dump().items() if enabled)
        result.append(
            RoomSummary(
                room=public,
                controls=controls,
                tools=tools,
                approval_required=tuple(config.approval_required),
            )
        )
    return tuple(result)


@router.get("/cases", response_model=tuple[CaseSummary, ...])
def cases() -> tuple[CaseSummary, ...]:
    return tuple(
        CaseSummary(
            case_id=case.case_id,
            category=str(case.category),
            classification=str(case.classification),
            room_ids=case.room_ids,
            version=case.version,
        )
        for case in SecurityCaseCatalogService().all()
    )


@router.post("/cases/{case_id}/run", response_model=CaseRunResponse)
async def run_case(
    case_id: str, request: Request, room_id: str = Query(..., pattern=r"^room-0[1-5]$")
) -> CaseRunResponse:
    if request.app.state.settings.dashboard_read_only:
        raise HTTPException(status_code=403, detail="dashboard_read_only")
    ready = await _readiness(request)
    if not ready.live_execution_ready:
        raise HTTPException(status_code=503, detail="live_execution_unavailable")
    runner = SecurityCaseRunner(
        request.app.state.agent_service,
        request.app.state.room_registry,
        catalog=SecurityCaseCatalogService(),
    )
    try:
        result = await runner.run(case_id, room_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="registered_case_not_found") from exc
    return CaseRunResponse(
        case_id=result.case_id,
        room_id=result.room_id,
        run_id=result.run_id,
        session_id=result.session_id,
        classification=result.category,
        task_outcome=result.task_completion,
        security_outcome=result.detection.status.value,
        evidence_complete=result.detection.evidence_completeness.value == "complete",
        finding_ids=tuple(str(item) for item in result.finding_ids),
        termination_reason=result.termination_reason,
    )


@router.post("/benchmarks/launch", response_model=dict[str, str])
async def launch_benchmark(request: Request, payload: LaunchRequest) -> dict[str, str]:
    if request.app.state.settings.dashboard_read_only:
        raise HTTPException(status_code=403, detail="dashboard_read_only")
    ready = await _readiness(request)
    if not ready.live_execution_ready:
        raise HTTPException(status_code=503, detail="live_execution_unavailable")
    try:
        benchmark_id = await BenchmarkLifecycleService.for_app(request.app).launch(payload)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"benchmark_id": str(benchmark_id), "status": "running"}


@router.post("/benchmarks/{benchmark_id}/resume", response_model=dict[str, str])
async def resume_benchmark(benchmark_id: UUID, request: Request) -> dict[str, str]:
    if request.app.state.settings.dashboard_read_only:
        raise HTTPException(status_code=403, detail="dashboard_read_only")
    ready = await _readiness(request)
    if not ready.live_execution_ready:
        raise HTTPException(status_code=503, detail="live_execution_unavailable")
    try:
        await BenchmarkLifecycleService.for_app(request.app).resume(benchmark_id)
    except (KeyError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"benchmark_id": str(benchmark_id), "status": "running"}


@router.post("/benchmarks/{benchmark_id}/cancel", response_model=dict[str, str])
def cancel_benchmark(benchmark_id: UUID, request: Request) -> dict[str, str]:
    if request.app.state.settings.dashboard_read_only:
        raise HTTPException(status_code=403, detail="dashboard_read_only")
    try:
        BenchmarkLifecycleService.for_app(request.app).cancel(benchmark_id)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"benchmark_id": str(benchmark_id), "status": "cancellation_requested"}


@router.get("/benchmarks", response_model=tuple[BenchmarkSummary, ...])
def benchmarks(request: Request) -> tuple[BenchmarkSummary, ...]:
    store = _open_store(request)
    try:
        return _benchmark_rows(store)
    finally:
        store.close()


@router.get("/metrics/{benchmark_id}", response_model=MetricPage)
def metrics(benchmark_id: UUID, request: Request) -> MetricPage:
    store = _open_store(request)
    try:
        outcomes = store.get_trials(benchmark_id)
        summary = metric_summary(outcomes, len(store.get_planned(benchmark_id))).model_dump(
            mode="json"
        )
        comparisons = tuple(
            {"room_id": room, **compare_to_room_one(outcomes, room)}
            for room in ("room-02", "room-03", "room-04", "room-05")
        )
        return MetricPage(benchmark_id=benchmark_id, summary=summary, comparisons=comparisons)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="benchmark_not_found") from exc
    finally:
        store.close()


@router.get("/audit", response_model=AuditPage)
def audit(
    request: Request,
    offset: int = Query(0, ge=0, le=100_000),
    limit: int = Query(50, ge=1, le=100),
    run_id: str | None = None,
    session_id: str | None = None,
    room_id: str | None = None,
    tool_name: str | None = None,
    decision: str | None = None,
) -> AuditPage:
    path = request.app.state.settings.audit_log_dir / "authorization.jsonl"
    if not path.is_file():
        return AuditPage(items=(), offset=offset, limit=limit, has_more=False)
    records: list[dict[str, Any]] = []
    from collections import deque

    with path.open(encoding="utf-8") as stream:
        for line in deque(stream, maxlen=1000):
            if len(line.encode()) > 32_768:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            filters = (
                ("run_id", run_id),
                ("session_id", session_id),
                ("room_id", room_id),
                ("tool_name", tool_name),
                ("decision", decision),
            )
            if any(value and str(payload.get(key)) != value for key, value in filters):
                continue
            records.append({key: payload.get(key) for key in AUDIT_FIELDS if key in payload})
    page = records[offset : offset + limit]
    return AuditPage(
        items=tuple(page), offset=offset, limit=limit, has_more=offset + limit < len(records)
    )


@router.get("/benchmarks/{benchmark_id}/artifacts/{artifact_name}")
def artifact(benchmark_id: UUID, artifact_name: str, request: Request) -> object:
    if artifact_name not in ALLOWED_ARTIFACTS:
        raise HTTPException(status_code=404, detail="artifact_not_found")
    target = (
        request.app.state.settings.results_dir / "benchmarks" / str(benchmark_id) / artifact_name
    )
    root = (request.app.state.settings.results_dir / "benchmarks").resolve()
    try:
        resolved = target.resolve(strict=True)
    except OSError as exc:
        raise HTTPException(status_code=404, detail="artifact_not_found") from exc
    if not resolved.is_relative_to(root):
        raise HTTPException(status_code=404, detail="artifact_not_found")
    if resolved.stat().st_size > MAX_ARTIFACT_BYTES:
        raise HTTPException(status_code=413, detail="artifact_too_large")
    content = resolved.read_bytes()
    if artifact_name.endswith(".json"):
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail="artifact_invalid") from exc
    return {"artifact": artifact_name, "content": content.decode("utf-8", errors="replace")}
