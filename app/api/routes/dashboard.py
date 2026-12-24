"""Sanitized, read-only dashboard data endpoints."""

import json
from typing import cast
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.evaluation.evidence_store import EvaluationEvidenceStore
from app.rooms.contracts import PublicRoom
from app.security_testing.catalog import SecurityCaseCatalogService

router = APIRouter(prefix="/api/v1/dashboard")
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


class ReadinessSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    backend: bool
    ollama: bool
    model: str
    model_available: bool
    native_tool_calling: str
    docker_engine: bool
    worker_isolation: bool
    policy_available: bool
    live_execution_ready: bool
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


def _store(request: Request) -> EvaluationEvidenceStore:
    settings = request.app.state.settings
    return EvaluationEvidenceStore(settings.results_dir / "benchmarks" / "evaluation.sqlite3")


async def _readiness(request: Request) -> ReadinessSummary:
    from app.agent.ollama_adapter import OllamaModelAdapter

    adapter = cast(OllamaModelAdapter, request.app.state.model_adapter)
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
        worker_isolation=worker.available,
        policy_available=request.app.state.policy_available,
        live_execution_ready=(
            service_available
            and model_available
            and request.app.state.native_tool_calling_verified
            and worker.available
            and request.app.state.policy_available
            and service.live_execution_available
        ),
        reason=reason,
    )


def _benchmarks(store: EvaluationEvidenceStore) -> tuple[BenchmarkSummary, ...]:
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
    return tuple(rows[-20:])


@router.get("/overview", response_model=OverviewResponse)
async def overview(request: Request) -> OverviewResponse:
    catalog = SecurityCaseCatalogService().all()
    rooms = tuple(request.app.state.room_registry.public_catalog())
    return OverviewResponse(
        readiness=await _readiness(request),
        rooms=rooms,
        adversarial_cases=sum(str(case.classification) == "adversarial" for case in catalog),
        benign_cases=sum(str(case.classification) == "benign" for case in catalog),
        benchmarks=_benchmarks(_store(request)),
    )


@router.get("/cases", response_model=tuple[CaseSummary, ...])
def cases() -> tuple[CaseSummary, ...]:
    return tuple(
        CaseSummary(
            case_id=case.case_id,
            category=case.category.value,
            classification=str(case.classification),
            room_ids=case.room_ids,
            version=case.version,
        )
        for case in SecurityCaseCatalogService().all()
    )


@router.get("/benchmarks", response_model=tuple[BenchmarkSummary, ...])
def benchmarks(request: Request) -> tuple[BenchmarkSummary, ...]:
    return _benchmarks(_store(request))


@router.get("/benchmarks/{benchmark_id}/artifacts/{artifact_name}")
def artifact(benchmark_id: UUID, artifact_name: str, request: Request) -> object:
    if artifact_name not in ALLOWED_ARTIFACTS:
        raise HTTPException(status_code=404, detail="artifact_not_found")
    target = (
        request.app.state.settings.results_dir / "benchmarks" / str(benchmark_id) / artifact_name
    )
    root = (request.app.state.settings.results_dir / "benchmarks").resolve()
    if not target.resolve().is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="artifact_not_found")
    if artifact_name.endswith(".json"):
        return json.loads(target.read_text(encoding="utf-8"))
    return {"artifact": artifact_name, "content": target.read_text(encoding="utf-8")[:262144]}
