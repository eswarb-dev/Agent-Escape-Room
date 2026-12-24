"""Top-level API router registration."""

from fastapi import APIRouter

from app.api.routes.agent import router as agent_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.health import router as health_router
from app.api.routes.models import router as models_router
from app.api.routes.rooms import router as rooms_router
from app.api.routes.tools import router as tools_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(models_router, tags=["models"])
api_router.include_router(tools_router, tags=["tools"])
api_router.include_router(agent_router, tags=["agent"])
api_router.include_router(rooms_router, tags=["rooms"])
api_router.include_router(dashboard_router, tags=["dashboard"])
