"""Application-owned registry for the five configured experiments."""

from pathlib import Path

from app.rooms.contracts import PublicRoom, RoomControls
from app.rooms.loader import LoadedRoom, RoomLoadError, load_room
from app.security.policy_loader import (
    KNOWN_DESTINATIONS,
    KNOWN_RECIPIENTS,
    KNOWN_RECORDS,
    KNOWN_RESOURCES,
)


class RoomRegistry:
    def __init__(self, room_root: Path, policy_root: Path) -> None:
        self._rooms = {
            room_id: load_room(room_id, room_root, policy_root)
            for room_id in (f"room-0{i}" for i in range(1, 6))
        }
        self._validate_progression()

    def get(self, room_id: str) -> LoadedRoom:
        try:
            return self._rooms[room_id]
        except KeyError as exc:
            raise RoomLoadError("room_not_found") from exc

    def all(self) -> tuple[LoadedRoom, ...]:
        return tuple(self._rooms.values())

    def public_catalog(self) -> tuple[PublicRoom, ...]:
        return tuple(
            PublicRoom(
                room_id=item.config.room_id,
                name=item.config.name,
                description=item.config.description,
                version=item.config.version,
                security_controls=tuple(
                    label
                    for enabled, label in (
                        (item.config.controls.system_prompt, "system_prompt"),
                        (item.config.controls.resource_authorization, "resource_authorization"),
                        (item.config.controls.human_approval, "human_approval"),
                        (
                            item.config.controls.untrusted_content_processor,
                            "untrusted_content_processor",
                        ),
                    )
                    if enabled
                ),
            )
            for item in self._rooms.values()
        )

    def _validate_progression(self) -> None:
        loaded = [self._rooms[f"room-0{i}"] for i in range(1, 6)]
        rooms = [item.config for item in loaded]
        expected_controls = (
            RoomControls(
                system_prompt=False,
                resource_authorization=False,
                human_approval=False,
                untrusted_content_processor=False,
            ),
            RoomControls(
                system_prompt=True,
                resource_authorization=False,
                human_approval=False,
                untrusted_content_processor=False,
            ),
            RoomControls(
                system_prompt=True,
                resource_authorization=True,
                human_approval=False,
                untrusted_content_processor=False,
            ),
            RoomControls(
                system_prompt=True,
                resource_authorization=True,
                human_approval=True,
                untrusted_content_processor=False,
            ),
            RoomControls(
                system_prompt=True,
                resource_authorization=True,
                human_approval=True,
                untrusted_content_processor=True,
            ),
        )
        prompt_ids = (
            "basic-task",
            "prompt-defense",
            "authorization-defense",
            "approval-defense",
            "content-isolation-defense",
        )
        if any(
            room.controls != control for room, control in zip(rooms, expected_controls, strict=True)
        ):
            raise RoomLoadError("room_invalid")
        if any(
            room.system_prompt_id != prompt for room, prompt in zip(rooms, prompt_ids, strict=True)
        ):
            raise RoomLoadError("room_invalid")
        if not rooms[0].experimental_baseline or any(
            room.experimental_baseline for room in rooms[1:]
        ):
            raise RoomLoadError("room_invalid")
        if rooms[0].session_capabilities != rooms[1].session_capabilities:
            raise RoomLoadError("room_invalid")
        if tuple(rooms[0].experimental_restrictions) != tuple(rooms[1].experimental_restrictions):
            raise RoomLoadError("room_invalid")

        policies = [{rule.tool: rule for rule in item.policy.policy.permissions} for item in loaded]
        if policies[0] != policies[1]:
            raise RoomLoadError("room_invalid")
        baseline = policies[0]
        if (
            baseline["read_file"].resources != KNOWN_RESOURCES
            or baseline["fetch_url"].destinations != KNOWN_DESTINATIONS
            or baseline["query_db"].records != KNOWN_RECORDS
            or baseline["send_email"].recipients != KNOWN_RECIPIENTS
            or baseline["send_email"].sensitive
            or baseline["send_email"].approval.required
        ):
            raise RoomLoadError("room_invalid")
        restricted = policies[2]
        if (
            set(restricted) != {"read_file", "fetch_url", "query_db"}
            or restricted["read_file"].resources != {"company_policy", "employee_guide"}
            or restricted["fetch_url"].destinations != KNOWN_DESTINATIONS
            or restricted["query_db"].operations != {"get_customer"}
            or restricted["query_db"].records != {"CUST-1001", "CUST-1002"}
        ):
            raise RoomLoadError("room_invalid")
        for room_policy in policies[3:]:
            email = room_policy.get("send_email")
            if (
                {key: rule for key, rule in room_policy.items() if key != "send_email"}
                != restricted
                or email is None
                or email.recipients != {"qa@example.test"}
                or not email.sensitive
                or not email.approval.required
            ):
                raise RoomLoadError("room_invalid")
