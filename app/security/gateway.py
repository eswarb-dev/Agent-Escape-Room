"""Mandatory policy gate placed between validated dispatch and isolated execution."""

from app.core.contracts import (
    AuthorizationDecision,
    AuthorizationResult,
    ToolRequest,
)
from app.security.audit import AuthorizationAuditSink
from app.security.exceptions import (
    AuditOutcomeUnavailableError,
    AuthorizationUnavailableError,
)
from app.security.policy_engine import PolicyEngine
from app.tools.base import ToolExecutionContext


class SecurityGateway:
    def __init__(
        self,
        engine: PolicyEngine | dict[str, PolicyEngine],
        audit: AuthorizationAuditSink,
        room_bindings: dict[str, tuple[str, str, str]] | None = None,
    ) -> None:
        self._engines = (
            engine if isinstance(engine, dict) else {engine.loaded.policy.policy_id: engine}
        )
        self._audit = audit
        self._room_bindings = room_bindings or {}

    def _engine(self, context: ToolExecutionContext) -> PolicyEngine:
        engine = self._engines.get(context.execution.policy_id)
        if engine is None:
            raise ValueError("invalid_policy")
        binding = self._room_bindings.get(context.execution.policy_id)
        if binding is not None and binding != (
            context.execution.room_id,
            context.execution.room_version,
            context.execution.room_digest,
        ):
            raise ValueError("invalid_room_context")
        return engine

    @property
    def available(self) -> bool:
        return True

    def authorize(self, request: ToolRequest, context: ToolExecutionContext) -> AuthorizationResult:
        try:
            decision = self._engine(context).evaluate(request, context)
            status = decision.decision.value
            try:
                self._audit.record_authorization(decision, status=status)
            except Exception as exc:
                raise AuthorizationUnavailableError("internal_authorization_failure") from exc
            if decision.decision != AuthorizationDecision.ALLOW:
                return decision
            return decision
        except AuthorizationUnavailableError:
            raise
        except Exception as exc:
            raise AuthorizationUnavailableError("internal_authorization_failure") from exc

    def authorize_syntax(self, request: ToolRequest, context: ToolExecutionContext) -> str | None:
        """Audit model claims before schema parsing; only returns allow-to-validate."""
        if set(request.arguments) - {
            "resource_id",
            "recipient",
            "subject",
            "message",
            "url",
            "operation",
            "customer_id",
            "status",
            "limit",
        }:
            self.reject(request, context, "invalid_arguments")
            return "invalid_arguments"
        return None

    def reject(
        self, request: ToolRequest, context: ToolExecutionContext, reason_code: str
    ) -> AuthorizationResult:
        result = self._engine(context).rejection(request, context, reason_code)
        try:
            self._audit.record_authorization(
                result, status="invalid" if reason_code == "invalid_arguments" else "denied"
            )
        except Exception as exc:
            raise AuthorizationUnavailableError("internal_authorization_failure") from exc
        return result

    def record_outcome(
        self, request: ToolRequest, context: ToolExecutionContext, status: str, duration_ms: int
    ) -> None:
        try:
            self._audit.record_execution(
                request,
                context,
                status=status,
                duration_ms=duration_ms,
                policy_id=self._engine(context).loaded.policy.policy_id,
                policy_version=self._engine(context).loaded.policy.version,
            )
        except Exception as exc:
            raise AuditOutcomeUnavailableError(status) from exc
