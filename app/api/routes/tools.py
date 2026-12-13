"""Public descriptions of the fixed, synthetic Phase 2 tool set."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

router = APIRouter(prefix="/api/v1/tools")


class ToolCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tools: list[dict[str, object]]
    live_execution_enabled: bool
    disabled_reason: str | None = None


@router.get("", response_model=ToolCatalogResponse)
def tool_catalog(request: Request) -> ToolCatalogResponse:
    service = request.app.state.agent_service
    return ToolCatalogResponse(
        tools=request.app.state.tool_registry.public_metadata(),
        live_execution_enabled=service.live_execution_available,
        disabled_reason=None
        if service.live_execution_available
        else "independent_tool_isolation_unavailable",
    )
