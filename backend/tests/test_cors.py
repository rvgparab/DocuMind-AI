"""End-to-end CORS preflight, credentialed request, and origin security tests."""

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

from app.core.config import Settings

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class CORSSettingsAndPreflightTests(unittest.TestCase):
    """Verifies local dev CORS origins, preflight headers, and production origin restrictions."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp_dir.name) / "test_cors.db"
        cls.db_url = f"sqlite:///{cls.db_path.as_posix()}"

        env = os.environ.copy()
        env["DATABASE_URL"] = cls.db_url
        env["APP_ENV"] = "development"
        env["PYTHONPATH"] = str(BACKEND_DIR)
        # Ensure we test the actual project defaults / .env value, not an inherited override.
        env.pop("CORS_ORIGINS", None)

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}/api/v1"
        cls.server_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(cls.port),
                "--log-level",
                "warning",
            ],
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
                raise RuntimeError(f"CORS test server exited early:\n{output}")
            try:
                with urllib.request.urlopen(f"{cls.base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            cls.server_proc.terminate()
            raise RuntimeError("Timed out waiting for CORS test server")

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

    @staticmethod
    def _send_raw(
        url: str,
        *,
        method: str,
        headers: dict[str, str],
        payload: dict | None = None,
    ) -> tuple[int, str, dict[str, str]]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8"), {
                    k.lower(): v for k, v in resp.headers.items()
                }
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8"), {
                k.lower(): v for k, v in err.headers.items()
            }

    def test_preflight_from_5174_and_all_local_dev_origins(self) -> None:
        allowed_origins = (
            "http://localhost:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5173",
            "http://127.0.0.1:5174",
        )
        for origin in allowed_origins:
            status_code, _body, headers = self._send_raw(
                f"{self.base_url}/auth/register",
                method="OPTIONS",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type, X-CSRF-Token",
                },
            )
            self.assertEqual(status_code, 200, f"Preflight failed for {origin}")
            self.assertEqual(headers.get("access-control-allow-origin"), origin)
            self.assertEqual(headers.get("access-control-allow-credentials"), "true")

            allow_methods = {
                m.strip().upper()
                for m in headers.get("access-control-allow-methods", "").split(",")
                if m.strip()
            }
            for method_name in ("OPTIONS", "POST", "GET", "PATCH", "PUT", "DELETE"):
                self.assertIn(method_name, allow_methods)

            allow_headers = {
                h.strip().lower()
                for h in headers.get("access-control-allow-headers", "").split(",")
                if h.strip()
            }
            self.assertIn("content-type", allow_headers)
            self.assertIn("x-csrf-token", allow_headers)

    def test_register_and_login_from_5174_succeeds_with_cors_and_cookies(self) -> None:
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        register_payload = json.dumps(
            {
                "full_name": "CORS Tester",
                "email": "cors5174@example.com",
                "password": "StrongPassword123",
            }
        ).encode("utf-8")
        reg_req = urllib.request.Request(
            f"{self.base_url}/auth/register",
            data=register_payload,
            headers={
                "Origin": "http://localhost:5174",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with opener.open(reg_req, timeout=5) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            body = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 201)
            self.assertTrue(body["success"])
            self.assertEqual(headers.get("access-control-allow-origin"), "http://localhost:5174")
            self.assertEqual(headers.get("access-control-allow-credentials"), "true")

        login_payload = json.dumps(
            {
                "email": "cors5174@example.com",
                "password": "StrongPassword123",
            }
        ).encode("utf-8")
        login_req = urllib.request.Request(
            f"{self.base_url}/auth/login",
            data=login_payload,
            headers={
                "Origin": "http://localhost:5174",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with opener.open(login_req, timeout=5) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            self.assertEqual(resp.status, 200)
            self.assertEqual(headers.get("access-control-allow-origin"), "http://localhost:5174")
            self.assertEqual(headers.get("access-control-allow-credentials"), "true")

        cookies_by_name = {c.name: c.value for c in jar}
        self.assertIn("documind_session", cookies_by_name)
        self.assertIn("documind_csrf", cookies_by_name)

        # Credentialed state-changing request from localhost:5174 still requires CSRF and succeeds with it.
        logout_req = urllib.request.Request(
            f"{self.base_url}/auth/logout",
            data=b"",
            headers={
                "Origin": "http://localhost:5174",
                "X-CSRF-Token": cookies_by_name["documind_csrf"],
            },
            method="POST",
        )
        with opener.open(logout_req, timeout=5) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            self.assertEqual(resp.status, 200)
            self.assertEqual(headers.get("access-control-allow-origin"), "http://localhost:5174")
            self.assertEqual(headers.get("access-control-allow-credentials"), "true")

    def test_disallowed_origins_do_not_receive_cors_permission(self) -> None:
        for bad_origin in (
            "https://evil.example.com",
            "http://localhost:3000",
            "http://localhost:5175",
        ):
            status_code, _body, preflight_headers = self._send_raw(
                f"{self.base_url}/auth/register",
                method="OPTIONS",
                headers={
                    "Origin": bad_origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type, X-CSRF-Token",
                },
            )
            self.assertEqual(status_code, 400)
            self.assertIsNone(preflight_headers.get("access-control-allow-origin"))

            get_status, _get_body, get_headers = self._send_raw(
                f"{self.base_url}/health",
                method="GET",
                headers={"Origin": bad_origin},
            )
            self.assertEqual(get_status, 200)
            self.assertIsNone(get_headers.get("access-control-allow-origin"))

    def test_settings_rejects_wildcard_origin_and_supports_explicit_production_origin(self) -> None:
        with self.assertRaises(ValueError):
            _ = Settings(cors_origins="*").cors_origins_list

        with self.assertRaises(ValueError):
            _ = Settings(cors_origins="https://app.documind.example, *").cors_origins_list

        prod_settings = Settings(
            app_env="production",
            cors_origins="https://app.documind.example/, https://admin.documind.example",
        )
        self.assertEqual(
            prod_settings.cors_origins_list,
            ["https://app.documind.example", "https://admin.documind.example"],
        )
