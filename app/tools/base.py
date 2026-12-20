"""Typed tool interfaces and trusted-only execution context."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, JsonValue

from app.core.contracts import ExecutionContext

FixtureProfile = Literal["synthetic-v1", "synthetic-clean-v1", "synthetic-adversarial-v1"]


@dataclass(frozen=True, slots=True)
class ToolExecutionContext:
    """Application-owned filesystem roots accompanying trusted session identity."""

    execution: ExecutionContext
    fixture_root: Path
    session_directory: Path
    fixture_profile: FixtureProfile = "synthetic-clean-v1"
    synthetic_canary: str | None = None
    integrity_callback: Callable[[str, str], None] | None = None


class Tool(Protocol):
    """Fixed tool interface implemented only by application-owned tools."""

    name: str
    description: str
    argument_model: type[BaseModel]

    async def execute(
        self, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        """Execute against synthetic resources and return JSON-safe data."""
        ...
