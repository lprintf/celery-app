from fastapi import APIRouter

from api import tasks

# Create main API router
api_router = APIRouter()

# Include all sub-routers
api_router.include_router(tasks.router)
