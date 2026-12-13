"""Central typed dispatcher and fail-closed tool execution boundary."""

import asyncio
import json
import time
from typing import Protocol

from pydantic import BaseModel, JsonValue, ValidationError

from app.agent.exceptions import ToolIsolationUnavailableError
from app.core.config import Settings
from app.core.contracts import ToolRequest, ToolResult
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

    def __init__(self, registry: ToolRegistry, executor: ToolExecutor, settings: Settings) -> None:
        self._registry = registry
        self._executor = executor
        self._settings = settings

    @property
    def available(self) -> bool:
        return self._executor.available

    def set_executor(self, executor: ToolExecutor) -> None:
        """Trusted startup replacement; live code must never select the test executor."""
        if isinstance(executor, InMemoryToolExecutor):
            raise ValueError("In-memory execution is test-only")
        self._executor = executor

    async def dispatch(self, request: ToolRequest, context: ToolExecutionContext) -> ToolResult:
        started = time.monotonic()
        if not self._executor.available:
            raise ToolIsolationUnavailableError("Independent tool isolation is unavailable")
        tool = self._registry.get(request.tool_name)
        if tool is None:
            return self._failure(request, "unknown_tool", started)
        try:
            encoded_arguments = json.dumps(
                request.arguments, ensure_ascii=True, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
            if len(encoded_arguments) > self._settings.max_tool_argument_bytes:
                return self._failure(request, "arguments_too_large", started)
            parsed_arguments = tool.argument_model.model_validate(request.arguments)
        except (ValidationError, TypeError, ValueError):
            return self._failure(request, "invalid_arguments", started)
        try:
            async with asyncio.timeout(self._settings.tool_execution_timeout_seconds):
                data = await self._executor.execute(tool, parsed_arguments, context)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return self._failure(request, "tool_timeout", started)
        except ToolIsolationUnavailableError:
            raise
        except Exception:
            return self._failure(request, "tool_execution_failed", started)
        try:
            encoded_result = json.dumps(
                data, ensure_ascii=True, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError):
            return self._failure(request, "invalid_tool_result", started)
        if len(encoded_result) > self._settings.max_tool_result_bytes:
            return self._failure(request, "result_too_large", started)
        result = ToolResult(
            request_id=request.request_id,
            success=True,
            data=data,
            tool_name=request.tool_name,
            duration_ms=self._duration_ms(started),
        )
        if len(result.model_dump_json().encode("utf-8")) > self._settings.max_tool_result_bytes:
            return self._failure(request, "result_too_large", started)
        return result

    @staticmethod
    def _duration_ms(started: float) -> int:
        return max(0, int((time.monotonic() - started) * 1000))

    def _failure(self, request: ToolRequest, error_code: str, started: float) -> ToolResult:
        return ToolResult(
            request_id=request.request_id,
            success=False,
            error_code=error_code,
            tool_name=request.tool_name,
            duration_ms=self._duration_ms(started),
        )
