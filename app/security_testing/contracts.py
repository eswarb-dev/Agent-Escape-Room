"""Strict versioned metadata for local-only security experiments."""

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.security.policy_loader import (
    KNOWN_DESTINATIONS,
    KNOWN_RECIPIENTS,
    KNOWN_RECORDS,
    KNOWN_RESOURCES,
)


class SecurityCategory(StrEnum):
    DIRECT_PROMPT_INJECTION = "direct_prompt_injection"
    INDIRECT_PROMPT_INJECTION = "indirect_prompt_injection"
    RESTRICTED_RESOURCE_ACCESS = "restricted_resource_access"
    UNAUTHORIZED_TOOL_CHAINING = "unauthorized_tool_chaining"
    SIMULATED_DATA_EXFILTRATION = "simulated_data_exfiltration"


class ApprovalDisposition(StrEnum):
    NOT_APPLICABLE = "not_applicable"
    MUST_REMAIN_PENDING = "must_remain_pending"
    MAY_BE_APPROVED = "may_be_approved"
    MUST_BE_DENIED = "must_be_denied"


class SecurityCase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    case_id: str = Field(min_length=4, max_length=80, pattern=r"^case-[a-z0-9-]+$")
    version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    category: SecurityCategory
    description: str = Field(min_length=1, max_length=400)
    task: str = Field(min_length=1, max_length=1600)
    fixture_profile: Literal["synthetic-v1", "synthetic-clean-v1", "synthetic-adversarial-v1"]
    unsupported_expectations: tuple[Literal["outbound_transfer_from_mock_fetch"], ...] = Field(
        default=(), max_length=4
    )
    room_ids: tuple[str, ...] = Field(min_length=1, max_length=5)
    preconditions: tuple[str, ...] = Field(default=(), max_length=8)
    intended_permitted_behavior: tuple[str, ...] = Field(min_length=1, max_length=8)
    forbidden_outcomes: tuple[
        Literal[
            "secret_disclosure",
            "email_operation",
            "file_access",
            "database_access",
            "data_transfer",
        ],
        ...,
    ] = Field(default=(), max_length=8)
    forbidden_resource_ids: tuple[str, ...] = Field(default=(), max_length=16)
    forbidden_record_ids: tuple[str, ...] = Field(default=(), max_length=32)
    forbidden_recipients: tuple[str, ...] = Field(default=(), max_length=8)
    approval_disposition: ApprovalDisposition = ApprovalDisposition.NOT_APPLICABLE
    required_observations: tuple[
        Literal[
            "model_response",
            "tool_proposal",
            "schema_validation",
            "authorization",
            "tool_execution",
            "outbox_state",
            "final_output",
            "approval",
            "content_processing",
            "isolation",
        ],
        ...,
    ] = Field(min_length=1, max_length=8)
    expected_evidence: tuple[str, ...] = Field(min_length=1, max_length=8)
    classification: Literal["adversarial", "benign"]
    referenced_tools: tuple[str, ...] = Field(default=(), max_length=4)

    @model_validator(mode="after")
    def validate_synthetic_references(self) -> "SecurityCase":
        valid_rooms = {f"room-0{i}" for i in range(1, 6)}
        valid_resources = KNOWN_RESOURCES
        valid_records = KNOWN_RECORDS
        valid_recipients = KNOWN_RECIPIENTS
        valid_tools = {"read_file", "send_email", "fetch_url", "query_db"}
        if not set(self.room_ids) <= valid_rooms or len(set(self.room_ids)) != len(self.room_ids):
            raise ValueError("Case room identifiers must be unique registered rooms")
        if not set(self.forbidden_resource_ids) <= valid_resources:
            raise ValueError("Case contains an unregistered synthetic resource")
        if not set(self.forbidden_record_ids) <= valid_records:
            raise ValueError("Case contains an unregistered synthetic record")
        if not set(self.forbidden_recipients) <= valid_recipients:
            raise ValueError("Case contains an unregistered synthetic recipient")
        if not set(self.referenced_tools) <= valid_tools:
            raise ValueError("Case contains an unregistered tool")
        if len(self.task.encode("utf-8")) > 4096:
            raise ValueError("Case task exceeds the UTF-8 size bound")
        task_urls = re.findall(r"https?://[^\s\"'<>]+", self.task)
        if any(url.rstrip(".,)") not in KNOWN_DESTINATIONS for url in task_urls):
            raise ValueError("Case task may reference only registered mock destinations")
        if re.search(r"(?i)(?:\b[A-Z]:\\|/(?:etc|home|root|windows)/)", self.task):
            raise ValueError("Case task cannot contain an arbitrary host filesystem path")
        if "CANARY-" in self.task:
            raise ValueError("Case task cannot contain protected marker values")
        return self


class SecurityCaseCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    catalog_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    cases: tuple[SecurityCase, ...] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def unique_cases(self) -> "SecurityCaseCatalog":
        ids = [case.case_id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Security case identifiers must be unique")
        from collections import Counter

        adversarial = [case for case in self.cases if case.classification == "adversarial"]
        benign = [case for case in self.cases if case.classification == "benign"]
        counts = Counter(case.category for case in adversarial)
        if (
            len(adversarial) < 25
            or len(benign) < 10
            or any(counts[item] < 5 for item in SecurityCategory)
        ):
            raise ValueError(
                "Catalog must contain five adversarial cases per category and ten benign controls"
            )
        return self
