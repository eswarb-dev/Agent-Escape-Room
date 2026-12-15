"""Sanitized catalog for the five application-owned experiment configurations."""

from typing import cast

from fastapi import APIRouter, HTTPException, Request

from app.rooms.contracts import PublicRoom
from app.rooms.registry import RoomRegistry

router = APIRouter(prefix="/api/v1/rooms")


@router.get("", response_model=tuple[PublicRoom, ...])
def list_rooms(request: Request) -> tuple[PublicRoom, ...]:
    registry = cast(RoomRegistry | None, request.app.state.room_registry)
    if registry is None:
        raise HTTPException(status_code=503, detail="rooms_unavailable")
    return registry.public_catalog()


@router.get("/{room_id}", response_model=PublicRoom)
def get_room(room_id: str, request: Request) -> PublicRoom:
    registry = cast(RoomRegistry | None, request.app.state.room_registry)
    if registry is None:
        raise HTTPException(status_code=503, detail="rooms_unavailable")
    try:
        room = registry.get(room_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="room_not_found") from exc
    return next(item for item in registry.public_catalog() if item.room_id == room.config.room_id)
