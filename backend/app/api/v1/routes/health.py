"""Health and readiness check endpoints."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db.session import check_database_connection, check_vector_table_ready
from app.schemas.common import (
    APIErrorResponse,
    APIResponse,
    DatabaseHealthData,
    HealthStatusData,
    ReadinessStatusData,
    StorageHealthData,
    VectorStoreHealthData,
    WorkerHealthData,
)
from app.services.document_worker import document_worker
from app.services.storage_service import check_storage_writable

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=APIResponse[HealthStatusData],
    summary="Basic service health check",
)
def health_check() -> APIResponse[HealthStatusData]:
    """Verify that the FastAPI backend is running."""
    return APIResponse(
        success=True,
        message="Backend service is healthy",
        data=HealthStatusData(
            status="ok",
            app_name=settings.app_name,
            environment=settings.app_env,
        ),
    )


@router.get(
    "/health/ready",
    response_model=APIResponse[ReadinessStatusData],
    summary="Readiness and SQLite, vector, storage, and worker dependency checks",
)
def readiness_check() -> APIResponse[ReadinessStatusData] | JSONResponse:
    """Verify critical dependencies without exposing internal paths or credentials."""
    db_status: dict | None = None
    db_ok = False
    try:
        db_status = check_database_connection()
        db_ok = (
            bool(db_status.get("connected"))
            and bool(db_status.get("foreign_keys_enabled"))
            and db_status.get("journal_mode") == "wal"
        )
    except (SQLAlchemyError, OSError):
        db_ok = False

    vector_ok = False
    vector_status = {"ready": False, "backend": settings.vector_backend.strip().lower()}
    if db_ok:
        try:
            vector_status = check_vector_table_ready()
            vector_ok = bool(vector_status.get("ready"))
        except (SQLAlchemyError, OSError):
            vector_ok = False

    storage_ok = False
    try:
        storage_ok = check_storage_writable()
    except OSError:
        storage_ok = False

    worker_snapshot = document_worker.status_snapshot()
    worker_ok = bool(worker_snapshot.get("ready"))

    if not (db_ok and vector_ok and storage_ok and worker_ok) or db_status is None:
        error_payload = APIErrorResponse(
            success=False,
            message="One or more critical dependencies are unavailable",
            error_code="SERVICE_UNAVAILABLE",
            details={
                "database": db_ok,
                "vector_store": vector_ok,
                "storage": storage_ok,
                "worker": worker_ok,
            },
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=error_payload.model_dump(),
        )

    return APIResponse(
        success=True,
        message="Backend dependencies are ready",
        data=ReadinessStatusData(
            status="ready",
            database=DatabaseHealthData(**db_status),
            vector_store=VectorStoreHealthData(**vector_status),
            storage=StorageHealthData(ready=True, writable=True),
            worker=WorkerHealthData(**worker_snapshot),
        ),
    )
