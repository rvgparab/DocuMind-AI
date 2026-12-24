"""Tests for Phase 8 Milestone 1: security headers, rate limiting, logging, and prod guardrails."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import io
import logging
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.logging_config import SensitiveDataFilter, configure_logging, redact_sensitive_text
from app.core.rate_limit import InMemorySlidingWindowRateLimiter, rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_application
from app.schemas.auth import RegisterRequest
from app.services.auth_service import AuthService


class ProductionConfigGuardrailsTests(unittest.TestCase):
    """Verifies fail-fast production checks without breaking local development."""

    def test_development_defaults_remain_valid(self) -> None:
        dev = Settings(app_env="development")
        dev.validate_production_readiness()

    def test_valid_production_settings_pass(self) -> None:
        prod = Settings(
            app_env="production",
            cors_origins="https://documind.example.com",
            cookie_secure=None,
            cookie_samesite="lax",
            model_provider="ollama",
            rate_limit_enabled=True,
        )
        prod.validate_production_readiness()
        self.assertTrue(prod.is_production)
        self.assertTrue(prod.cookie_secure_effective)

    def test_production_rejects_insecure_settings_and_fail_fast_in_create_app(self) -> None:
        invalid_cases = [
            Settings(app_env="production", cors_origins="http://documind.example.com"),
            Settings(app_env="production", cors_origins="https://localhost:5173"),
            Settings(app_env="production", cors_origins="https://documind.example.com", cookie_secure=False),
            Settings(app_env="production", cors_origins="https://documind.example.com", model_provider="mock"),
            Settings(app_env="production", cors_origins="https://documind.example.com", rate_limit_enabled=False),
            Settings(app_env="production", cors_origins=""),
        ]
        for bad_settings in invalid_cases:
            with self.assertRaises(ValueError):
                bad_settings.validate_production_readiness()
            with self.assertRaises(ValueError):
                create_application(app_settings=bad_settings)


class RateLimiterUnitTests(unittest.TestCase):
    """Verifies sliding-window semantics, bounded eviction, and thread safety."""

    def test_sliding_window_allows_then_blocks_until_window_expires(self) -> None:
        limiter = InMemorySlidingWindowRateLimiter()
        d1 = limiter.check(bucket="auth", key="ip:127.0.0.1", limit=2, window_seconds=60, now=100.0)
        d2 = limiter.check(bucket="auth", key="ip:127.0.0.1", limit=2, window_seconds=60, now=110.0)
        d3 = limiter.check(bucket="auth", key="ip:127.0.0.1", limit=2, window_seconds=60, now=120.0)

        self.assertTrue(d1.allowed)
        self.assertEqual(d1.remaining, 1)
        self.assertTrue(d2.allowed)
        self.assertEqual(d2.remaining, 0)
        self.assertFalse(d3.allowed)
        self.assertEqual(d3.retry_after_seconds, 40)

        # Once oldest attempt (t=100) slides out at t=161, one new attempt is allowed.
        d4 = limiter.check(bucket="auth", key="ip:127.0.0.1", limit=2, window_seconds=60, now=161.0)
        self.assertTrue(d4.allowed)

    def test_concurrent_threads_respect_exact_limit(self) -> None:
        limiter = InMemorySlidingWindowRateLimiter()

        def attempt(_idx: int) -> bool:
            return limiter.check(
                bucket="chat",
                key="user:thread-test",
                limit=5,
                window_seconds=60,
                now=500.0,
            ).allowed

        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(attempt, range(25)))

        self.assertEqual(sum(1 for ok in outcomes if ok), 5)
        self.assertEqual(sum(1 for ok in outcomes if not ok), 20)

    def test_max_tracked_keys_caps_memory_growth(self) -> None:
        limiter = InMemorySlidingWindowRateLimiter(max_tracked_keys=100)
        for idx in range(250):
            limiter.check(bucket="auth", key=f"ip:10.0.0.{idx}", limit=5, window_seconds=60, now=10.0)
        self.assertLessEqual(len(limiter._windows), 100)


class LoggingRedactionTests(unittest.TestCase):
    """Verifies secret/prompt/document redaction and query-string exclusion."""

    def test_sensitive_data_filter_scrubs_secrets_and_prompts(self) -> None:
        raw = (
            'cookie: documind_session=secret-session-val; documind_csrf=csrf123 '
            'Authorization: Bearer my-secret-token X-CSRF-Token: header-tok '
            '{"password": "MySecretPassword1!", "question": "private question", '
            '"chunk_text": "confidential chunk", "quoted_text": "verbatim secret"}'
        )
        redacted = redact_sensitive_text(raw)
        for sensitive in (
            "secret-session-val",
            "csrf123",
            "my-secret-token",
            "header-tok",
            "MySecretPassword1!",
            "private question",
            "confidential chunk",
            "verbatim secret",
        ):
            self.assertNotIn(sensitive, redacted)
        self.assertIn("[REDACTED]", redacted)

        stream = io.StringIO()
        logger = logging.getLogger("app.test_redaction")
        logger.handlers.clear()
        logger.setLevel(logging.INFO)
        logger.propagate = False
        handler = logging.StreamHandler(stream)
        handler.setFormatter(logging.Formatter("req=%(request_id)s msg=%(message)s"))
        handler.addFilter(SensitiveDataFilter())
        logger.addHandler(handler)

        logger.info("user password=%s documind_session=%s", "SuperSecret123", "rawtok999")
        output = stream.getvalue()
        self.assertNotIn("SuperSecret123", output)
        self.assertNotIn("rawtok999", output)
        self.assertIn("req=-", output)
        self.assertIn("[REDACTED]", output)


class MiddlewareHeadersAndRateLimitHTTPTests(unittest.TestCase):
    """End-to-end FastAPI TestClient verification of headers, middleware order, CORS, and 429."""

    def setUp(self) -> None:
        rate_limiter.reset()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "phase8_m1.db"
        self.engine = create_engine(
            f"sqlite:///{self.db_path.as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.engine, "connect")
        def _pragmas(dbapi_conn, _record) -> None:
            cur = dbapi_conn.cursor()
            try:
                cur.execute("PRAGMA busy_timeout = 5000")
                cur.execute("PRAGMA foreign_keys = ON")
                cur.execute("PRAGMA journal_mode = WAL")
            finally:
                cur.close()

        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

    def tearDown(self) -> None:
        rate_limiter.reset()
        self.engine.dispose()
        self.tmp_dir.cleanup()

    @contextmanager
    def _build_client(self, custom_settings: Settings | None = None):
        app = create_application(app_settings=custom_settings)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client

    def _create_verified_user_cookies(
        self,
        client: TestClient,
        *,
        email: str,
    ) -> dict[str, str]:
        with self.SessionLocal() as db:
            AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Security Tester",
                    email=email,
                    password="StrongPassword123",
                ),
            )
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPassword123"},
        )
        self.assertEqual(resp.status_code, 200)
        return {
            "csrf": client.cookies.get("documind_csrf", ""),
        }

    def test_security_headers_cors_preflight_and_pdf_frame_policy(self) -> None:
        dev_settings = Settings(
            app_env="development",
            cors_origins="http://localhost:5173,http://localhost:5174",
        )
        with self._build_client(dev_settings) as client:
            # 1. Normal health endpoint headers + request ID
            health_resp = client.get(
                "/api/v1/health?token=should-not-be-logged",
                headers={"X-Request-ID": "req-abc-123"},
            )
            self.assertEqual(health_resp.status_code, 200)
            self.assertEqual(health_resp.headers.get("x-request-id"), "req-abc-123")
            self.assertEqual(health_resp.headers.get("x-content-type-options"), "nosniff")
            self.assertEqual(health_resp.headers.get("x-frame-options"), "DENY")
            self.assertEqual(
                health_resp.headers.get("content-security-policy"),
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.assertEqual(health_resp.headers.get("cache-control"), "no-store")
            self.assertNotIn("strict-transport-security", health_resp.headers)

            # 2. CORS preflight still passes with security headers intact
            preflight_resp = client.options(
                "/api/v1/auth/register",
                headers={
                    "Origin": "http://localhost:5174",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type, X-CSRF-Token",
                },
            )
            self.assertEqual(preflight_resp.status_code, 200)
            self.assertEqual(
                preflight_resp.headers.get("access-control-allow-origin"),
                "http://localhost:5174",
            )
            self.assertEqual(
                preflight_resp.headers.get("access-control-allow-credentials"),
                "true",
            )
            self.assertEqual(preflight_resp.headers.get("x-content-type-options"), "nosniff")

            # 3. Document preview route allows configured frontend iframe ancestors (no X-Frame-Options: DENY)
            tokens = self._create_verified_user_cookies(client, email="preview-sec@example.com")
            self.assertTrue(tokens["csrf"])
            file_resp = client.get(
                "/api/v1/documents/nonexistent-doc-id/file",
                headers={"Origin": "http://localhost:5173"},
            )
            self.assertEqual(file_resp.status_code, 404)
            csp = file_resp.headers.get("content-security-policy", "")
            self.assertIn("frame-ancestors 'self' http://localhost:5173 http://localhost:5174", csp)
            self.assertNotIn("x-frame-options", file_resp.headers)
            self.assertEqual(
                file_resp.headers.get("access-control-allow-origin"),
                "http://localhost:5173",
            )

            # 4. Request logging emits path without query strings
            log_stream = io.StringIO()
            http_logger = logging.getLogger("app.http")
            configure_logging("INFO")
            test_handler = logging.StreamHandler(log_stream)
            http_logger.addHandler(test_handler)
            try:
                client.get("/api/v1/health?secret_param=topsecret123")
            finally:
                http_logger.removeHandler(test_handler)
            logged = log_stream.getvalue()
            self.assertIn("path=/api/v1/health", logged)
            self.assertNotIn("topsecret123", logged)

    def test_production_hsts_and_disabled_openapi_docs(self) -> None:
        prod_settings = Settings(
            app_env="production",
            cors_origins="https://documind.example.com",
            model_provider="ollama",
            rate_limit_enabled=True,
        )
        with self._build_client(prod_settings) as client:
            health = client.get("/api/v1/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(
                health.headers.get("strict-transport-security"),
                "max-age=31536000; includeSubDomains",
            )
            self.assertEqual(client.get("/docs").status_code, 404)
            self.assertEqual(client.get("/openapi.json").status_code, 404)

    def test_auth_upload_and_chat_rate_limiting_format_and_csrf_preservation(self) -> None:
        with patch("app.core.rate_limit.settings.rate_limit_enabled", True), patch(
            "app.core.rate_limit.settings.rate_limit_auth_requests", 2
        ), patch("app.core.rate_limit.settings.rate_limit_upload_requests", 1), patch(
            "app.core.rate_limit.settings.rate_limit_chat_requests", 1
        ), patch("app.core.rate_limit.settings.rate_limit_window_seconds", 60):
            with self._build_client() as client:
                # Login limited after 2 attempts per IP -> 3rd returns 429 + Retry-After
                r1 = client.post(
                    "/api/v1/auth/login",
                    json={"email": "nobody@example.com", "password": "WrongPassword1"},
                )
                r2 = client.post(
                    "/api/v1/auth/login",
                    json={"email": "nobody@example.com", "password": "WrongPassword1"},
                )
                r3 = client.post(
                    "/api/v1/auth/login",
                    json={"email": "nobody@example.com", "password": "WrongPassword1"},
                    headers={"Origin": "http://localhost:5174"},
                )
                self.assertEqual(r1.status_code, 401)
                self.assertEqual(r2.status_code, 401)
                self.assertEqual(r3.status_code, 429)
                self.assertIn("retry-after", r3.headers)
                self.assertGreaterEqual(int(r3.headers["retry-after"]), 1)
                self.assertEqual(r3.headers.get("access-control-allow-origin"), "http://localhost:5174")
                payload = r3.json()
                self.assertFalse(payload["success"])
                self.assertEqual(payload["error_code"], "RATE_LIMIT_EXCEEDED")
                self.assertIn("retry_after_seconds", payload["details"])

                # Reset rate limiter and log in User 1 cleanly to test CSRF + upload/chat limits
                rate_limiter.reset()
                tokens = self._create_verified_user_cookies(client, email="rl-user1@example.com")
                csrf_headers = {"X-CSRF-Token": tokens["csrf"]}

                # Missing CSRF still fails cleanly with 403 before route execution
                no_csrf_conv = client.post(
                    "/api/v1/conversations",
                    json={"title": "Blocked without CSRF", "document_ids": []},
                )
                self.assertEqual(no_csrf_conv.status_code, 403)
                self.assertEqual(no_csrf_conv.json()["error_code"], "CSRF_VALIDATION_FAILED")

                conv_resp = client.post(
                    "/api/v1/conversations",
                    json={"title": "Rate limit thread", "document_ids": []},
                    headers=csrf_headers,
                )
                self.assertEqual(conv_resp.status_code, 201)
                conv_id = conv_resp.json()["data"]["id"]

                # First chat call consumes the 1-request user bucket (no docs -> insufficient evidence)
                chat1 = client.post(
                    f"/api/v1/conversations/{conv_id}/messages",
                    json={"question": "First question"},
                    headers=csrf_headers,
                )
                self.assertEqual(chat1.status_code, 201)

                # Second chat call exceeds per-user limit -> 429 RATE_LIMIT_EXCEEDED
                chat2 = client.post(
                    f"/api/v1/conversations/{conv_id}/messages",
                    json={"question": "Second rapid question"},
                    headers=csrf_headers,
                )
                self.assertEqual(chat2.status_code, 429)
                self.assertEqual(chat2.json()["error_code"], "RATE_LIMIT_EXCEEDED")
                self.assertIn("retry-after", chat2.headers)

                # Upload limit for same user: invalid empty upload hits upload handler once (400),
                # second hits 429 before processing.
                up1 = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("empty.pdf", b"", "application/pdf")},
                    headers=csrf_headers,
                )
                self.assertEqual(up1.status_code, 400)
                up2 = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("empty.pdf", b"", "application/pdf")},
                    headers=csrf_headers,
                )
                self.assertEqual(up2.status_code, 429)
                self.assertEqual(up2.json()["error_code"], "RATE_LIMIT_EXCEEDED")
