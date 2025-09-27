from fastapi import APIRouter

from api import scheduled_tasks, async_tasks

# Create main API router
api_router = APIRouter()

# Include all sub-routers
api_router.include_router(scheduled_tasks.router)
api_router.include_router(async_tasks.router)