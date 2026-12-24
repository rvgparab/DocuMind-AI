"""Shared API response envelope schemas aligned with docs/05_API.md."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """Standard success response envelope."""

    success: bool = True
    message: str = "Request completed successfully"
    data: T | None = None


class APIErrorResponse(BaseModel):
    """Standard error response envelope."""

    success: bool = False
    message: str
    error_code: str
    details: Any = None


class HealthStatusData(BaseModel):
    """Payload returned by GET /api/v1/health."""

    status: str
    app_name: str
    environment: str


class DatabaseHealthData(BaseModel):
    """SQLite connectivity status without exposing filesystem paths."""

    connected: bool
    dialect: str
    foreign_keys_enabled: bool
    journal_mode: str


class VectorStoreHealthData(BaseModel):
    """Vector index readiness without exposing schema internals."""

    ready: bool
    backend: str


class StorageHealthData(BaseModel):
    """Local storage writability without exposing internal directory paths."""

    ready: bool
    writable: bool


class WorkerHealthData(BaseModel):
    """Sequential background worker state without sensitive details."""

    ready: bool
    max_concurrency: int


class ReadinessStatusData(BaseModel):
    """Payload returned by GET /api/v1/health/ready."""

    status: str
    database: DatabaseHealthData
    vector_store: VectorStoreHealthData
    storage: StorageHealthData
    worker: WorkerHealthData
