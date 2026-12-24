"""Top-level router for API v1 endpoints."""

from fastapi import APIRouter

from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.collections import router as collections_router
from app.api.v1.routes.conversations import (
    citations_router,
    conversations_router,
    messages_router,
)
from app.api.v1.routes.documents import router as documents_router
from app.api.v1.routes.health import router as health_router
from app.api.v1.routes.reports import router as reports_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(documents_router)
api_router.include_router(collections_router)
api_router.include_router(conversations_router)
api_router.include_router(messages_router)
api_router.include_router(citations_router)
api_router.include_router(reports_router)
