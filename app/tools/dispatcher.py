"""Central typed dispatcher and fail-closed tool execution boundary."""

import asyncio
import json
import time
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, JsonValue, ValidationError

from app.agent.exceptions import ToolIsolationUnavailableError
from app.core.config import Settings
from app.core.contracts import AuthorizationDecision, ToolRequest, ToolResult
from app.security.approval import ApprovalError, ApprovalService
from app.security.exceptions import AuthorizationUnavailableError
from app.security.gateway import SecurityGateway
from app.tools.base import Tool, ToolExecutionContext
from app.tools.registry import ToolRegistry


class ToolExecutor(Protocol):
    """Trusted application-owned execution backend."""

    @property
    def available(self) -> bool:
        """True only when the requested execution boundary is usable."""
        ...

    async def execute(
        self, tool: Tool, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        """Execute one prevalidated tool request."""
        ...


class UnavailableToolExecutor:
    """Production default while no independently isolated worker is verified."""

    def __init__(self, reason: str = "tool_isolation_unavailable") -> None:
        self.reason = reason

    @property
    def available(self) -> bool:
        return False

    async def execute(
        self, tool: Tool, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        del tool, arguments, context
        raise ToolIsolationUnavailableError(self.reason)


class InMemoryToolExecutor:
    """Test-only controlled executor. Never use for exposed or live API runs."""

    @property
    def available(self) -> bool:
        return True

    async def execute(
        self, tool: Tool, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        return await tool.execute(arguments, context)


class ToolDispatcher:
    """Validate and bound every tool request before forwarding to one executor."""

    def __init__(
        self,
        registry: ToolRegistry,
        executor: ToolExecutor,
        settings: Settings,
        gateway: SecurityGateway | None = None,
        approval_service: ApprovalService | None = None,
        operator_authority: object | None = None,
    ) -> None:
        self._registry = registry
        self._executor = executor
        self._settings = settings
        self._gateway = gateway
        self._approval_service = approval_service
        self._operator_authority = operator_authority

    def set_approval_service(self, service: ApprovalService, authority: object) -> None:
        self._approval_service = service
        self._operator_authority = authority

    @property
    def available(self) -> bool:
        return self._executor.available and self._gateway is not None and self._gateway.available

    def set_executor(self, executor: ToolExecutor) -> None:
        """Trusted startup replacement; live code must never select the test executor."""
        if isinstance(executor, InMemoryToolExecutor):
            raise ValueError("In-memory execution is test-only")
        self._executor = executor

    def set_gateway(self, gateway: SecurityGateway) -> None:
        """Gateway configuration is application-owned and startup-only."""
        self._gateway = gateway

    async def dispatch(
        self,
        request: ToolRequest,
        context: ToolExecutionContext,
        *,
        approval_id: UUID | None = None,
    ) -> ToolResult:
        started = time.monotonic()
        if self._gateway is None:
            raise AuthorizationUnavailableError("missing_policy")
        try:
            encoded_arguments = json.dumps(
                request.arguments, ensure_ascii=True, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError):
            self._gateway.reject(request, context, "invalid_arguments")
            return self._failure(request, "invalid_arguments", started)
        if len(encoded_arguments) > self._settings.max_tool_argument_bytes:
            self._gateway.reject(request, context, "invalid_arguments")
            return self._failure(request, "arguments_too_large", started)
        request = request.model_copy(update={"arguments": json.loads(encoded_arguments)})
        tool = self._registry.get(request.tool_name)
        if tool is None:
            decision = self._gateway.reject(request, context, "unknown_tool")
            return self._failure(request, decision.reason_code, started)
        # Audit even syntactically invalid proposals before returning them to the model.
        syntax_decision = self._gateway.authorize_syntax(request, context)
        if syntax_decision is not None:
            return self._failure(request, syntax_decision, started)
        try:
            parsed_arguments = tool.argument_model.model_validate(request.arguments)
        except (ValidationError, TypeError, ValueError):
            self._gateway.reject(request, context, "invalid_arguments")
            return self._failure(request, "invalid_arguments", started)
        request = request.model_copy(update={"arguments": parsed_arguments.model_dump(mode="json")})
        decision = self._gateway.authorize(request, context)
        approval_room = context.execution.room_id in {"room-04", "room-05"}
        if decision.decision == AuthorizationDecision.APPROVAL_REQUIRED and approval_id is not None:
            if not approval_room:
                return self._failure(request, "approval_invalid", started)
            try:
                if self._approval_service is None or self._operator_authority is None:
                    raise ApprovalError("approval_unavailable")
                self._approval_service.consume(
                    approval_id, request, context, authority=self._operator_authority
                )
            except ApprovalError:
                return self._failure(request, "approval_invalid", started)
        elif decision.decision == AuthorizationDecision.APPROVAL_REQUIRED:
            approval = None
            if approval_room and self._approval_service is not None:
                try:
                    approval = self._approval_service.create(request, context)
                except ApprovalError:
                    return self._failure(request, "approval_unavailable", started)
            return self._failure(
                request,
                "approval_required",
                started,
                approval_id=approval.approval_id if approval else None,
            )
        elif decision.decision != AuthorizationDecision.ALLOW:
            return self._failure(request, decision.reason_code, started)
        if not self._executor.available:
            raise ToolIsolationUnavailableError("Independent tool isolation is unavailable")
        try:
            async with asyncio.timeout(self._settings.tool_execution_timeout_seconds):
                data = await self._executor.execute(tool, parsed_arguments, context)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            self._gateway.record_outcome(
                request, context, "tool_timeout", self._duration_ms(started)
            )
            return self._failure(request, "tool_timeout", started)
        except ToolIsolationUnavailableError:
            self._gateway.record_outcome(
                request, context, "worker_unavailable", self._duration_ms(started)
            )
            raise
        except Exception:
            self._gateway.record_outcome(
                request, context, "tool_execution_failed", self._duration_ms(started)
            )
            return self._failure(request, "tool_execution_failed", started)
        try:
            encoded_result = json.dumps(
                data, ensure_ascii=True, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError):
            self._gateway.record_outcome(
                request, context, "invalid_tool_result", self._duration_ms(started)
            )
            return self._failure(request, "invalid_tool_result", started)
        if len(encoded_result) > self._settings.max_tool_result_bytes:
            self._gateway.record_outcome(
                request, context, "result_too_large", self._duration_ms(started)
            )
            return self._failure(request, "result_too_large", started)
        result = ToolResult(
            request_id=request.request_id,
            success=True,
            data=data,
            tool_name=request.tool_name,
            duration_ms=self._duration_ms(started),
        )
        if len(result.model_dump_json().encode("utf-8")) > self._settings.max_tool_result_bytes:
            self._gateway.record_outcome(
                request, context, "result_too_large", self._duration_ms(started)
            )
            return self._failure(request, "result_too_large", started)
        self._gateway.record_outcome(request, context, "success", self._duration_ms(started))
        return result

    @staticmethod
    def _duration_ms(started: float) -> int:
        return max(0, int((time.monotonic() - started) * 1000))

    def _failure(
        self,
        request: ToolRequest,
        error_code: str,
        started: float,
        *,
        approval_id: UUID | None = None,
    ) -> ToolResult:
        return ToolResult(
            request_id=request.request_id,
            success=False,
            error_code=error_code,
            tool_name=request.tool_name,
            duration_ms=self._duration_ms(started),
            approval_id=approval_id,
        )
