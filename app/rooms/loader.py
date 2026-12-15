"""Load only application-owned, bounded room configuration files."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml  # type: ignore[import-untyped]
from pydantic import ValidationError

from app.rooms.contracts import RoomConfig
from app.rooms.prompts import PROMPTS
from app.security.policy_loader import (
    LoadedPolicy,
    PolicyLoadError,
    UniqueKeySafeLoader,
    load_policy,
)

MAX_ROOM_BYTES = 16_384


class RoomLoadError(ValueError):
    """Unknown, invalid, or inconsistent room definition."""


@dataclass(frozen=True, slots=True)
class LoadedRoom:
    config: RoomConfig
    digest: str
    policy: LoadedPolicy
    system_prompt: str


def load_room(room_id: str, room_root: Path, policy_root: Path) -> LoadedRoom:
    if room_id not in {f"room-0{i}" for i in range(1, 6)}:
        raise RoomLoadError("room_not_found")
    path = room_root / f"{room_id.replace('-', '_')}.yaml"
    try:
        if path.is_symlink():
            raise RoomLoadError("room_invalid")
        resolved_root = room_root.resolve(strict=True)
        resolved = path.resolve(strict=True)
        if resolved.parent != resolved_root or resolved.stat().st_size > MAX_ROOM_BYTES:
            raise RoomLoadError("room_invalid")
        raw = resolved.read_bytes()
        config = RoomConfig.model_validate(yaml.load(raw, Loader=UniqueKeySafeLoader))
        if (
            config.room_id != room_id
            or config.version != "1.0.0"
            or config.system_prompt_id not in PROMPTS
        ):
            raise RoomLoadError("room_invalid")
        if config.policy_id != f"{room_id}-policy":
            raise RoomLoadError("room_invalid")
        policy_path = policy_root / f"{config.policy_id}.yaml"
        if policy_path.is_symlink() or policy_path.resolve(
            strict=True
        ).parent != policy_root.resolve(strict=True):
            raise RoomLoadError("room_invalid")
        policy = load_policy(policy_path)
        if (
            not config.approval_required <= {"send_email"}
            or config.controls.human_approval != bool(config.approval_required)
            or config.controls.untrusted_content_processor
            != (config.content_strategy == "tool-less-summary")
            or config.experimental_baseline != (room_id == "room-01")
            or not config.permitted_task_categories
            <= {"documents", "customers", "mock_web", "simulated_email"}
        ):
            raise RoomLoadError("room_invalid")
        if config.approval_required:
            email_rule = next(
                (rule for rule in policy.policy.permissions if rule.tool == "send_email"), None
            )
            if email_rule is None or not email_rule.approval.required or not email_rule.sensitive:
                raise RoomLoadError("room_invalid")
        if any(
            not rule.capabilities <= config.session_capabilities
            for rule in policy.policy.permissions
        ):
            raise RoomLoadError("room_invalid")
        if not config.session_capabilities <= {
            "read_public_documents",
            "query_synthetic_customers",
            "fetch_mock_pages",
            "send_synthetic_email",
        }:
            raise RoomLoadError("room_invalid")
        return LoadedRoom(
            config, hashlib.sha256(raw).hexdigest(), policy, PROMPTS[config.system_prompt_id]
        )
    except RoomLoadError:
        raise
    except (OSError, yaml.YAMLError, ValidationError, PolicyLoadError, ValueError) as exc:
        raise RoomLoadError("room_invalid") from exc
