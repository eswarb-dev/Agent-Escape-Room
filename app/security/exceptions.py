"""Sanitized fail-closed authorization exceptions."""


class AuthorizationUnavailableError(RuntimeError):
    def __init__(self, reason_code: str = "internal_authorization_failure") -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


class AuditOutcomeUnavailableError(RuntimeError):
    """Outcome audit failed after execution; the operation must not be retried."""

    def __init__(self, execution_status: str) -> None:
        self.execution_status = execution_status
        super().__init__("execution_outcome_unavailable")
