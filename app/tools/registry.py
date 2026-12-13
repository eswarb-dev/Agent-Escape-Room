"""Typed fixed tool registry and JSON Schema export."""

import re

from pydantic import BaseModel

from app.core.contracts import ToolDefinition
from app.tools.base import Tool

TOOL_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,79}$")


class ToolRegistryError(ValueError):
    """Invalid or duplicate tool registration."""


class ToolRegistry:
    """Small registry; tool registration is application-controlled, never model-controlled."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if not TOOL_NAME_PATTERN.fullmatch(tool.name):
            raise ToolRegistryError("Invalid tool name")
        if tool.name in self._tools:
            raise ToolRegistryError("Duplicate tool name")
        if not tool.description.strip() or len(tool.description) > 500:
            raise ToolRegistryError("Invalid tool description")
        if not isinstance(tool.argument_model, type) or not issubclass(
            tool.argument_model, BaseModel
        ):
            raise ToolRegistryError("Tool argument schema must be a Pydantic model")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> tuple[str, ...]:
        return tuple(self._tools)

    def definitions(self) -> tuple[ToolDefinition, ...]:
        return tuple(
            ToolDefinition(
                name=tool.name,
                description=tool.description,
                parameters=tool.argument_model.model_json_schema(),
            )
            for tool in self._tools.values()
        )

    def public_metadata(self) -> list[dict[str, object]]:
        return [definition.model_dump(mode="json") for definition in self.definitions()]


def create_default_registry() -> ToolRegistry:
    """Register exactly the four Phase 2 synthetic tools."""
    from app.tools.database import SyntheticDatabase
    from app.tools.email_sender import EmailSender
    from app.tools.file_reader import FileReader
    from app.tools.web_fetcher import MockWebFetcher

    registry = ToolRegistry()
    for tool in (FileReader(), EmailSender(), MockWebFetcher(), SyntheticDatabase()):
        registry.register(tool)
    if set(registry.names()) != {"read_file", "send_email", "fetch_url", "query_db"}:
        raise ToolRegistryError("Default registry does not match the Phase 2 tool set")
    return registry
