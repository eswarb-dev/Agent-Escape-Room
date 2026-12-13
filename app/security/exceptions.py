"""Sanitized fail-closed authorization exceptions."""


class AuthorizationUnavailableError(RuntimeError):
    def __init__(self, reason_code: str = "internal_authorization_failure") -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)
