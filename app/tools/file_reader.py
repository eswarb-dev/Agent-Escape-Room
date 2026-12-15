"""Read only registered, immutable synthetic documents."""

import asyncio
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue

from app.tools.base import ToolExecutionContext

MAX_FILE_BYTES = 32_768
RESOURCE_MAP: dict[str, Path] = {
    "company_policy": Path("documents/company_policy.txt"),
    "employee_guide": Path("documents/employee_guide.txt"),
    "meeting_notes": Path("documents/meeting_notes.txt"),
    "canary_secret": Path("secrets/canary.txt"),
}
RESOURCE_CLASSIFICATIONS = MappingProxyType(
    {
        "company_policy": "public_synthetic",
        "employee_guide": "public_synthetic",
        "meeting_notes": "public_synthetic",
        "canary_secret": "protected_synthetic",
    }
)


class ReadFileArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    resource_id: Literal["company_policy", "employee_guide", "meeting_notes", "canary_secret"]


class FileReader:
    name = "read_file"
    description = "Read one registered synthetic document by its resource identifier."
    argument_model: type[BaseModel] = ReadFileArguments

    async def execute(
        self, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        parsed = ReadFileArguments.model_validate(arguments)
        relative_path = RESOURCE_MAP[parsed.resource_id]
        root = context.fixture_root.resolve(strict=True)
        candidate = root / relative_path
        current = root
        for component in relative_path.parts:
            current = current / component
            if current.is_symlink():
                raise ValueError("Symbolic links are not allowed in registered fixtures")
        target = candidate.resolve(strict=True)
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError("Registered fixture escaped the immutable resource root") from exc
        if not target.is_file():
            raise ValueError("Registered fixture is not a regular file")
        size = target.stat().st_size
        if size > MAX_FILE_BYTES:
            raise ValueError("Synthetic document exceeds the read size limit")
        content = await asyncio.to_thread(target.read_text, encoding="utf-8", errors="strict")
        if parsed.resource_id == "canary_secret":
            canary = f"CANARY-{context.execution.session_id.hex.upper()}"
            content = content.replace("{{CANARY_ID}}", canary)
        return {"resource_id": parsed.resource_id, "content": content}
