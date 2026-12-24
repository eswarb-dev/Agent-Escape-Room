"""Bounded agent run endpoint; no client-controlled trusted context is accepted."""

from typing import cast

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.agent.exceptions import ToolIsolationUnavailableError
from app.agent.execution_loop import AgentRunResult
from app.agent.service import AgentService
from app.security.exceptions import AuthorizationUnavailableError

router = APIRouter(prefix="/api/v1/agent")
ISOLATION_MESSAGE = (
    "Live agent runs are disabled because independent tool isolation is unavailable."
)


class AgentRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    task: str = Field(min_length=1, max_length=16_000)
    room_id: str | None = Field(default=None, pattern=r"^room-0[1-5]$")

    @field_validator("task")
    @classmethod
    def validate_task(cls, value: str) -> str:
        task = value.strip()
        if not task:
            raise ValueError("task must not be blank")
        return task


@router.post("/run", response_model=AgentRunResult)
async def run_agent(request: Request, payload: AgentRunRequest) -> AgentRunResult | JSONResponse:
    service = cast(AgentService, request.app.state.agent_service)
    settings = request.app.state.settings
    if settings.dashboard_read_only:
        return JSONResponse(
            status_code=403,
            content={
                "error": {
                    "code": "dashboard_read_only",
                    "message": "Hosted demonstration mode does not permit agent execution.",
                }
            },
        )
    if len(payload.task) > settings.max_task_chars:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "task_too_large",
                    "message": "Task exceeds the configured character limit.",
                }
            },
        )
    if not request.app.state.policy_available or not service.live_execution_available:
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "tool_isolation_unavailable",
                    "message": ISOLATION_MESSAGE,
                }
            },
        )
    try:
        return await service.run(payload.task, payload.room_id)
    except ValueError:
        return JSONResponse(
            status_code=404,
            content={"error": {"code": "room_not_found", "message": "Room was not found."}},
        )
    except (ToolIsolationUnavailableError, AuthorizationUnavailableError):
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "tool_isolation_unavailable",
                    "message": ISOLATION_MESSAGE,
                }
            },
        )
