"""Small shared contracts for later agent, policy, tool, and audit components.

LLM-produced ToolRequest data is intentionally separate from ExecutionContext,
which is created and held by trusted application code.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class ModelResponse(BaseModel):
    """Untrusted text returned by a model adapter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    model_id: str = Field(min_length=1)
    finish_reason: str | None = None


class ModelAdapter(Protocol):
    """Interface future model adapters will implement."""

    async def generate(self, prompt: str) -> ModelResponse:
        """Generate a response from a prompt."""
        ...


class ToolRequest(BaseModel):
    """Untrusted model request. It carries no identity or permission claims."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: UUID
    tool_name: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    arguments: dict[str, JsonValue] = Field(default_factory=dict)


class ToolResult(BaseModel):
    """Structured outcome of a future authorized simulated tool invocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: UUID
    success: bool
    data: JsonValue = None
    error_code: str | None = None


class AuthorizationDecision(StrEnum):
    """Decision vocabulary reserved for a future security gateway."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


class ExecutionContext(BaseModel):
    """Trusted session context supplied by application code, never by a model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: UUID
    room_id: str = Field(min_length=1, max_length=80)
    allowed_tool_names: frozenset[str] = frozenset()
    policy_version: str = Field(min_length=1, max_length=40)


class AuditEvent(BaseModel):
    """Minimal structured audit record; secrets must never be placed in metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    actor: str = Field(min_length=1, max_length=80)
    action: str = Field(min_length=1, max_length=120)
    decision: AuthorizationDecision | None = None
    request_id: UUID | None = None
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
