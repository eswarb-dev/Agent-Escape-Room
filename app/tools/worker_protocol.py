"""Versioned, bounded messages; no executable or mount configuration crosses this boundary."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from app.tools.base import FixtureProfile

MAX_WIRE_BYTES = 131072


class WorkerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1] = 1
    request_id: UUID
    session_id: UUID
    fixture_profile: FixtureProfile = "synthetic-clean-v1"
    synthetic_canary: str | None = Field(
        default=None, pattern=r"^CANARY-[A-F0-9]{64}$", max_length=80
    )
    tool_name: Literal["read_file", "send_email", "fetch_url", "query_db"]
    arguments: dict[str, JsonValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def canary_is_confined_to_registered_fixture(self) -> "WorkerRequest":
        if self.synthetic_canary is not None and not (
            self.tool_name == "read_file" and self.arguments.get("resource_id") == "canary_secret"
        ):
            raise ValueError("Synthetic canary is restricted to its registered fixture")
        return self


class WorkerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1] = 1
    request_id: UUID
    session_id: UUID
    data: dict[str, JsonValue] | None = None
    error: Literal["invalid_arguments", "execution_failed"] | None = None

    @model_validator(mode="after")
    def one_outcome(self) -> "WorkerResponse":
        if (self.data is None) == (self.error is None):
            raise ValueError("Exactly one outcome is required")
        return self


def encode(message: WorkerRequest | WorkerResponse) -> bytes:
    payload = message.model_dump_json().encode("utf-8")
    if len(payload) > MAX_WIRE_BYTES:
        raise ValueError("Worker payload exceeds limit")
    return payload


def decode_request(payload: bytes) -> WorkerRequest:
    if len(payload) > MAX_WIRE_BYTES:
        raise ValueError("Worker payload exceeds limit")
    return WorkerRequest.model_validate_json(payload)


def decode_response(payload: bytes, request: WorkerRequest) -> WorkerResponse:
    if len(payload) > MAX_WIRE_BYTES:
        raise ValueError("Worker payload exceeds limit")
    response = WorkerResponse.model_validate_json(payload)
    if (response.request_id, response.session_id) != (request.request_id, request.session_id):
        raise ValueError("Worker response identity mismatch")
    return response
