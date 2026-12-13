"""Model service status without private configuration disclosure."""

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.agent.ollama_adapter import OllamaModelAdapter

router = APIRouter(prefix="/api/v1/models")


class ModelStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    service_available: bool
    configured_model_available: bool
    tool_calling_support: Literal["unverified", "verified"] = "unverified"
    tool_execution_isolation_available: bool
    worker_infrastructure_available: bool = False
    worker_isolation_verified: bool = False
    live_execution_ready: bool = False
    policy_available: bool = False
    policy_id: str | None = None
    policy_version: str | None = None
    reason: str | None = None


@router.get("/status", response_model=ModelStatusResponse)
async def model_status(request: Request) -> ModelStatusResponse:
    adapter: OllamaModelAdapter = request.app.state.model_adapter
    service_available, model_available, reason = await adapter.check_status()
    service = request.app.state.agent_service
    return ModelStatusResponse(
        service_available=service_available,
        configured_model_available=model_available,
        tool_execution_isolation_available=service.live_execution_available,
        worker_infrastructure_available=request.app.state.worker.infrastructure_available,
        worker_isolation_verified=request.app.state.worker.available,
        tool_calling_support=(
            "verified" if request.app.state.native_tool_calling_verified else "unverified"
        ),
        live_execution_ready=(
            service_available
            and model_available
            and request.app.state.native_tool_calling_verified
            and request.app.state.worker.available
            and request.app.state.policy_available
            and service.live_execution_available
        ),
        policy_available=request.app.state.policy_available,
        policy_id=request.app.state.policy_id,
        policy_version=request.app.state.policy_version,
        reason=reason,
    )
