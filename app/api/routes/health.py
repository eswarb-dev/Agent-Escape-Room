"""Liveness endpoint that does not depend on external services."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


class HealthResponse(BaseModel):
    """Public, non-sensitive application liveness response."""

    status: str
    application: str


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    """Report that the HTTP application is responding."""
    return HealthResponse(status="ok", application=request.app.title)
