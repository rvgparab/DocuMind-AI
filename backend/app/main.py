"""FastAPI application entry point for DocuMind AI."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.dependencies import UNSAFE_HTTP_METHODS
from app.api.v1.router import api_router
from app.core.config import Settings, settings
from app.core.exceptions import AppException
from app.core.logging_config import RequestLoggingMiddleware, configure_logging
from app.core.security import constant_time_equals
from app.core.security_headers import SecurityHeadersMiddleware
from app.db.session import SessionLocal, check_database_connection, engine
from app.schemas.common import APIErrorResponse
from app.services.auth_service import AuthService
from app.services.document_worker import document_worker


class CSRFProtectionMiddleware:
    """Pure ASGI middleware enforcing double-submit CSRF tokens on cookie sessions."""

    def __init__(
        self,
        app,
        exempt_paths: set[str],
        app_settings: Settings | None = None,
    ) -> None:
        self.app = app
        self.exempt_paths = exempt_paths
        self._settings = app_settings or settings

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        if (
            request.method.upper() in UNSAFE_HTTP_METHODS
            and request.url.path not in self.exempt_paths
            and self._settings.session_cookie_name in request.cookies
        ):
            csrf_cookie = request.cookies.get(self._settings.csrf_cookie_name)
            csrf_header = request.headers.get(self._settings.csrf_header_name)
            if (
                not csrf_cookie
                or not csrf_header
                or not constant_time_equals(csrf_cookie, csrf_header)
            ):
                error_payload = APIErrorResponse(
                    success=False,
                    message="CSRF token missing or invalid",
                    error_code="CSRF_VALIDATION_FAILED",
                    details=None,
                )
                response = JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content=error_payload.model_dump(),
                )
                await response(scope, receive, send)
                return

        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Verify SQLite, prune stale sessions, recover jobs/deletions, and start worker."""
    check_database_connection()
    try:
        with SessionLocal() as db:
            AuthService.prune_stale_sessions(db)
    except SQLAlchemyError:
        logging.getLogger("app.startup").warning("Skipped startup session cleanup due to DB state")
    document_worker.start()
    try:
        yield
    finally:
        document_worker.stop()
        engine.dispose()


def create_application(app_settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    effective_settings = app_settings or settings
    effective_settings.validate_production_readiness()
    configure_logging(effective_settings.log_level)

    docs_url = None if effective_settings.is_production else "/docs"
    redoc_url = None if effective_settings.is_production else "/redoc"
    openapi_url = None if effective_settings.is_production else "/openapi.json"

    application = FastAPI(
        title=effective_settings.app_name,
        version="0.1.0",
        description="DocuMind AI backend API foundation",
        lifespan=lifespan,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    csrf_exempt_paths = {
        f"{effective_settings.api_v1_prefix}/auth/login",
        f"{effective_settings.api_v1_prefix}/auth/register",
    }

    # Registered in inside-out order: last registered runs outermost on incoming requests.
    # Outer execution order:
    # SecurityHeadersMiddleware -> CORSMiddleware -> RequestLoggingMiddleware -> CSRFProtectionMiddleware -> Router
    application.add_middleware(
        CSRFProtectionMiddleware,
        exempt_paths=csrf_exempt_paths,
        app_settings=effective_settings,
    )
    application.add_middleware(RequestLoggingMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=effective_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", effective_settings.csrf_header_name, "Accept"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    application.add_middleware(
        SecurityHeadersMiddleware,
        app_settings=effective_settings,
    )

    @application.exception_handler(AppException)
    async def app_exception_handler(_request: Request, exc: AppException) -> JSONResponse:
        error_payload = APIErrorResponse(
            success=False,
            message=exc.message,
            error_code=exc.error_code,
            details=exc.details,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload.model_dump(),
            headers=exc.headers,
        )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        error_code = (
            "RESOURCE_NOT_FOUND"
            if exc.status_code == status.HTTP_404_NOT_FOUND
            else f"HTTP_{exc.status_code}"
        )
        error_payload = APIErrorResponse(
            success=False,
            message=str(exc.detail),
            error_code=error_code,
            details=None,
        )
        return JSONResponse(status_code=exc.status_code, content=error_payload.model_dump())

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        error_payload = APIErrorResponse(
            success=False,
            message="Request validation failed",
            error_code="VALIDATION_ERROR",
            details=jsonable_encoder(exc.errors()),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=error_payload.model_dump(),
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
        # Never expose internal stack traces or filesystem paths to API clients.
        error_payload = APIErrorResponse(
            success=False,
            message="An internal server error occurred",
            error_code="INTERNAL_ERROR",
            details=None,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_payload.model_dump(),
        )

    application.include_router(api_router, prefix=effective_settings.api_v1_prefix)
    return application


app = create_application()
