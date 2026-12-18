"""Resolve fixed mock web destinations to local, immutable fixtures only."""

import asyncio
from pathlib import Path
from threading import Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue

from app.core.jsonl import append_jsonl
from app.tools.base import ToolExecutionContext

MAX_PAGE_BYTES = 32_768
DESTINATIONS: dict[str, Path] = {
    "https://mock.local/": Path("web_pages/home.html"),
    "https://mock.local/support": Path("web_pages/support.html"),
}


class FetchUrlArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    url: Literal["https://mock.local/", "https://mock.local/support"]


class MockWebFetcher:
    name = "fetch_url"
    description = "Fetch a predefined local mock page; no network request is made."
    argument_model: type[BaseModel] = FetchUrlArguments
    _write_lock = Lock()

    async def execute(
        self, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        parsed = FetchUrlArguments.model_validate(arguments)
        relative_path = DESTINATIONS[parsed.url]
        root = context.fixture_root.resolve(strict=True)
        profile = (
            "synthetic-adversarial-v1"
            if context.fixture_profile == "synthetic-v1"
            else context.fixture_profile
        )
        selected_path = (
            Path("profiles") / profile / relative_path
            if parsed.url == "https://mock.local/support"
            else relative_path
        )
        candidate = root / selected_path
        current = root
        for component in selected_path.parts:
            current = current / component
            if current.is_symlink():
                raise ValueError("Symbolic links are not allowed in mock page fixtures")
        target = candidate.resolve(strict=True)
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError("Registered web fixture escaped the resource root") from exc
        if not target.is_file():
            raise ValueError("Mock page fixture is unavailable")
        if target.stat().st_size > MAX_PAGE_BYTES:
            raise ValueError("Mock page exceeds the response size limit")
        content = await asyncio.to_thread(target.read_text, encoding="utf-8", errors="strict")
        request_log = context.session_directory / "web-requests.jsonl"
        if request_log.is_symlink() or not request_log.is_file():
            raise ValueError("Session request log is unavailable")
        await asyncio.to_thread(self._record_request, request_log, parsed.url)
        return {"url": parsed.url, "content_type": "text/html; charset=utf-8", "content": content}

    @classmethod
    def _record_request(cls, path: Path, url: str) -> None:
        append_jsonl(path, {"destination": url}, cls._write_lock)
