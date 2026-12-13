"""FastAPI application factory and process entry point."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import Settings, get_settings


class JsonLogFormatter(logging.Formatter):
    """Emit concise structured JSON logs without serializing settings or secrets."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            entry["exception_type"] = (
                record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
            )
        return json.dumps(entry, ensure_ascii=True)


def configure_logging(*, debug: bool = False) -> None:
    """Install a structured root handler only when the host has none configured."""
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        root_logger.addHandler(handler)
    root_logger.setLevel(logging.DEBUG if debug else logging.INFO)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create an application instance with injectable validated settings."""
    app_settings = settings or get_settings()
    configure_logging(debug=app_settings.debug)
    # Keep framework debug tracebacks disabled so API errors cannot disclose internals.
    application = FastAPI(title=app_settings.app_name, debug=False)
    application.state.settings = app_settings
    application.include_router(api_router)

    @application.exception_handler(HTTPException)
    async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        del request
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "http_error", "message": "Request could not be completed."}},
            headers=exc.headers,
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("app.errors").exception(
            "Unhandled application error", extra={"path": request.url.path}, exc_info=exc
        )
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Internal server error."}},
        )

    return application


app = create_app()
