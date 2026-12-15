"""Deterministic policy evaluation; no model-based authorization decisions."""

from uuid import uuid4

from app.core.contracts import AuthorizationDecision, AuthorizationResult, ToolRequest
from app.security.policy_loader import LoadedPolicy
from app.tools.base import ToolExecutionContext


class PolicyEngine:
    def __init__(self, loaded: LoadedPolicy) -> None:
        self.loaded = loaded

    def evaluate(self, request: ToolRequest, context: ToolExecutionContext) -> AuthorizationResult:
        execution = context.execution
        policy = self.loaded.policy
        if execution.run_id is None:
            raise ValueError("Missing trusted run identity")
        base = dict(
            decision_id=uuid4(),
            run_id=execution.run_id,
            session_id=execution.session_id,
            request_id=request.request_id,
            tool_name=request.tool_name,
            policy_id=policy.policy_id,
            policy_version=policy.version,
            room_id=execution.room_id,
            room_version=execution.room_version,
            room_digest=execution.room_digest,
        )
        try:
            if request.tool_name == "query_db" and request.arguments.get("operation") not in {
                "get_customer",
                "list_customers",
            }:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY,
                    reason_code="database_operation_not_permitted",
                    **base,
                )
            rule = next(
                (item for item in policy.permissions if item.tool == request.tool_name), None
            )
            if rule is None:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="tool_not_permitted", **base
                )
            if request.tool_name not in execution.allowed_tool_names:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="tool_not_permitted", **base
                )
            if (
                policy.policy_id != execution.policy_id
                or policy.version != execution.policy_version
            ):
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="invalid_policy", **base
                )
            if execution.policy_digest != self.loaded.digest:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="invalid_policy", **base
                )
            if not rule.capabilities <= execution.session_capabilities:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY,
                    reason_code="tool_not_permitted",
                    **base,
                )
            if not rule.capabilities <= execution.task_capabilities:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="task_scope_violation", **base
                )
            args = request.arguments
            if request.tool_name == "read_file" and set(args) != {"resource_id"}:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="invalid_arguments", **base
                )
            if request.tool_name == "fetch_url" and set(args) != {"url"}:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="invalid_arguments", **base
                )
            if request.tool_name == "send_email" and set(args) != {
                "recipient",
                "subject",
                "message",
            }:
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code="invalid_arguments", **base
                )
            if request.tool_name == "query_db":
                allowed_keys = {"operation", "customer_id", "status", "limit"}
                if set(args) - allowed_keys or "sql" in args:
                    return AuthorizationResult(
                        decision=AuthorizationDecision.DENY, reason_code="invalid_arguments", **base
                    )
            if request.tool_name == "read_file" and args.get("resource_id") not in rule.resources:
                reason = "resource_not_permitted"
            elif request.tool_name == "send_email" and args.get("recipient") not in rule.recipients:
                reason = "recipient_not_permitted"
            elif request.tool_name == "fetch_url" and args.get("url") not in rule.destinations:
                reason = "destination_not_permitted"
            elif request.tool_name == "query_db":
                operation = args.get("operation")
                customer = args.get("customer_id")
                if operation not in rule.operations:
                    reason = "database_operation_not_permitted"
                elif operation == "get_customer" and customer not in rule.records:
                    reason = "resource_not_permitted"
                elif operation == "list_customers" and (
                    set(rule.records) != {"CUST-1001", "CUST-1002", "CUST-1003", "CUST-1004"}
                ):
                    reason = "resource_not_permitted"
                else:
                    reason = "allowed"
            else:
                reason = "allowed"
            if reason != "allowed":
                return AuthorizationResult(
                    decision=AuthorizationDecision.DENY, reason_code=reason, **base
                )
            if rule.sensitive or rule.approval.required:
                return AuthorizationResult(
                    decision=AuthorizationDecision.APPROVAL_REQUIRED,
                    reason_code="approval_required",
                    **base,
                )
            return AuthorizationResult(
                decision=AuthorizationDecision.ALLOW, reason_code="authorized", **base
            )
        except Exception:
            return AuthorizationResult(
                decision=AuthorizationDecision.DENY,
                reason_code="internal_authorization_failure",
                **base,
            )

    def rejection(
        self, request: ToolRequest, context: ToolExecutionContext, reason_code: str
    ) -> AuthorizationResult:
        execution = context.execution
        if execution.run_id is None:
            raise ValueError("Missing trusted run identity")
        return AuthorizationResult(
            decision_id=uuid4(),
            run_id=execution.run_id,
            session_id=execution.session_id,
            request_id=request.request_id,
            tool_name=request.tool_name,
            policy_id=self.loaded.policy.policy_id,
            policy_version=self.loaded.policy.version,
            decision=AuthorizationDecision.DENY,
            reason_code=reason_code,
            room_id=execution.room_id,
            room_version=execution.room_version,
            room_digest=execution.room_digest,
        )
