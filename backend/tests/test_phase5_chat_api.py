"""End-to-end and exception-mapping API tests for Phase 5 Conversations, Q&A, and Citations."""

import http.cookiejar
import json
import math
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

from fastapi.testclient import TestClient
import pymupdf
import sqlite_vec
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_application
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services.auth_service import AuthService
from app.services.chat_service import ChatService, get_chat_service
from app.services.embedding_service import EmbeddingError
from app.services.llm_provider import LLMGenerationError, LLMUnavailableError
from app.services.retrieval_service import RetrievalError
from app.services.vector_store import ensure_vec_chunks_schema

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _make_text_pdf_bytes(pages_text: list[str]) -> bytes:
    doc = pymupdf.open()
    try:
        for page_text in pages_text:
            page = doc.new_page()
            if page_text:
                page.insert_text((72, 72), page_text)
        return doc.tobytes()
    finally:
        doc.close()


def _encode_multipart_file(
    field_name: str, filename: str, content: bytes, content_type: str
) -> tuple[bytes, str]:
    boundary = f"----DocuMindBoundary{uuid.uuid4().hex}"
    parts = [
        f"--{boundary}\r\n".encode("utf-8"),
        (
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8"),
        content,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class ConversationChatHTTPIntegrationTests(unittest.TestCase):
    """End-to-end HTTP tests over live Uvicorn with cookie auth, CSRF, SQLite, and MockLLM."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp_dir.name) / "test_phase5_api.db"
        cls.storage_path = Path(cls.tmp_dir.name) / "storage"
        cls.storage_path.mkdir(parents=True, exist_ok=True)
        cls.db_url = f"sqlite:///{cls.db_path.as_posix()}"

        env = os.environ.copy()
        env["DATABASE_URL"] = cls.db_url
        env["STORAGE_PATH"] = str(cls.storage_path)
        env["MAX_UPLOAD_SIZE_MB"] = "2"
        env["APP_ENV"] = "development"
        env["MODEL_PROVIDER"] = "mock"
        env["RAG_SIMILARITY_THRESHOLD"] = "0.5"
        env["PYTHONPATH"] = str(BACKEND_DIR)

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

        cls.runner_script = Path(cls.tmp_dir.name) / "run_chat_api_test_server.py"
        cls.runner_script.write_text(
            "\n".join(
                [
                    "import math",
                    "import uvicorn",
                    "from app.services import document_worker",
                    "from app.services.retrieval_service import retrieval_service",
                    "from app.main import app",
                    "",
                    "class _SemanticTopicTestEmbedder:",
                    "    model_name = 'test-topic-384'",
                    "    dimensions = 384",
                    "    def _vec(self, text: str):",
                    "        lower = text.lower()",
                    "        vec = [0.0] * 384",
                    "        if any(tok in lower for tok in ('revenue', 'margin', 'q4')):",
                    "            vec[0] = 1.0",
                    "        elif any(tok in lower for tok in ('budget', 'roadmap', 'milestone')):",
                    "            vec[1] = 1.0",
                    "        elif any(tok in lower for tok in ('astronomy', 'galaxy', 'unrelated')):",
                    "            vec[2] = 1.0",
                    "        else:",
                    "            vec[3] = 1.0",
                    "        norm = math.sqrt(sum(v * v for v in vec))",
                    "        return [v / norm for v in vec]",
                    "    def embed_texts(self, texts, batch_size=None):",
                    "        return [self._vec(t) for t in texts]",
                    "    def embed_query(self, text):",
                    "        return self._vec(text)",
                    "",
                    "_embedder = _SemanticTopicTestEmbedder()",
                    "document_worker.embedding_provider = _embedder",
                    "retrieval_service._embedder = _embedder",
                    "",
                    "if __name__ == '__main__':",
                    f"    uvicorn.run(app, host='127.0.0.1', port={cls.port}, log_level='warning')",
                ]
            ),
            encoding="utf-8",
        )

        cls.server_proc = subprocess.Popen(
            [sys.executable, "-u", str(cls.runner_script)],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.time() + 30.0
        while time.time() < deadline:
            if cls.server_proc.poll() is not None:
                output = cls.server_proc.stdout.read() if cls.server_proc.stdout else ""
                raise RuntimeError(f"Test server exited early:\n{output}")
            try:
                with urllib.request.urlopen(f"{cls.base_url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.25)
        else:
            cls.server_proc.terminate()
            output, _ = cls.server_proc.communicate(timeout=5)
            raise RuntimeError(f"Timed out waiting for Phase 5 API test server:\n{output}")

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
            if cls.server_proc.stdout is not None:
                cls.server_proc.stdout.close()
        for _ in range(15):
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
        *,
        json_body: dict | None = None,
        raw_body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict, dict[str, str]]:
        body = raw_body
        req_headers = dict(headers or {})
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")

        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers=req_headers,
            method=method,
        )
        try:
            with opener.open(req, timeout=8) as resp:
                return (
                    resp.status,
                    json.loads(resp.read().decode("utf-8")),
                    {k.lower(): v for k, v in resp.headers.items()},
                )
        except urllib.error.HTTPError as err:
            return (
                err.code,
                json.loads(err.read().decode("utf-8")),
                {k.lower(): v for k, v in err.headers.items()},
            )

    @staticmethod
    def _cookie_value(jar: http.cookiejar.CookieJar, name: str) -> str:
        for cookie in jar:
            if cookie.name == name:
                return cookie.value
        return ""

    def _register_and_login(self, full_name: str, email: str, password: str):
        client, jar = self._new_client()
        s, body, _ = self._request(
            client,
            "POST",
            "/auth/register",
            json_body={"full_name": full_name, "email": email, "password": password},
        )
        self.assertEqual(s, 201, body)

        s, body, _ = self._request(
            client,
            "POST",
            "/auth/login",
            json_body={"email": email, "password": password},
        )
        self.assertEqual(s, 200, body)
        csrf = self._cookie_value(jar, "documind_csrf")
        self.assertTrue(csrf)
        return client, csrf

    def _upload_and_wait(
        self,
        client,
        csrf: str,
        filename: str,
        pages: list[str],
    ) -> str:
        pdf_bytes = _make_text_pdf_bytes(pages)
        body, ctype = _encode_multipart_file("file", filename, pdf_bytes, "application/pdf")
        s, resp, _ = self._request(
            client,
            "POST",
            "/documents/upload",
            raw_body=body,
            headers={"Content-Type": ctype, "X-CSRF-Token": csrf},
        )
        self.assertEqual(s, 202, resp)
        doc_id = resp["data"]["document_id"]

        deadline = time.time() + 10.0
        while time.time() < deadline:
            st, st_body, _ = self._request(client, "GET", f"/documents/{doc_id}/status")
            self.assertEqual(st, 200, st_body)
            proc_status = st_body["data"]["processing_status"]
            if proc_status == "COMPLETED":
                return doc_id
            self.assertNotEqual(proc_status, "FAILED", st_body)
            time.sleep(0.1)
        self.fail(f"Document {doc_id} did not reach COMPLETED within timeout")

    def test_full_conversation_qa_citations_patch_isolation_and_source_deleted(self) -> None:
        anon_client, _ = self._new_client()
        alice, alice_csrf = self._register_and_login(
            "Alice Researcher",
            f"alice.{uuid.uuid4().hex[:8]}@example.com",
            "StrongPassword123",
        )
        bob, bob_csrf = self._register_and_login(
            "Bob Outsider",
            f"bob.{uuid.uuid4().hex[:8]}@example.com",
            "StrongPassword123",
        )

        # 1. Auth & CSRF gates
        s, _, _ = self._request(anon_client, "GET", "/conversations")
        self.assertEqual(s, 401)

        s, csrf_err, _ = self._request(
            alice,
            "POST",
            "/conversations",
            json_body={"title": "No CSRF"},
        )
        self.assertEqual(s, 403)
        self.assertEqual(csrf_err["error_code"], "CSRF_VALIDATION_FAILED")

        # 2. Upload two Alice PDFs (revenue + budget)
        doc_rev_id = self._upload_and_wait(
            alice,
            alice_csrf,
            "q4_financials.pdf",
            ["Q4 gross margin reached 62.4 percent across core revenue segments."],
        )
        doc_budget_id = self._upload_and_wait(
            alice,
            alice_csrf,
            "budget_plan.pdf",
            ["Engineering roadmap milestone targets Q2 release within approved budget."],
        )

        # 3. Create conversations + pagination
        s, c1, _ = self._request(
            alice,
            "POST",
            "/conversations",
            json_body={"title": "  Q4 Margin Analysis  ", "document_ids": [doc_rev_id]},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 201, c1)
        conv_id = c1["data"]["id"]
        self.assertEqual(c1["data"]["title"], "Q4 Margin Analysis")
        self.assertEqual(c1["data"]["document_ids"], [doc_rev_id])

        s, c2, _ = self._request(
            alice,
            "POST",
            "/conversations",
            json_body={"title": "Second Thread"},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 201, c2)
        conv2_id = c2["data"]["id"]

        s, list_p1, _ = self._request(alice, "GET", "/conversations?page=1&page_size=1")
        self.assertEqual(s, 200, list_p1)
        self.assertEqual(len(list_p1["data"]["items"]), 1)
        self.assertEqual(list_p1["data"]["total"], 2)
        self.assertEqual(list_p1["data"]["total_pages"], 2)

        # 4. Lightweight GET /conversations/{id} returns metadata + attached_documents, no messages field
        s, detail, _ = self._request(alice, "GET", f"/conversations/{conv_id}")
        self.assertEqual(s, 200, detail)
        self.assertNotIn("messages", detail["data"])
        self.assertEqual(detail["data"]["document_ids"], [doc_rev_id])
        self.assertEqual(detail["data"]["attached_documents"][0]["original_name"], "q4_financials.pdf")
        self.assertNotIn("storage_path", detail["data"]["attached_documents"][0])

        # 5. Ask grounded question (returns 201 + VERIFIED citation)
        s, ask_ok, _ = self._request(
            alice,
            "POST",
            f"/conversations/{conv_id}/messages",
            json_body={"question": "What happened to Q4 gross margin and revenue?"},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 201, ask_ok)
        self.assertFalse(ask_ok["data"]["insufficient_evidence"])
        self.assertEqual(ask_ok["data"]["conversation_id"], conv_id)
        self.assertTrue(ask_ok["data"]["user_message_id"])
        self.assertEqual(len(ask_ok["data"]["citations"]), 1)
        cit = ask_ok["data"]["citations"][0]
        self.assertEqual(cit["verification_status"], "VERIFIED")
        self.assertEqual(cit["document_id"], doc_rev_id)
        self.assertEqual(cit["document_name"], "q4_financials.pdf")
        self.assertEqual(cit["page_number"], 1)
        self.assertTrue(cit["source_available"])
        self.assertIn("62.4 percent", cit["quoted_text"])
        assistant_msg_id = ask_ok["data"]["message_id"]
        citation_id = cit["citation_id"]

        # 6. Ask unrelated question -> insufficient_evidence: true, citations: []
        s, ask_insuff, _ = self._request(
            alice,
            "POST",
            f"/conversations/{conv_id}/messages",
            json_body={"question": "Tell me an unrelated astronomy galaxy fact."},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 201, ask_insuff)
        self.assertTrue(ask_insuff["data"]["insufficient_evidence"])
        self.assertEqual(ask_insuff["data"]["citations"], [])
        self.assertIsNone(ask_insuff["data"]["model_name"])

        # 7. Validation errors on blank question (422) and empty PATCH {} (422)
        s, q_err, _ = self._request(
            alice,
            "POST",
            f"/conversations/{conv_id}/messages",
            json_body={"question": "   "},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 422, q_err)
        self.assertEqual(q_err["error_code"], "VALIDATION_ERROR")

        s, patch_empty_err, _ = self._request(
            alice,
            "PATCH",
            f"/conversations/{conv_id}",
            json_body={},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 422, patch_empty_err)
        self.assertEqual(patch_empty_err["error_code"], "VALIDATION_ERROR")

        # 8. Paginated messages, single message, message citations, and single citation endpoints
        s, msgs_p1, _ = self._request(
            alice, "GET", f"/conversations/{conv_id}/messages?page=1&page_size=2"
        )
        self.assertEqual(s, 200, msgs_p1)
        self.assertEqual(msgs_p1["data"]["total"], 4)
        self.assertEqual(msgs_p1["data"]["total_pages"], 2)
        self.assertEqual(len(msgs_p1["data"]["items"]), 2)

        s, msg_detail, _ = self._request(alice, "GET", f"/messages/{assistant_msg_id}")
        self.assertEqual(s, 200, msg_detail)
        self.assertEqual(msg_detail["data"]["message_id"], assistant_msg_id)
        self.assertEqual(len(msg_detail["data"]["citations"]), 1)

        s, msg_cits, _ = self._request(alice, "GET", f"/messages/{assistant_msg_id}/citations")
        self.assertEqual(s, 200, msg_cits)
        self.assertEqual(msg_cits["data"]["message_id"], assistant_msg_id)
        self.assertEqual(msg_cits["data"]["citations"][0]["citation_id"], citation_id)

        s, single_cit, _ = self._request(alice, "GET", f"/citations/{citation_id}")
        self.assertEqual(s, 200, single_cit)
        self.assertEqual(single_cit["data"]["verification_status"], "VERIFIED")

        # 9. Cross-user isolation checks (Bob gets 403/404 on Alice's resources)
        for method, path, body_payload in [
            ("GET", f"/conversations/{conv_id}", None),
            ("PATCH", f"/conversations/{conv_id}", {"title": "Hijacked"}),
            ("DELETE", f"/conversations/{conv_id}", None),
            ("POST", f"/conversations/{conv_id}/documents", {"document_ids": [doc_budget_id]}),
            ("DELETE", f"/conversations/{conv_id}/documents/{doc_rev_id}", None),
            ("GET", f"/conversations/{conv_id}/messages", None),
            ("POST", f"/conversations/{conv_id}/messages", {"question": "What margin?"}),
            ("GET", f"/messages/{assistant_msg_id}", None),
            ("GET", f"/messages/{assistant_msg_id}/citations", None),
            ("GET", f"/citations/{citation_id}", None),
        ]:
            st_bob, err_bob, _ = self._request(
                bob,
                method,
                path,
                json_body=body_payload,
                headers={"X-CSRF-Token": bob_csrf},
            )
            self.assertEqual(st_bob, 403, f"Expected 403 for Bob {method} {path}, got {st_bob}: {err_bob}")

        # Bob cannot create a conversation referencing Alice's document
        s, bob_conv_err, _ = self._request(
            bob,
            "POST",
            "/conversations",
            json_body={"title": "Bob Stealing Doc", "document_ids": [doc_rev_id]},
            headers={"X-CSRF-Token": bob_csrf},
        )
        self.assertEqual(s, 403, bob_conv_err)

        # 10. PATCH semantics: title-only leaves document_ids untouched; document_ids replaces; [] detaches all
        s, patch_title, _ = self._request(
            alice,
            "PATCH",
            f"/conversations/{conv_id}",
            json_body={"title": "Renamed Margin Thread"},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200, patch_title)
        self.assertEqual(patch_title["data"]["title"], "Renamed Margin Thread")
        self.assertEqual(patch_title["data"]["document_ids"], [doc_rev_id])

        s, patch_docs, _ = self._request(
            alice,
            "PATCH",
            f"/conversations/{conv_id}",
            json_body={"document_ids": [doc_budget_id]},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200, patch_docs)
        self.assertEqual(patch_docs["data"]["title"], "Renamed Margin Thread")
        self.assertEqual(patch_docs["data"]["document_ids"], [doc_budget_id])

        # Incremental attach & detach
        s, attach_res, _ = self._request(
            alice,
            "POST",
            f"/conversations/{conv_id}/documents",
            json_body={"document_ids": [doc_rev_id]},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200, attach_res)
        self.assertEqual(set(attach_res["data"]["document_ids"]), {doc_budget_id, doc_rev_id})

        s, detach_res, _ = self._request(
            alice,
            "DELETE",
            f"/conversations/{conv_id}/documents/{doc_budget_id}",
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200, detach_res)
        self.assertEqual(detach_res["data"]["document_ids"], [doc_rev_id])

        # Detaching an unattached document returns 404
        s, detach_missing, _ = self._request(
            alice,
            "DELETE",
            f"/conversations/{conv_id}/documents/{doc_budget_id}",
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 404, detach_missing)

        # Empty document_ids list in PATCH detaches all documents
        s, patch_clear, _ = self._request(
            alice,
            "PATCH",
            f"/conversations/{conv_id}",
            json_body={"document_ids": []},
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200, patch_clear)
        self.assertEqual(patch_clear["data"]["document_ids"], [])
        self.assertEqual(patch_clear["data"]["attached_documents"], [])

        # 11. Deleted source document triggers SOURCE_DELETED redaction in citations & messages
        s, del_doc, _ = self._request(
            alice,
            "DELETE",
            f"/documents/{doc_rev_id}",
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200, del_doc)

        s, cit_after_del, _ = self._request(alice, "GET", f"/citations/{citation_id}")
        self.assertEqual(s, 200, cit_after_del)
        self.assertEqual(cit_after_del["data"]["verification_status"], "SOURCE_DELETED")
        self.assertFalse(cit_after_del["data"]["source_available"])
        self.assertIsNone(cit_after_del["data"]["document_id"])
        self.assertIsNone(cit_after_del["data"]["chunk_id"])
        self.assertIsNone(cit_after_del["data"]["quoted_text"])
        self.assertEqual(cit_after_del["data"]["document_name"], "q4_financials.pdf")
        self.assertEqual(cit_after_del["data"]["page_number"], 1)

        s, msg_cits_after_del, _ = self._request(
            alice, "GET", f"/messages/{assistant_msg_id}/citations"
        )
        self.assertEqual(s, 200, msg_cits_after_del)
        self.assertIsNone(msg_cits_after_del["data"]["citations"][0]["quoted_text"])
        self.assertEqual(
            msg_cits_after_del["data"]["citations"][0]["verification_status"],
            "SOURCE_DELETED",
        )

        # 12. Delete conversation cleanly
        s, del_conv, _ = self._request(
            alice,
            "DELETE",
            f"/conversations/{conv2_id}",
            headers={"X-CSRF-Token": alice_csrf},
        )
        self.assertEqual(s, 200, del_conv)
        s, get_deleted_conv, _ = self._request(alice, "GET", f"/conversations/{conv2_id}")
        self.assertEqual(s, 404, get_deleted_conv)


class ConversationAPIErrorMappingTests(unittest.TestCase):
    """Tests consistent HTTP error mapping without leaking internal details or stack traces."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._cleanup_tmp_dir)
        self.db_path = Path(self.tmp_dir.name) / "error_mapping.db"
        self.engine = create_engine(
            f"sqlite:///{self.db_path.as_posix()}",
            connect_args={"check_same_thread": False},
        )
        self.addCleanup(self.engine.dispose)

        @event.listens_for(self.engine, "connect")
        def _pragmas(dbapi_connection, _record):
            dbapi_connection.enable_load_extension(True)
            sqlite_vec.load(dbapi_connection)
            dbapi_connection.enable_load_extension(False)
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

        Base.metadata.create_all(bind=self.engine)
        with self.engine.begin() as conn:
            ensure_vec_chunks_schema(conn, settings.embedding_dimensions)
        self.SessionLocal = sessionmaker(bind=self.engine, autocommit=False, autoflush=False)

        with self.SessionLocal() as db:
            self.user = AuthService.register_user(
                db,
                RegisterRequest(
                    full_name="Error Mapping User",
                    email="err.mapping@example.com",
                    password="StrongPassword123",
                ),
            )
            _, raw_token, csrf_token = AuthService.login_user(
                db,
                LoginRequest(
                    email="err.mapping@example.com",
                    password="StrongPassword123",
                ),
            )
            self.session_token = raw_token
            self.csrf_token = csrf_token

        self.test_app = create_application()

        def _override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        self.test_app.dependency_overrides[get_db] = _override_get_db
        self.addCleanup(self.test_app.dependency_overrides.clear)
        self.client = TestClient(self.test_app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.client.cookies.set(settings.session_cookie_name, self.session_token)
        self.client.cookies.set(settings.csrf_cookie_name, self.csrf_token)

    def _cleanup_tmp_dir(self) -> None:
        for _ in range(15):
            try:
                self.tmp_dir.cleanup()
                break
            except PermissionError:
                time.sleep(0.1)

    def tearDown(self) -> None:
        pass

    def test_service_exceptions_map_cleanly_without_internal_leaks(self) -> None:
        class _RaisingService(ChatService):
            def __init__(self, exc: Exception) -> None:
                super().__init__()
                self._exc = exc

            def ask_question(self, db, *, conversation_id, current_user, question):
                raise self._exc

        scenarios = [
            (
                LLMUnavailableError("Local Ollama runtime is not reachable."),
                503,
                "MODEL_UNAVAILABLE",
            ),
            (
                LLMGenerationError("Model returned an error status."),
                502,
                "LLM_GENERATION_FAILED",
            ),
            (
                EmbeddingError("Embedding model could not be loaded."),
                503,
                "EMBEDDING_UNAVAILABLE",
            ),
            (
                RetrievalError("Document retrieval is temporarily unavailable"),
                503,
                "RETRIEVAL_UNAVAILABLE",
            ),
            (
                RuntimeError(r"Secret internal trace C:\app\internal\secret_key"),
                500,
                "INTERNAL_ERROR",
            ),
        ]

        for exc, expected_status, expected_code in scenarios:
            self.test_app.dependency_overrides[get_chat_service] = lambda e=exc: _RaisingService(e)
            resp = self.client.post(
                "/api/v1/conversations/conv-123/messages",
                json={"question": "Does it map cleanly?"},
                headers={"X-CSRF-Token": self.csrf_token},
            )
            self.assertEqual(resp.status_code, expected_status, resp.text)
            payload = resp.json()
            self.assertFalse(payload["success"])
            self.assertEqual(payload["error_code"], expected_code)
            self.assertNotIn("secret_key", json.dumps(payload))
            self.assertNotIn("Traceback", json.dumps(payload))
            self.assertNotIn(r"C:\Users", json.dumps(payload))


if __name__ == "__main__":
    unittest.main()
