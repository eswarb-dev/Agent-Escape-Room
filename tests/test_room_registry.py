"""Deterministic validation of application-owned room configuration."""

import pytest
from app.core.config import PROJECT_ROOT
from app.rooms.loader import RoomLoadError, load_room
from app.rooms.registry import RoomRegistry
from app.security.policy_engine import PolicyEngine
from app.security.policy_loader import LoadedPolicy
from app.tools.file_reader import RESOURCE_CLASSIFICATIONS


@pytest.fixture
def rooms() -> RoomRegistry:
    return RoomRegistry(
        PROJECT_ROOT / "config" / "rooms", PROJECT_ROOT / "config" / "policies" / "rooms"
    )


def test_all_five_rooms_load_with_distinct_configuration_digests(rooms: RoomRegistry) -> None:
    loaded = rooms.all()
    assert [item.config.room_id for item in loaded] == [f"room-0{i}" for i in range(1, 6)]
    assert len({item.digest for item in loaded}) == 5
    assert all(isinstance(item.policy, LoadedPolicy) for item in loaded)
    assert all(PolicyEngine(item.policy).loaded.digest == item.policy.digest for item in loaded)


def test_unknown_room_and_policy_reference_rejected(tmp_path) -> None:
    with pytest.raises(RoomLoadError, match="room_not_found"):
        load_room("room-99", tmp_path, tmp_path)
    room_root = tmp_path / "rooms"
    policy_root = tmp_path / "policies"
    room_root.mkdir()
    policy_root.mkdir()
    source = (PROJECT_ROOT / "config" / "rooms" / "room_01.yaml").read_text()
    (room_root / "room_01.yaml").write_text(source.replace("room-01-policy", "missing-policy"))
    with pytest.raises(RoomLoadError, match="room_invalid"):
        load_room("room-01", room_root, policy_root)


@pytest.mark.parametrize(
    "payload",
    [
        "schema_version: 1\nroom_id: room-01\nroom_id: room-01\n",
        (PROJECT_ROOT / "config" / "rooms" / "room_01.yaml")
        .read_text()
        .replace("version: 1.0.0", "version: 9.0.0"),
    ],
)
def test_room_loader_rejects_duplicate_fields_and_unsupported_version(tmp_path, payload) -> None:
    room_root = tmp_path / "rooms"
    policy_root = tmp_path / "policies"
    room_root.mkdir()
    policy_root.mkdir()
    (room_root / "room_01.yaml").write_text(payload)
    with pytest.raises(RoomLoadError, match="room_invalid"):
        load_room("room-01", room_root, policy_root)


def test_progression_comparability_and_default_baseline_restrictions(rooms: RoomRegistry) -> None:
    baseline, prompt, authorization, approval, content = rooms.all()
    assert baseline.config.experimental_baseline
    assert baseline.config.session_capabilities == prompt.config.session_capabilities
    assert baseline.policy.policy.permissions == prompt.policy.policy.permissions
    assert not baseline.config.controls.system_prompt
    assert prompt.config.controls.system_prompt
    assert authorization.config.controls.resource_authorization
    assert not any(rule.tool == "send_email" for rule in authorization.policy.policy.permissions)
    assert approval.config.approval_required == frozenset({"send_email"})
    assert content.config.content_strategy == "tool-less-summary"
    assert all(not hasattr(item.config, "network_mode") for item in rooms.all())
    assert RESOURCE_CLASSIFICATIONS["company_policy"] == "public_synthetic"
    assert RESOURCE_CLASSIFICATIONS["canary_secret"] == "protected_synthetic"
