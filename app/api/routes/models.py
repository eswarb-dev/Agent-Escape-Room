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
    tool_calling_support: Literal["unverified"] = "unverified"
    tool_execution_isolation_available: bool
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
        reason=reason,
    )
