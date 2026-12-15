"""Small shared contracts for later agent, policy, tool, and audit components.

LLM-produced ToolRequest data is intentionally separate from ExecutionContext,
which is created and held by trusted application code.
"""

from collections.abc import Sequence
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
    tool_calls: tuple["ModelToolCall", ...] = ()


class ModelToolCall(BaseModel):
    """Untrusted native function call proposed by the model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    call_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=80)
    arguments: dict[str, JsonValue] = Field(default_factory=dict)


class ChatRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ChatMessage(BaseModel):
    """Structured model conversation message; content is always untrusted text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: ChatRole
    content: str | None = None
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: tuple[ModelToolCall, ...] = ()


class ToolDefinition(BaseModel):
    """JSON Schema-based tool description exposed to a model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    parameters: dict[str, JsonValue]


class ModelAdapter(Protocol):
    """Interface future model adapters will implement."""

    async def generate(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition]
    ) -> ModelResponse:
        """Generate a structured chat response and optional native tool calls."""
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
    tool_name: str | None = Field(default=None, max_length=80)
    duration_ms: int | None = Field(default=None, ge=0)
    approval_id: UUID | None = None


class AuthorizationDecision(StrEnum):
    """Decision vocabulary reserved for a future security gateway."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"
    APPROVAL_REQUIRED = "approval_required"


class ExecutionContext(BaseModel):
    """Trusted session context supplied by application code, never by a model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: UUID
    room_id: str = Field(min_length=1, max_length=80)
    allowed_tool_names: frozenset[str] = frozenset()
    policy_version: str = Field(min_length=1, max_length=40)
    policy_id: str = Field(default="protected-development", min_length=1, max_length=80)
    run_id: UUID | None = None
    session_capabilities: frozenset[str] = frozenset()
    task_capabilities: frozenset[str] = frozenset()
    policy_digest: str = Field(default="", max_length=64)
    room_version: str = Field(default="1.0.0", max_length=40)
    room_digest: str = Field(default="", max_length=64)
    content_isolation: bool = False


class AuditEvent(BaseModel):
    """Minimal structured audit record; secrets must never be placed in metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    actor: str = Field(min_length=1, max_length=80)
    action: str = Field(min_length=1, max_length=120)
    event_type: str = Field(default="application", min_length=1, max_length=80)
    decision: AuthorizationDecision | None = None
    request_id: UUID | None = None
    run_id: UUID | None = None
    session_id: UUID | None = None
    model_id: str | None = Field(default=None, max_length=128)
    execution_iteration: int | None = Field(default=None, ge=0)
    tool_name: str | None = Field(default=None, max_length=80)
    tool_status: str | None = Field(default=None, max_length=40)
    duration_ms: int | None = Field(default=None, ge=0)
    error_category: str | None = Field(default=None, max_length=80)
    termination_reason: str | None = Field(default=None, max_length=80)
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
    policy_id: str | None = Field(default=None, max_length=80)
    policy_version: str | None = Field(default=None, max_length=40)
    room_id: str | None = Field(default=None, max_length=80)
    room_version: str | None = Field(default=None, max_length=40)
    room_digest: str | None = Field(default=None, max_length=64)
    decision_id: UUID | None = None


class AuthorizationResult(BaseModel):
    """Immutable outcome produced by the application security gateway."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision_id: UUID
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    decision: AuthorizationDecision
    run_id: UUID
    session_id: UUID
    request_id: UUID
    tool_name: str = Field(min_length=1, max_length=80)
    policy_id: str = Field(min_length=1, max_length=80)
    policy_version: str = Field(min_length=1, max_length=40)
    reason_code: str = Field(min_length=1, max_length=80)
    room_id: str = Field(default="phase-2-default", max_length=80)
    room_version: str = Field(default="1.0.0", max_length=40)
    room_digest: str = Field(default="", max_length=64)
