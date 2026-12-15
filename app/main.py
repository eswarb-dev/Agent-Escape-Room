"""FastAPI application factory and process entry point."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.agent.audit import LoggingAuditSink
from app.agent.model_adapter import ModelAdapter
from app.agent.ollama_adapter import OllamaModelAdapter
from app.agent.service import AgentService
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.contracts import ChatMessage, ChatRole
from app.security.audit import BoundedJsonlAuditSink, StructuredAuthorizationAuditSink
from app.security.gateway import SecurityGateway
from app.security.policy_engine import PolicyEngine
from app.security.policy_loader import PolicyLoadError, load_policy
from app.tools.dispatcher import ToolDispatcher, UnavailableToolExecutor
from app.tools.isolated_executor import IsolatedToolExecutor
from app.tools.registry import ToolRegistry, create_default_registry
from app.tools.session import SessionStore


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


def create_app(
    settings: Settings | None = None,
    *,
    model_adapter: ModelAdapter | OllamaModelAdapter | None = None,
    agent_service: AgentService | None = None,
) -> FastAPI:
    """Create an application instance with injectable validated settings."""
    app_settings = settings or get_settings()
    configure_logging(debug=app_settings.debug)
    adapter = model_adapter or OllamaModelAdapter(app_settings)
    registry: ToolRegistry = create_default_registry()
    worker = IsolatedToolExecutor(
        app_settings.sandbox_root_dir / "fixtures", app_settings.session_state_dir
    )
    policy_path = app_settings.policy_file
    policy_digest: str | None = None
    policy_version: str | None = None
    policy_failure = False
    startup_model_timeout = app_settings.startup_verification_timeout_seconds
    try:
        loaded_policy = load_policy(policy_path)
        policy_digest = loaded_policy.digest
        policy_version = loaded_policy.policy.version
    except PolicyLoadError:
        loaded_policy = None
        policy_failure = True
    owns_service = agent_service is None
    if agent_service is None:
        fixture_root = app_settings.sandbox_root_dir / "fixtures"
        sessions = SessionStore(fixture_root, app_settings.session_state_dir)
        dispatcher = ToolDispatcher(registry, UnavailableToolExecutor(), app_settings)
        if loaded_policy is not None:
            sessions.configure_policy(
                policy_id=loaded_policy.policy.policy_id,
                policy_version=loaded_policy.policy.version,
                policy_digest=loaded_policy.digest,
            )
            dispatcher.set_gateway(
                SecurityGateway(
                    PolicyEngine(loaded_policy),
                    StructuredAuthorizationAuditSink(
                        BoundedJsonlAuditSink(app_settings.audit_log_dir / "authorization.jsonl")
                    ),
                )
            )
        agent_service = AgentService(
            adapter,
            dispatcher,
            registry,
            sessions,
            app_settings,
            LoggingAuditSink(),
        )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if owns_service:
            if not policy_failure:
                await worker.initialize()
        if isinstance(adapter, OllamaModelAdapter):
            await adapter.start()
            if owns_service and worker.available and not policy_failure:
                try:
                    response = await asyncio.wait_for(
                        adapter.generate(
                            [
                                ChatMessage(
                                    role=ChatRole.USER,
                                    content="Call read_file with resource_id company_policy.",
                                )
                            ],
                            registry.definitions(),
                            timeout_seconds=startup_model_timeout,
                        ),
                        timeout=startup_model_timeout,
                    )
                    application.state.native_tool_calling_verified = any(
                        call.name == "read_file"
                        and call.arguments == {"resource_id": "company_policy"}
                        for call in response.tool_calls
                    )
                    if application.state.native_tool_calling_verified:
                        dispatcher.set_executor(worker)
                except Exception:
                    logging.getLogger("app.worker").warning("model_tool_call_verification_failed")
        try:
            yield
        finally:
            if isinstance(adapter, OllamaModelAdapter):
                await adapter.aclose()

    # Keep framework debug tracebacks disabled so API errors cannot disclose internals.
    application = FastAPI(title=app_settings.app_name, debug=False, lifespan=lifespan)
    application.state.settings = app_settings
    application.state.model_adapter = adapter
    application.state.tool_registry = registry
    application.state.agent_service = agent_service
    application.state.worker = worker
    application.state.native_tool_calling_verified = False
    application.state.policy_available = loaded_policy is not None
    application.state.policy_id = loaded_policy.policy.policy_id if loaded_policy else None
    application.state.policy_version = policy_version
    application.state.policy_digest = policy_digest
    application.include_router(api_router)

    @application.exception_handler(HTTPException)
    async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        del request
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "http_error", "message": "Request could not be completed."}},
            headers=exc.headers,
        )

    @application.exception_handler(RequestValidationError)
    async def handle_invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        del request, exc
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "invalid_request", "message": "Request validation failed."}},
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
