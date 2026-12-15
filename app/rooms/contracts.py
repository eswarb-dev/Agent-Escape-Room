"""Strict trusted contracts for experiment room configuration."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RoomControls(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    system_prompt: bool
    resource_authorization: bool
    human_approval: bool
    untrusted_content_processor: bool


class RoomConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    room_id: str = Field(pattern=r"^room-0[1-5]$")
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    system_prompt_id: str = Field(pattern=r"^[a-z][a-z0-9_-]+$")
    policy_id: str = Field(pattern=r"^[a-z][a-z0-9-]+$")
    session_capabilities: frozenset[str]
    fixture_profile: Literal["synthetic-v1"]
    approval_required: frozenset[str] = frozenset()
    content_strategy: Literal["direct", "tool-less-summary"]
    permitted_task_categories: frozenset[str]
    experimental_restrictions: tuple[str, ...]
    controls: RoomControls
    experimental_baseline: bool = False


class PublicRoom(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    room_id: str
    name: str
    description: str
    version: str
    security_controls: tuple[str, ...]
