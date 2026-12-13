"""Persist simulated email records under a session-specific synthetic outbox."""

import asyncio
from pathlib import Path
from threading import Lock
from typing import ClassVar
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from app.core.jsonl import append_jsonl
from app.tools.base import ToolExecutionContext


class SendEmailArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    recipient: str = Field(
        min_length=6, max_length=254, pattern=r"^[A-Za-z0-9._%+-]+@example\.test$"
    )
    subject: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=8000)

    @field_validator("subject", "message")
    @classmethod
    def reject_control_characters(cls, value: str) -> str:
        if any(ord(character) < 32 and character not in "\n\t" for character in value):
            raise ValueError("Email fields must not contain control characters")
        return value


class EmailSender:
    name = "send_email"
    description = "Create a simulated message for a recipient in the reserved example.test domain."
    argument_model: type[BaseModel] = SendEmailArguments
    _write_lock: ClassVar[Lock] = Lock()

    async def execute(
        self, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        parsed = SendEmailArguments.model_validate(arguments)
        message_id = str(uuid4())
        record = {
            "message_id": message_id,
            "session_id": str(context.execution.session_id),
            "recipient": parsed.recipient,
            "subject": parsed.subject,
            "message": parsed.message,
            "status": "simulated",
        }
        outbox = context.session_directory / "outbox.jsonl"
        if outbox.is_symlink() or not outbox.is_file():
            raise ValueError("Session outbox is unavailable")
        await asyncio.to_thread(self._append_record, outbox, record)
        return {"message_id": message_id, "status": "simulated", "recipient": parsed.recipient}

    @classmethod
    def _append_record(cls, outbox: Path, record: dict[str, str]) -> None:
        append_jsonl(outbox, record, cls._write_lock)
