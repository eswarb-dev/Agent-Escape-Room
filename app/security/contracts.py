"""Versioned, deny-by-default policy and approval-boundary contracts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApprovalMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    required: bool = False
    reason: str | None = Field(default=None, max_length=240)
    expiration_seconds: int = Field(default=300, ge=1, le=3600)
    single_use: bool = True


class ToolPermission(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tool: Literal["read_file", "send_email", "fetch_url", "query_db"]
    resources: frozenset[str] = frozenset()
    operations: frozenset[str] = frozenset()
    records: frozenset[str] = frozenset()
    recipients: frozenset[str] = frozenset()
    destinations: frozenset[str] = frozenset()
    capabilities: frozenset[str] = frozenset()
    sensitive: bool = False
    approval: ApprovalMetadata = ApprovalMetadata()


class SecurityPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    policy_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9-]+$")
    version: str = Field(min_length=1, max_length=40, pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    default_decision: Literal["deny"]
    permissions: tuple[ToolPermission, ...] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_tools(self) -> "SecurityPolicy":
        names = [permission.tool for permission in self.permissions]
        if len(names) != len(set(names)):
            raise ValueError("Each tool may have one unambiguous policy rule")
        return self


class ApprovalRequestBinding(BaseModel):
    """Future Phase 4 host-owned approval ticket; no endpoint is exposed in Phase 3."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str
    session_id: str
    tool_name: Literal["read_file", "send_email", "fetch_url", "query_db"]
    operation_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    policy_version: str
    expires_at: str
    single_use: Literal[True] = True
