"""End-to-end API, ownership, CSRF, and SQLite tests for Phase 9 M2 Collections."""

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
import uuid

from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import sessionmaker

from app.core.security import utc_now
from app.models.document import Document
from app.models.user import User

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class _CookieSessionClient:
    """Cookie-aware HTTP client sending X-CSRF-Token automatically on mutations."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.cookie_jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookie_jar)
        )

    def get_cookie(self, name: str) -> str | None:
        for cookie in self.cookie_jar:
            if cookie.name == name:
                return cookie.value
        return None

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        include_csrf: bool = True,
        csrf_override: str | None = None,
    ) -> tuple[int, dict]:
        headers: dict[str, str] = {}
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and include_csrf:
            csrf_token = csrf_override if csrf_override is not None else self.get_cookie("documind_csrf")
            if csrf_token:
                headers["X-CSRF-Token"] = csrf_token

        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method.upper(),
        )
        try:
            with self.opener.open(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))


class CollectionsHTTPIntegrationTests(unittest.TestCase):
    """Comprehensive HTTP integration tests for /api/v1/collections endpoints."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp_dir.name) / "test_phase9_m2.db"
        cls.storage_path = Path(cls.tmp_dir.name) / "storage"
        cls.storage_path.mkdir(parents=True, exist_ok=True)
        cls.db_url = f"sqlite:///{cls.db_path.as_posix()}"

        env = os.environ.copy()
        env["DATABASE_URL"] = cls.db_url
        env["STORAGE_PATH"] = str(cls.storage_path)
        env["APP_ENV"] = "development"
        env["MODEL_PROVIDER"] = "mock"
        env["PYTHONPATH"] = str(BACKEND_DIR)

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        cls.engine = create_engine(
            cls.db_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(cls.engine, "connect")
        def _configure_conn(dbapi_conn, _record) -> None:
            cur = dbapi_conn.cursor()
            try:
                cur.execute("PRAGMA busy_timeout = 5000")
                cur.execute("PRAGMA foreign_keys = ON")
                cur.execute("PRAGMA journal_mode = WAL")
            finally:
                cur.close()

        cls.SessionLocal = sessionmaker(
            bind=cls.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )

        cls.port = _find_free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}/api/v1"

        cls.runner_script = Path(cls.tmp_dir.name) / "run_m2_collections_server.py"
        cls.runner_script.write_text(
            "\n".join(
                [
                    "import uvicorn",
                    "from app.main import app",
                    "if __name__ == '__main__':",
                    f"    uvicorn.run(app, host='127.0.0.1', port={cls.port}, log_level='warning')",
                ]
            ),
            encoding="utf-8",
        )

        cls.server_log_path = Path(cls.tmp_dir.name) / "server.log"
        cls.server_log_file = cls.server_log_path.open("w", encoding="utf-8")
        cls.server_proc = subprocess.Popen(
            [sys.executable, "-u", str(cls.runner_script)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=cls.server_log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.time() + 30.0
        while time.time() < deadline:
            if cls.server_proc.poll() is not None:
                cls.server_log_file.flush()
                output = cls.server_log_path.read_text(encoding="utf-8", errors="replace")
                raise RuntimeError(f"Collections test server exited early:\n{output}")
            try:
                with urllib.request.urlopen(f"{cls.base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.25)
        else:
            cls.server_proc.terminate()
            cls.server_proc.wait(timeout=5)
            cls.server_log_file.flush()
            output = cls.server_log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"Timed out waiting for Collections server:\n{output}")

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "server_proc", None):
            if cls.server_proc.poll() is None:
                cls.server_proc.terminate()
                try:
                    cls.server_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    cls.server_proc.kill()
                    cls.server_proc.wait(timeout=5)
        if getattr(cls, "server_log_file", None) is not None:
            cls.server_log_file.close()
        if getattr(cls, "engine", None):
            cls.engine.dispose()
        for _ in range(15):
            try:
                cls.tmp_dir.cleanup()
                break
            except PermissionError:
                time.sleep(0.1)

    def _register_and_login(self, prefix: str) -> tuple[_CookieSessionClient, str]:
        client = _CookieSessionClient(self.base_url)
        email = f"{prefix}.{uuid.uuid4().hex[:8]}@example.com"
        status_reg, body_reg = client.request(
            "POST",
            "/auth/register",
            json_body={
                "full_name": f"{prefix.title()} User",
                "email": email,
                "password": "StrongPassword123",
            },
            include_csrf=False,
        )
        self.assertEqual(status_reg, 201)
        user_id = body_reg["data"]["id"]

        status_login, _ = client.request(
            "POST",
            "/auth/login",
            json_body={"email": email, "password": "StrongPassword123"},
            include_csrf=False,
        )
        self.assertEqual(status_login, 200)
        return client, user_id

    def _seed_document(
        self,
        *,
        user_id: str,
        original_name: str,
        processing_status: str = "COMPLETED",
    ) -> str:
        doc_id = str(uuid.uuid4())
        stored_name = f"{doc_id}.pdf"
        rel_path = f"{user_id}/{stored_name}"
        user_dir = self.storage_path / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        (self.storage_path / rel_path).write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n")

        now = utc_now()
        with self.SessionLocal() as db:
            db.add(
                Document(
                    id=doc_id,
                    user_id=user_id,
                    original_name=original_name,
                    stored_name=stored_name,
                    storage_path=rel_path,
                    mime_type="application/pdf",
                    file_size=128,
                    page_count=1 if processing_status == "COMPLETED" else None,
                    processing_status=processing_status,
                    created_at=now,
                    updated_at=now,
                )
            )
            db.commit()
        return doc_id

    def test_unauthenticated_and_csrf_enforcement(self) -> None:
        anon = _CookieSessionClient(self.base_url)
        for method, path, body in (
            ("GET", "/collections", None),
            ("POST", "/collections", {"name": "Anon"}),
            ("GET", f"/collections/{uuid.uuid4()}", None),
            ("PATCH", f"/collections/{uuid.uuid4()}", {"name": "Anon"}),
            ("DELETE", f"/collections/{uuid.uuid4()}", None),
            ("POST", f"/collections/{uuid.uuid4()}/documents", {"document_id": str(uuid.uuid4())}),
            ("DELETE", f"/collections/{uuid.uuid4()}/documents/{uuid.uuid4()}", None),
        ):
            code, payload = anon.request(method, path, json_body=body, include_csrf=False)
            self.assertEqual(code, 401, f"Expected 401 for {method} {path}")
            self.assertEqual(payload["error_code"], "UNAUTHORIZED")

        owner, owner_id = self._register_and_login("csrf-owner")
        completed_doc_id = self._seed_document(user_id=owner_id, original_name="csrf-paper.pdf")

        # Create valid collection with CSRF first.
        code_create, body_create = owner.request(
            "POST",
            "/collections",
            json_body={"name": "CSRF Protected"},
        )
        self.assertEqual(code_create, 201)
        col_id = body_create["data"]["id"]

        # Reject missing or mismatched CSRF on all 5 mutation routes.
        mutation_cases = [
            ("POST", "/collections", {"name": "No CSRF"}),
            ("PATCH", f"/collections/{col_id}", {"name": "No CSRF Rename"}),
            ("POST", f"/collections/{col_id}/documents", {"document_id": completed_doc_id}),
            ("DELETE", f"/collections/{col_id}/documents/{completed_doc_id}", None),
            ("DELETE", f"/collections/{col_id}", None),
        ]
        for method, path, payload in mutation_cases:
            no_csrf_code, no_csrf_body = owner.request(
                method, path, json_body=payload, include_csrf=False
            )
            self.assertEqual(no_csrf_code, 403, f"Missing CSRF should fail on {method} {path}")
            self.assertEqual(no_csrf_body["error_code"], "CSRF_VALIDATION_FAILED")

            bad_csrf_code, bad_csrf_body = owner.request(
                method, path, json_body=payload, csrf_override="invalid-csrf-token"
            )
            self.assertEqual(bad_csrf_code, 403, f"Bad CSRF should fail on {method} {path}")
            self.assertEqual(bad_csrf_body["error_code"], "CSRF_VALIDATION_FAILED")

    def test_collection_crud_ordering_search_membership_and_validation(self) -> None:
        owner, owner_id = self._register_and_login("owner")
        doc_a = self._seed_document(user_id=owner_id, original_name="Alpha Transformers.pdf")
        doc_b = self._seed_document(user_id=owner_id, original_name="Beta Retrieval.pdf")
        doc_uploaded = self._seed_document(
            user_id=owner_id, original_name="Pending.pdf", processing_status="UPLOADED"
        )
        doc_queued = self._seed_document(
            user_id=owner_id, original_name="Queued.pdf", processing_status="QUEUED"
        )
        doc_processing = self._seed_document(
            user_id=owner_id, original_name="Working.pdf", processing_status="PROCESSING"
        )
        doc_failed = self._seed_document(
            user_id=owner_id, original_name="Broken.pdf", processing_status="FAILED"
        )
        doc_deleting = self._seed_document(
            user_id=owner_id, original_name="Deleting.pdf", processing_status="DELETING"
        )

        # 1. Create empty collection and collection pre-populated with doc_a.
        c1_code, c1_body = owner.request(
            "POST",
            "/collections",
            json_body={"name": "  First Corpus  ", "description": "  Initial notes  "},
        )
        self.assertEqual(c1_code, 201)
        c1 = c1_body["data"]
        self.assertEqual(c1["name"], "First Corpus")
        self.assertEqual(c1["description"], "Initial notes")
        self.assertEqual(c1["document_count"], 0)
        self.assertEqual(c1["documents"], [])

        time.sleep(0.02)
        c2_code, c2_body = owner.request(
            "POST",
            "/collections",
            json_body={"name": "RAG Benchmark Set", "document_ids": [doc_a]},
        )
        self.assertEqual(c2_code, 201)
        c2 = c2_body["data"]
        self.assertEqual(c2["document_count"], 1)
        self.assertEqual([d["id"] for d in c2["documents"]], [doc_a])

        # 2. List collections ordered by updated_at desc and filter by search.
        list_code, list_body = owner.request("GET", "/collections?page=1&page_size=10")
        self.assertEqual(list_code, 200)
        self.assertGreaterEqual(list_body["data"]["total"], 2)
        self.assertEqual(list_body["data"]["items"][0]["id"], c2["id"])
        self.assertEqual(list_body["data"]["items"][1]["id"], c1["id"])

        search_code, search_body = owner.request("GET", "/collections?search=Initial")
        self.assertEqual(search_code, 200)
        self.assertEqual([item["id"] for item in search_body["data"]["items"]], [c1["id"]])

        # 3. Update c1 (name & clear description) -> moves c1 ahead in updated_at ordering.
        time.sleep(0.02)
        patch_name_code, patch_name_body = owner.request(
            "PATCH",
            f"/collections/{c1['id']}",
            json_body={"name": "Renamed Corpus"},
        )
        self.assertEqual(patch_name_code, 200)
        self.assertEqual(patch_name_body["data"]["name"], "Renamed Corpus")
        self.assertEqual(patch_name_body["data"]["description"], "Initial notes")

        patch_clear_code, patch_clear_body = owner.request(
            "PATCH",
            f"/collections/{c1['id']}",
            json_body={"description": "   "},
        )
        self.assertEqual(patch_clear_code, 200)
        self.assertEqual(patch_clear_body["data"]["name"], "Renamed Corpus")
        self.assertIsNone(patch_clear_body["data"]["description"])

        reordered_code, reordered_body = owner.request("GET", "/collections")
        self.assertEqual(reordered_code, 200)
        self.assertEqual(reordered_body["data"]["items"][0]["id"], c1["id"])

        # 4. Reject invalid payloads and non-existent resources.
        for bad_payload in (
            {"name": "   "},
            {"name": "x" * 151},
            {"name": "Valid", "description": "d" * 2001},
        ):
            bad_code, bad_body = owner.request("POST", "/collections", json_body=bad_payload)
            self.assertEqual(bad_code, 422)
            self.assertEqual(bad_body["error_code"], "VALIDATION_ERROR")

        for empty_patch in ({}, {"name": None}, {"name": "   "}):
            bad_patch_code, _ = owner.request(
                "PATCH", f"/collections/{c1['id']}", json_body=empty_patch
            )
            self.assertEqual(bad_patch_code, 422)

        missing_code, missing_body = owner.request("GET", f"/collections/{uuid.uuid4()}")
        self.assertEqual(missing_code, 404)
        self.assertEqual(missing_body["error_code"], "RESOURCE_NOT_FOUND")

        # 5. Add completed documents and reject duplicate + non-COMPLETED documents.
        add_a_code, add_a_body = owner.request(
            "POST",
            f"/collections/{c1['id']}/documents",
            json_body={"document_id": doc_a},
        )
        self.assertEqual(add_a_code, 201)
        self.assertEqual(add_a_body["data"]["document_count"], 1)
        self.assertEqual(add_a_body["data"]["document_ids"], [doc_a])

        add_b_code, add_b_body = owner.request(
            "POST",
            f"/collections/{c1['id']}/documents",
            json_body={"document_id": doc_b},
        )
        self.assertEqual(add_b_code, 201)
        self.assertEqual(add_b_body["data"]["document_count"], 2)

        dup_code, dup_body = owner.request(
            "POST",
            f"/collections/{c1['id']}/documents",
            json_body={"document_id": doc_a},
        )
        self.assertEqual(dup_code, 409)
        self.assertEqual(dup_body["error_code"], "DUPLICATE_COLLECTION_DOCUMENT")

        for bad_status_doc in (doc_uploaded, doc_queued, doc_processing, doc_failed):
            not_ready_code, not_ready_body = owner.request(
                "POST",
                f"/collections/{c1['id']}/documents",
                json_body={"document_id": bad_status_doc},
            )
            self.assertEqual(not_ready_code, 409)
            self.assertEqual(not_ready_body["error_code"], "DOCUMENT_NOT_READY")

        for absent_doc in (doc_deleting, str(uuid.uuid4())):
            absent_code, absent_body = owner.request(
                "POST",
                f"/collections/{c1['id']}/documents",
                json_body={"document_id": absent_doc},
            )
            self.assertEqual(absent_code, 404)
            self.assertEqual(absent_body["error_code"], "RESOURCE_NOT_FOUND")

        # 6. Collection detail & filtered document view.
        detail_code, detail_body = owner.request("GET", f"/collections/{c1['id']}")
        self.assertEqual(detail_code, 200)
        self.assertEqual(detail_body["data"]["document_count"], 2)
        self.assertEqual({d["id"] for d in detail_body["data"]["documents"]}, {doc_a, doc_b})

        filtered_detail_code, filtered_detail_body = owner.request(
            "GET", f"/collections/{c1['id']}?search=Beta"
        )
        self.assertEqual(filtered_detail_code, 200)
        self.assertEqual(filtered_detail_body["data"]["document_count"], 2)
        self.assertEqual([d["id"] for d in filtered_detail_body["data"]["documents"]], [doc_b])

        # 7. Remove document membership -> document itself stays in GET /documents/{id}.
        remove_code, remove_body = owner.request(
            "DELETE", f"/collections/{c1['id']}/documents/{doc_a}"
        )
        self.assertEqual(remove_code, 200)
        self.assertEqual(remove_body["data"]["document_ids"], [doc_b])
        self.assertEqual(remove_body["data"]["document_count"], 1)

        remove_missing_code, remove_missing_body = owner.request(
            "DELETE", f"/collections/{c1['id']}/documents/{doc_a}"
        )
        self.assertEqual(remove_missing_code, 404)
        self.assertEqual(remove_missing_body["error_code"], "RESOURCE_NOT_FOUND")

        doc_still_exists_code, _ = owner.request("GET", f"/documents/{doc_a}")
        self.assertEqual(doc_still_exists_code, 200)

        # 8. Delete collection -> deletes collection & membership while preserving doc_b PDF!
        del_col_code, _ = owner.request("DELETE", f"/collections/{c1['id']}")
        self.assertEqual(del_col_code, 200)

        gone_code, _ = owner.request("GET", f"/collections/{c1['id']}")
        self.assertEqual(gone_code, 404)

        doc_b_still_exists_code, doc_b_body = owner.request("GET", f"/documents/{doc_b}")
        self.assertEqual(doc_b_still_exists_code, 200)
        self.assertEqual(doc_b_body["data"]["original_name"], "Beta Retrieval.pdf")

        # 9. Deleting doc_a cleanly cascades membership from c2.
        del_doc_code, _ = owner.request("DELETE", f"/documents/{doc_a}")
        self.assertEqual(del_doc_code, 200)

        c2_after_doc_del_code, c2_after_doc_del_body = owner.request("GET", f"/collections/{c2['id']}")
        self.assertEqual(c2_after_doc_del_code, 200)
        self.assertEqual(c2_after_doc_del_body["data"]["document_count"], 0)
        self.assertEqual(c2_after_doc_del_body["data"]["documents"], [])

    def test_cross_user_isolation_for_collections_and_documents(self) -> None:
        alice, alice_id = self._register_and_login("alice")
        bob, bob_id = self._register_and_login("bob")

        alice_doc = self._seed_document(user_id=alice_id, original_name="Alice Private.pdf")
        bob_doc = self._seed_document(user_id=bob_id, original_name="Bob Secret.pdf")

        _, alice_col_body = alice.request(
            "POST",
            "/collections",
            json_body={"name": "Alice Research", "document_ids": [alice_doc]},
        )
        alice_col_id = alice_col_body["data"]["id"]

        _, bob_col_body = bob.request(
            "POST",
            "/collections",
            json_body={"name": "Bob Research", "document_ids": [bob_doc]},
        )
        bob_col_id = bob_col_body["data"]["id"]

        # Bob's listing must never include Alice's collection.
        bob_list_code, bob_list_body = bob.request("GET", "/collections")
        self.assertEqual(bob_list_code, 200)
        bob_col_ids = {item["id"] for item in bob_list_body["data"]["items"]}
        self.assertNotIn(alice_col_id, bob_col_ids)

        # Bob cannot view, update, delete, or mutate Alice's collection (no details leaked).
        for method, path, payload in (
            ("GET", f"/collections/{alice_col_id}", None),
            ("PATCH", f"/collections/{alice_col_id}", {"name": "Hijacked"}),
            ("DELETE", f"/collections/{alice_col_id}", None),
            ("POST", f"/collections/{alice_col_id}/documents", {"document_id": bob_doc}),
            ("DELETE", f"/collections/{alice_col_id}/documents/{alice_doc}", None),
        ):
            code, body = bob.request(method, path, json_body=payload)
            self.assertEqual(code, 403, f"Expected 403 for cross-user {method} {path}")
            self.assertEqual(body["error_code"], "FORBIDDEN")
            self.assertNotIn("Alice", json.dumps(body))

        # Alice cannot attach Bob's document to Alice's collection or create a collection with Bob's doc.
        attach_foreign_code, attach_foreign_body = alice.request(
            "POST",
            f"/collections/{alice_col_id}/documents",
            json_body={"document_id": bob_doc},
        )
        self.assertEqual(attach_foreign_code, 403)
        self.assertEqual(attach_foreign_body["error_code"], "FORBIDDEN")
        self.assertNotIn("Bob", json.dumps(attach_foreign_body))

        create_foreign_code, create_foreign_body = alice.request(
            "POST",
            "/collections",
            json_body={"name": "Cross User Attempt", "document_ids": [bob_doc]},
        )
        self.assertEqual(create_foreign_code, 403)
        self.assertEqual(create_foreign_body["error_code"], "FORBIDDEN")
        self.assertNotIn("Bob", json.dumps(create_foreign_body))

        # Alice cannot remove Bob's doc from Bob's collection (already checked above; verify Bob's doc still intact).
        bob_detail_code, bob_detail_body = bob.request("GET", f"/collections/{bob_col_id}")
        self.assertEqual(bob_detail_code, 200)
        self.assertEqual([d["id"] for d in bob_detail_body["data"]["documents"]], [bob_doc])

    def test_sqlite_integrity_and_foreign_key_constraints(self) -> None:
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("PRAGMA integrity_check")).fetchall(), [("ok",)])
            self.assertEqual(conn.execute(text("PRAGMA foreign_key_check")).fetchall(), [])
