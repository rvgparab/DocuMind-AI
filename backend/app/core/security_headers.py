"""HTTP security headers ASGI middleware protecting API and PDF preview responses."""

from starlette.datastructures import MutableHeaders

from app.core.config import Settings, settings as default_settings


def _is_document_file_path(path: str, api_prefix: str) -> bool:
    """Return True when path targets original PDF preview/download streaming."""
    prefix = f"{api_prefix.rstrip('/')}/documents/"
    return path.startswith(prefix) and path.endswith("/file")


def _is_docs_path(path: str) -> bool:
    """Return True for interactive OpenAPI/Swagger UI paths."""
    return path in {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}


class SecurityHeadersMiddleware:
    """Pure ASGI middleware applying defensive security headers without breaking CORS or PDF frames."""

    def __init__(self, app, app_settings: Settings | None = None) -> None:
        self.app = app
        self._settings = app_settings or default_settings

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        is_pdf_file = _is_document_file_path(path, self._settings.api_v1_prefix)
        is_docs = _is_docs_path(path)
        is_api = path.startswith(self._settings.api_v1_prefix)

        async def send_with_security_headers(message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
                headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")

                if self._settings.is_production:
                    headers.setdefault(
                        "Strict-Transport-Security",
                        "max-age=31536000; includeSubDomains",
                    )

                if is_pdf_file:
                    allowed_frames = ["'self'", *self._settings.cors_origins_list]
                    headers.setdefault(
                        "Content-Security-Policy",
                        f"frame-ancestors {' '.join(allowed_frames)}",
                    )
                    headers.setdefault("Cache-Control", "private, no-store")
                elif is_docs:
                    headers.setdefault("X-Frame-Options", "DENY")
                elif is_api:
                    headers.setdefault(
                        "Content-Security-Policy",
                        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
                    )
                    headers.setdefault("X-Frame-Options", "DENY")
                    headers.setdefault("Cache-Control", "no-store")
                    headers.setdefault("Pragma", "no-cache")
                else:
                    headers.setdefault("X-Frame-Options", "DENY")

            await send(message)

        await self.app(scope, receive, send_with_security_headers)
