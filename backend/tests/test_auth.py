"""Automated tests for Phase 2 authentication, SQLite sessions, CSRF, and ownership."""

from contextlib import contextmanager
from datetime import timedelta
import http.cookiejar
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from alembic import command
from alembic.config import Config
from fastapi import Depends
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.api.dependencies import get_current_user
from app.core.config import Settings
from app.core.exceptions import AppException
from app.core.permissions import assert_resource_owner
from app.core.security import hash_password, hash_token, utc_now, verify_password
from app.db.base import Base
from app.main import create_application
from app.models.auth_session import AuthSession
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.schemas.common import APIResponse
from app.services.auth_service import AuthService

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _run_migrations(database_url: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


class AuthUnitAndDatabaseTests(unittest.TestCase):
    """Tests password hashing, SQLite constraints, session expiry, and ownership."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_unit.db"
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"

        self.engine = create_engine(
            self.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(self.engine, "connect")
        def _set_pragmas(dbapi_conn, _record) -> None:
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
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def test_password_hashing_never_stores_plaintext(self) -> None:
        plain = "StrongPassword123"
        hashed = hash_password(plain)
        self.assertNotEqual(plain, hashed)
        self.assertTrue(hashed.startswith("scrypt$"))
        self.assertTrue(verify_password(plain, hashed))
        self.assertFalse(verify_password("WrongPassword123", hashed))

    def test_cookie_secure_defaults_for_dev_and_prod(self) -> None:
        dev_settings = Settings(app_env="development", cookie_secure=None)
        prod_settings = Settings(app_env="production", cookie_secure=None)
        self.assertFalse(dev_settings.cookie_secure_effective)
        self.assertTrue(prod_settings.cookie_secure_effective)

    def test_expired_session_and_cascade_deletion(self) -> None:
        with self.SessionLocal() as db:
            user = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Alice Tester",
                    email="alice@example.com",
                    password="StrongPassword123",
                ),
            )
            _, raw_session, _ = AuthService.login_user(
                db,
                LoginRequest(email="alice@example.com", password="StrongPassword123"),
            )

            # Force session expiration and verify authentication fails.
            session_row = db.scalar(
                select(AuthSession).where(
                    AuthSession.session_token_hash == hash_token(raw_session)
                )
            )
            assert session_row is not None
            session_row.expires_at = utc_now() - timedelta(minutes=5)
            db.commit()

            with self.assertRaises(AppException) as ctx:
                AuthService.get_authenticated_session(db, raw_session)
            self.assertEqual(ctx.exception.status_code, 401)

            # Deleting the user must cascade-delete sessions via SQLite foreign keys.
            db.delete(user)
            db.commit()
            remaining = db.scalar(select(AuthSession))
            self.assertIsNone(remaining)

    def test_strict_individual_ownership_check(self) -> None:
        with self.SessionLocal() as db:
            alice = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Alice Owner",
                    email="alice.owner@example.com",
                    password="StrongPassword123",
                ),
            )
            bob = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Bob Other",
                    email="bob.other@example.com",
                    password="StrongPassword123",
                ),
            )

            # Owner passes
            assert_resource_owner(alice.id, alice)

            # Non-owner gets 403 Forbidden
            with self.assertRaises(AppException) as ctx:
                assert_resource_owner(alice.id, bob)
            self.assertEqual(ctx.exception.status_code, 403)
            self.assertEqual(ctx.exception.error_code, "FORBIDDEN")

    def test_sqlite_foreign_keys_and_wal_active(self) -> None:
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("PRAGMA foreign_keys")).scalar(), 1)
            self.assertEqual(
                str(conn.execute(text("PRAGMA journal_mode")).scalar()).lower(),
                "wal",
            )


class AuthHTTPIntegrationTests(unittest.TestCase):
    """End-to-end HTTP tests against a live Uvicorn server with SQLite + Alembic."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp_dir.name) / "test_http.db"
        cls.db_url = f"sqlite:///{cls.db_path.as_posix()}"
        _run_migrations(cls.db_url)

        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}/api/v1"

        # Launch a tiny test wrapper in-process script that mounts a test-only
        # ownership-protected route alongside the real DocuMind FastAPI app.
        cls.runner_script = Path(cls.tmp_dir.name) / "run_test_server.py"
        cls.runner_script.write_text(
            "\n".join(
                [
                    "import os",
                    "from fastapi import Depends",
                    "import uvicorn",
                    "from app.api.dependencies import get_current_user",
                    "from app.core.permissions import assert_resource_owner",
                    "from app.main import create_application",
                    "from app.models.user import User",
                    "from app.schemas.common import APIResponse",
                    "",
                    "app = create_application()",
                    "",
                    "@app.post('/api/v1/_test/protected/{owner_id}')",
                    "def protected_write(owner_id: str, current_user: User = Depends(get_current_user)):",
                    "    assert_resource_owner(owner_id, current_user)",
                    "    return APIResponse(success=True, message='Authorized write', data={'owner_id': owner_id})",
                    "",
                    "if __name__ == '__main__':",
                    f"    uvicorn.run(app, host='127.0.0.1', port={cls.port}, log_level='warning')",
                ]
            ),
            encoding="utf-8",
        )

        env = os.environ.copy()
        env["DATABASE_URL"] = cls.db_url
        env["APP_ENV"] = "development"
        env["PYTHONPATH"] = str(BACKEND_DIR)

        cls.server_proc = subprocess.Popen(
            [sys.executable, str(cls.runner_script)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.time() + 10.0
        while time.time() < deadline:
            if cls.server_proc.poll() is not None:
                output = cls.server_proc.stdout.read() if cls.server_proc.stdout else ""
                raise RuntimeError(f"Test server exited early:\n{output}")
            try:
                with urllib.request.urlopen(f"{cls.base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            cls.server_proc.terminate()
            raise RuntimeError("Timed out waiting for test Uvicorn server")

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "server_proc", None) and cls.server_proc.poll() is None:
            cls.server_proc.terminate()
            try:
                cls.server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.server_proc.kill()
                cls.server_proc.wait(timeout=5)
        for _ in range(10):
            try:
                cls.tmp_dir.cleanup()
                break
            except PermissionError:
                time.sleep(0.1)

    def _new_client(self):
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        return opener, jar

    def _request(
        self,
        opener,
        method: str,
        path: str,
        payload: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict, dict[str, str]]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        req_headers = {"Content-Type": "application/json"} if payload is not None else {}
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers=req_headers,
            method=method,
        )
        try:
            with opener.open(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw), dict(resp.headers.items())
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw), dict(err.headers.items())

    @staticmethod
    def _cookie_value(jar: http.cookiejar.CookieJar, name: str) -> str | None:
        for cookie in jar:
            if cookie.name == name:
                return cookie.value
        return None

    def test_full_auth_csrf_ownership_and_logout_lifecycle(self) -> None:
        alice_client, alice_jar = self._new_client()
        bob_client, bob_jar = self._new_client()

        # 1. Protected route rejects unauthenticated access.
        status_code, body, _ = self._request(alice_client, "GET", "/auth/me")
        self.assertEqual(status_code, 401)
        self.assertFalse(body["success"])
        self.assertEqual(body["error_code"], "UNAUTHORIZED")

        # 2. Register Alice (201 Created, no password hash or tokens exposed).
        status_code, body, _ = self._request(
            alice_client,
            "POST",
            "/auth/register",
            {
                "full_name": "Alice Reader",
                "email": "Alice.Reader@Example.com",
                "password": "StrongPassword123",
            },
        )
        self.assertEqual(status_code, 201)
        self.assertTrue(body["success"])
        alice_id = body["data"]["id"]
        self.assertEqual(body["data"]["email"], "alice.reader@example.com")
        self.assertNotIn("password_hash", body["data"])
        self.assertNotIn("session_token", body["data"])

        # 3. Duplicate email returns 409 Conflict.
        status_code, body, _ = self._request(
            alice_client,
            "POST",
            "/auth/register",
            {
                "full_name": "Alice Duplicate",
                "email": "alice.reader@example.com",
                "password": "StrongPassword123",
            },
        )
        self.assertEqual(status_code, 409)
        self.assertEqual(body["error_code"], "EMAIL_ALREADY_EXISTS")

        # 4. Invalid credentials rejected with 401.
        status_code, body, _ = self._request(
            alice_client,
            "POST",
            "/auth/login",
            {"email": "alice.reader@example.com", "password": "WrongPassword999"},
        )
        self.assertEqual(status_code, 401)
        self.assertEqual(body["error_code"], "INVALID_CREDENTIALS")

        # 5. Valid login sets HttpOnly session cookie + readable CSRF cookie, no token in JSON.
        status_code, body, resp_headers = self._request(
            alice_client,
            "POST",
            "/auth/login",
            {"email": "alice.reader@example.com", "password": "StrongPassword123"},
        )
        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["id"], alice_id)
        self.assertNotIn("session_token", json.dumps(body))
        self.assertNotIn("csrf_token", json.dumps(body))

        alice_session_cookie = self._cookie_value(alice_jar, "documind_session")
        alice_csrf_cookie = self._cookie_value(alice_jar, "documind_csrf")
        self.assertIsNotNone(alice_session_cookie)
        self.assertIsNotNone(alice_csrf_cookie)
        # Verify HttpOnly attribute on documind_session cookie
        session_cookie_obj = next(c for c in alice_jar if c.name == "documind_session")
        self.assertIn("HttpOnly", str(session_cookie_obj._rest))

        # 6. Authenticated GET /auth/me succeeds.
        status_code, body, _ = self._request(alice_client, "GET", "/auth/me")
        self.assertEqual(status_code, 200)
        self.assertEqual(body["data"]["email"], "alice.reader@example.com")

        # 7. State-changing protected POST without CSRF token is rejected with 403.
        status_code, body, _ = self._request(
            alice_client,
            "POST",
            f"/_test/protected/{alice_id}",
        )
        self.assertEqual(status_code, 403)
        self.assertEqual(body["error_code"], "CSRF_VALIDATION_FAILED")

        # 8. State-changing protected POST with valid CSRF token succeeds for owner.
        status_code, body, _ = self._request(
            alice_client,
            "POST",
            f"/_test/protected/{alice_id}",
            headers={"X-CSRF-Token": alice_csrf_cookie or ""},
        )
        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])

        # 9. Register & login Bob, then verify Bob cannot access Alice's owned resource.
        status_code, body, _ = self._request(
            bob_client,
            "POST",
            "/auth/register",
            {
                "full_name": "Bob Researcher",
                "email": "bob@example.com",
                "password": "StrongPassword123",
            },
        )
        self.assertEqual(status_code, 201)
        status_code, _, _ = self._request(
            bob_client,
            "POST",
            "/auth/login",
            {"email": "bob@example.com", "password": "StrongPassword123"},
        )
        self.assertEqual(status_code, 200)
        bob_csrf_cookie = self._cookie_value(bob_jar, "documind_csrf")

        status_code, body, _ = self._request(
            bob_client,
            "POST",
            f"/_test/protected/{alice_id}",
            headers={"X-CSRF-Token": bob_csrf_cookie or ""},
        )
        self.assertEqual(status_code, 403)
        self.assertEqual(body["error_code"], "FORBIDDEN")

        # 10. Logout without CSRF fails (403); logout with CSRF invalidates session in SQLite.
        status_code, body, _ = self._request(alice_client, "POST", "/auth/logout")
        self.assertEqual(status_code, 403)
        self.assertEqual(body["error_code"], "CSRF_VALIDATION_FAILED")

        status_code, body, _ = self._request(
            alice_client,
            "POST",
            "/auth/logout",
            headers={"X-CSRF-Token": alice_csrf_cookie or ""},
        )
        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])

        # 11. Replaying Alice's old session cookie after logout fails with 401.
        status_code, body, _ = self._request(
            alice_client,
            "GET",
            "/auth/me",
            headers={"Cookie": f"documind_session={alice_session_cookie}"},
        )
        self.assertEqual(status_code, 401)
        self.assertEqual(body["error_code"], "UNAUTHORIZED")


if __name__ == "__main__":
    unittest.main()
