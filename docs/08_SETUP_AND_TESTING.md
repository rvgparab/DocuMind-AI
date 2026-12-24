# DocuMind AI — Setup and Testing Guide

**Version:** 1.7

**Status:** Updated Development & Testing Guide (Phase 9 Collections, Research Reports & Motion Foundation Verified)

**Project:** DocuMind AI

---

## 1. Purpose

This document describes the development environment, installation requirements, configuration, execution and testing procedures for DocuMind AI.

The initial development environment will use Windows 11.

The application will run locally during development, with separate frontend and backend services.

All installation instructions must be verified against the selected technology versions before execution.

## 2. System Requirements

### Hardware

Current known hardware:

- Operating System: Windows 11.
- RAM: **8 GB DDR4**.
- CPU: CPU-first local execution (no dedicated GPU assumed).
- GPU: None assumed.
- Available storage: Verified sufficient for local SQLite DB, FastEmbed ONNX cache, and `qwen2.5:1.5b` (~1 GB).

Hardware information must be checked before selecting and installing local language models.

### Software

Required development tools:

- Google Antigravity IDE.
- Python (**3.13.12 verified** on Windows; 3.11+ supported; includes SQLite via standard-library `sqlite3`).
- Node.js (LTS) and npm.
- Git.
- Web browser.
- Terminal (Windows Command Prompt or PowerShell).

Note: SQLite is the permanent primary relational database and is built into Python—no external database server installation is required.

Later-phase optional tools (not required for MVP):
- Tesseract OCR (Windows installer, needed only when entering Phase 7 OCR support).

## 3. Proposed Project Structure

The intended project structure is:

```text
DocuMind/
│
├── docs/
│   ├── 01_PRD.md
│   ├── 02_DESIGN.md
│   ├── 03_ARCHITECTURE.md
│   ├── 04_DATABASE.md
│   ├── 05_API.md
│   ├── 06_AGENTS.md
│   ├── 07_IMPLEMENTATION_PLAN.md
│   └── 08_SETUP_AND_TESTING.md
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── .env.example
│
├── backend/
│   ├── app/
│   ├── data/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── storage/
│
├── .gitignore
├── README.md
└── LICENSE
```

This is the proposed structure. Note: do **not** manually pre-create files inside `frontend/` before running Vite scaffolding (`npm create vite@latest`), or Vite will prompt/refuse to overwrite a non-empty folder.

The actual structure must remain consistent with the approved architecture.

## 4. Environment Preparation

Before installing project dependencies, verify the installed tools.

Open Windows Command Prompt (or PowerShell) and execute:

```cmd
python --version
python -c "import sqlite3; print(sqlite3.sqlite_version)"
node --version
npm --version
git --version
```

Ensure Python is on a supported version (**3.13.12 verified**; 3.11+ supported). SQLite is bundled with Python's `sqlite3` module, so no external database server or `PATH` setup is needed for the relational database. If a command is not recognized, verify that the application is installed and its executable directory is added to your Windows `PATH`.

Do not install multiple versions of the same tool without a clear requirement.

## 5. Backend Setup

### 5.1 Create Python Environment

Navigate to the project root:

```cmd
cd DocuMind
```

Create a virtual environment at the root (`.venv`):

```cmd
python -m venv .venv
```

Activate it in **Windows Command Prompt**:

```cmd
.venv\Scripts\activate.bat
```

(If using **PowerShell** and script execution is restricted, either run `.venv\Scripts\python.exe` directly or allow local scripts once via `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.)

Update pip:

```cmd
python -m pip install --upgrade pip
```

### 5.2 Install Backend Dependencies

Verified backend stack (built-in `hashlib.scrypt`, `secrets`, `hashlib.sha256`, and `unittest` require no external auth or test packages):

- fastapi (`0.168.1`)
- uvicorn (`0.58.0`)
- sqlalchemy (`2.1.10`)
- alembic (`1.20.1`)
- pydantic (`2.14.4`) & pydantic-settings (`2.16.4`)
- python-dotenv (`1.2.4`) & python-multipart (`0.0.34`)
- pymupdf (`2.2`)
- sqlite-vec (`0.1.9`)
- fastembed (`0.10.0`)
- httpx (`0.29.0`)

Install dependencies from `backend\requirements.txt`:

```cmd
cd backend
pip install -r requirements.txt
```

### 5.3 Run Backend

The proposed development command is:

```cmd
uvicorn app.main:app --reload
```

The backend should be accessible at:

```text
http://localhost:8000
```

FastAPI documentation should be available at:

```text
http://localhost:8000/docs
```

The actual application entry point must match the implemented project structure.

## 6. Frontend Setup

### 6.1 Create React Application

Navigate to the project root:

```cmd
cd DocuMind
```

If `frontend\` does not exist yet (recommended), scaffold it directly with Vite:

```cmd
npm create vite@latest frontend -- --template react
```

(If an empty `frontend\` folder already exists, `cd frontend` first and run `npm create vite@latest . -- --template react`.)

### 6.2 Install Dependencies

Navigate to the frontend:

```cmd
cd frontend
```

Install base packages:

```cmd
npm install
```

Install Lucide React:

```cmd
npm install lucide-react
```

Install and configure **Tailwind CSS** (for example via `npm install -D tailwindcss @tailwindcss/vite` or the official Vite guide for your chosen Tailwind version, then wire the Tailwind plugin and CSS import before building UI components).

Install a frontend testing tool (such as Vitest and React Testing Library) when setting up Phase 3 component tests.

### 6.3 Run Frontend

```cmd
npm run dev
```

The development server will display its local URL in the terminal.

The frontend must be configured to communicate with the backend through the approved API base URL.

## 7. Database Setup (SQLite)

### 7.1 SQLite Configuration

DocuMind AI uses **SQLite** as its permanent primary relational database. Because SQLite is included with Python through `sqlite3`, no separate database server installation, port configuration, or database user/password management is needed.

Every SQLAlchemy connection must configure:
- `PRAGMA foreign_keys = ON` (foreign-key enforcement is disabled per connection by default in SQLite).
- `PRAGMA journal_mode = WAL` (Write-Ahead Logging for concurrent reads alongside a single writer).
- `PRAGMA busy_timeout = 5000` (prevents immediate `database is locked` errors on brief write contention).
- `PRAGMA synchronous = NORMAL` (recommended alongside WAL mode).

Uploaded PDF files are stored in the filesystem (`STORAGE_PATH`), never as SQLite `BLOB`s.

### 7.2 Database Connection

Configure the local persistent SQLite file path using environment variables (from `DocuMind\backend`):

```env
DATABASE_URL=sqlite:///./data/documind.db
```

Ensure the parent `data/` directory exists before initializing migrations or starting the backend, and exclude `*.db`, `*.db-wal`, and `*.db-shm` files from Git.

### 7.3 Database Migrations (Alembic Batch Mode)

Use Alembic to manage schema changes.

First-time initialization (Phase 2, executed once inside `DocuMind\backend` with the virtual environment activated):

```cmd
alembic init alembic
```

Before generating any migrations, update `alembic.ini` and `alembic\env.py` so Alembic:
1. Loads `DATABASE_URL` from `.env`.
2. Sets `target_metadata` to your SQLAlchemy `Base.metadata` (with explicit naming conventions).
3. Enables **`render_as_batch=True`** in `context.configure(...)` so SQLite supports column and constraint alterations reliably.

Once initialized and configured, generate and review migrations:

```cmd
alembic revision --autogenerate -m "initial schema"
```

Review the generated migration file carefully before applying it.

Apply migrations:

```cmd
alembic upgrade head
```

Do not generate or apply migrations without reviewing their effect.

### 7.4 Database Initialization, Integrity Checks, and Backup

- **Initialization:** Applying `alembic upgrade head` creates the `documind.db` file and schema automatically.
- **Integrity & Foreign-Key Verification:** Run `python scripts\sqlite_maintenance.py --verify-only` (inside `DocuMind\backend`) to verify WAL mode, `PRAGMA foreign_keys = ON`, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, active session counts, and table/vector row synchronization.
- **Safe Hot Backups (WAL-Aware):** Because WAL mode writes recent changes to `-wal` and `-shm` sidecar files before checkpointing, **do not copy `documind.db` with plain file copy while the app is running**. Instead run `python scripts\sqlite_maintenance.py --backup .\backups\documind_backup.db` (or `--backup` alone to write to `backend\backups\documind_backup_<utc>.db`, which uses Python `sqlite3.Connection.backup()` safely with WAL and verifies the snapshot afterward).

## 8. Environment Variables

Backend configuration should be maintained in a local `.env` file.

Example:

```env
APP_ENV=development
APP_NAME=DocuMind AI
API_V1_PREFIX=/api/v1
DATABASE_URL=sqlite:///./data/documind.db
SQLITE_BUSY_TIMEOUT_MS=5000
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
SESSION_COOKIE_NAME=documind_session
CSRF_COOKIE_NAME=documind_csrf
CSRF_HEADER_NAME=X-CSRF-Token
SESSION_EXPIRE_HOURS=24
COOKIE_SAMESITE=lax
STORAGE_PATH=../storage
MAX_UPLOAD_SIZE_MB=25
RATE_LIMIT_REPORTS_REQUESTS=10
REPORT_MAX_DOCUMENTS=10
REPORT_MAX_SECTIONS=3
REPORT_MAX_ATTEMPTS=2
MODEL_PROVIDER=ollama
MODEL_NAME=qwen2.5:1.5b
OLLAMA_BASE_URL=http://localhost:11434
LLM_TIMEOUT_SECONDS=60.0
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=384
LLM_NUM_CTX=2048
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIMENSIONS=384
EMBEDDING_BATCH_SIZE=16
EMBEDDING_CACHE_DIR=./model_cache
HF_HUB_OFFLINE=1
VECTOR_BACKEND=sqlite-vec
RAG_TOP_K=5
RAG_SIMILARITY_THRESHOLD=0.35
RAG_MAX_CONTEXT_CHUNKS=4
```

(Cookie `Secure` defaults to `false` in `development` for `http://localhost` and `true` in `production`. Set `MODEL_PROVIDER=mock` in automated tests; external LLM providers remain optional and disabled by default. Vector embeddings live inside `documind.db` via `sqlite-vec` or the `BLOB` + `NumPy` fallback, so no separate vector DB server URL is needed.)

Frontend configuration should use an appropriate environment file.

Example:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Important rules:

- Never commit `.env` files.
- Maintain `.env.example` files.
- Never expose backend secrets through frontend variables.
- Validate required environment variables at application startup.
- Use separate credentials for development and production.

## 9. Local AI Model Setup & 8 GB DDR4 RAM Budget

DocuMind AI is tuned for local execution within an **8 GB DDR4 RAM** CPU-first baseline without assuming a dedicated GPU.

- **Local LLM runtime:** **Ollama** (`http://localhost:11434`) with **`qwen2.5:1.5b`** as the verified local model (`RATE_LIMIT_REPORTS_REQUESTS=10
REPORT_MAX_DOCUMENTS=10
REPORT_MAX_SECTIONS=3
REPORT_MAX_ATTEMPTS=2
MODEL_PROVIDER=ollama`, `MODEL_NAME=qwen2.5:1.5b`).
- **Verified memory-efficient generation settings:** `LLM_NUM_CTX=2048`, `LLM_MAX_TOKENS=384`, `LLM_TEMPERATURE=0.1`, `RAG_MAX_CONTEXT_CHUNKS=4`, `LLM_TIMEOUT_SECONDS=60.0` (halving KV-cache memory vs. 4096 context while keeping 4 retrieved 1000-char chunks + JSON schema output inside 2048 tokens).
- **CPU embedding model:** **`fastembed`** with **`BAAI/bge-small-en-v1.5`** (384 dimensions, CPU ONNX, offline-verified via `HF_HUB_OFFLINE=1` + `EMBEDDING_CACHE_DIR=./model_cache`).
- **Automated test provider:** **`MockLLMProvider`** (`MODEL_PROVIDER=mock`) so automated RAG/API tests run deterministically without requiring Ollama running (never used as a silent fallback when `RATE_LIMIT_REPORTS_REQUESTS=10
REPORT_MAX_DOCUMENTS=10
REPORT_MAX_SECTIONS=3
REPORT_MAX_ATTEMPTS=2
MODEL_PROVIDER=ollama` fails).
- **External APIs:** Optional free-tier external LLM providers are disabled by default and never mandatory.

Before pulling and running local Ollama models:

1. Confirm available disk space and close memory-heavy background apps on the **8 GB DDR4 RAM** machine (no GPU assumed).
2. Confirm model memory requirements leave headroom for Windows, SQLite, Vite/React, FastAPI, and `fastembed`.
3. Pull the verified compact model (`ollama pull qwen2.5:1.5b`) and verify `/api/tags` returns HTTP 200.
4. Avoid loading multiple large models concurrently (avoid 3B/7B+ models on 8 GB DDR4 CPU-only hardware).

**Observed Live Verification Notes & Limitations:**
- Live multi-turn Q&A with `qwen2.5:1.5b` averaged ~19–23s per turn on CPU, with `PromptBuilder` formatting prior assistant turns as JSON and providing `E1`/`E2` evidence aliases (`ChatService` marks server-grounded omitted citations as `REVIEW_REQUIRED`, never `VERIFIED`).
- On unrelated queries (`insufficient_evidence: true`, `citations: []`), `qwen2.5:1.5b` may still include general-knowledge phrasing inside `answer`; the UI surfaces an explicit insufficient-evidence banner.

The application uses an `LLMProvider` abstraction so the model can be changed without rewriting the RAG pipeline.

## 10. Local Background Processing & Later-Phase OCR Setup

### 10.1 Sequential Local Background Worker (MVP & Research Reports)

To avoid memory spikes, concurrent FastEmbed/Ollama contention, and SQLite write-lock contention on **8 GB DDR4 RAM**—while keeping Windows local development simple (no Redis/Celery required)—document ingestion (`processing_jobs`) and research report generation (`research_reports`) share one **sequential single-worker processor (`SequentialDocumentWorker`, `max_concurrency = 1`)** using SQLite `BEGIN IMMEDIATE` atomic claiming and short write transactions with a **2:1 fair scheduler** (processing at most `2` consecutive document jobs before `1` report job when both queues have work). On backend/worker startup, interrupted `DELETING` documents, stale `PROCESSING` document jobs (`recover_stale_jobs`), and stale `GENERATING` reports (`recover_stale_reports`) are recovered automatically.

### 10.2 Tesseract OCR Setup (Later Phase — Phase 7 Only)

Scanned PDF OCR is deferred to Phase 7. When implementing Phase 7 on Windows 11:

1. Install the Windows Tesseract OCR binary (e.g., via the official Windows installer).
2. Add the Tesseract installation folder (containing `tesseract.exe`) to your Windows `PATH`.
3. Verify installation in a new Command Prompt with `tesseract --version`.
4. Add `pytesseract` to `requirements.txt` and configure language data if non-English PDFs are needed.

## 11. Vector Store Setup (SQLite `sqlite-vec` & Fallback)

DocuMind AI uses **`sqlite-vec`** inside the permanent SQLite database (`vec_chunks`, 384-d `BAAI/bge-small-en-v1.5` embeddings) as the MVP vector store, eliminating separate vector server processes and cross-store synchronization overhead within the **8 GB DDR4 RAM** budget.

Before Phase 5 vector-store implementation:
1. Run a small compatibility check on the active **Python 3.13.12 Windows** environment verifying that `sqlite3` loads the `sqlite_vec` extension cleanly (`enable_load_extension(True)` -> `sqlite_vec.load(...)` -> `enable_load_extension(False)`).
2. If `sqlite-vec` cannot load reliably in Python 3.13.12 on Windows, use the **SQLite `BLOB` + `NumPy`** fallback (`chunk_embeddings` table) behind the same `VectorStore` interface.

The vector store links every embedding to `chunk_id`, `document_id`, and `user_id` without duplicating `chunk_text`.

## 12. Document Storage

Original PDFs and any required processed files must be stored separately from relational database records.

Development requirements:

- Use a dedicated storage directory.
- Generate safe internal filenames.
- Prevent path traversal.
- Restrict access to authorized users (including `GET /documents/{document_id}/file` preview/download).
- Track storage metadata in SQLite (never store uploaded PDFs as database `BLOB`s).
- Execute coordinated cleanup across SQLite, vector index, and local files on deletion (marking historical citations `SOURCE_DELETED`).

Do not expose internal filesystem paths to the frontend.

## 13. Testing Strategy

Testing must be performed throughout development.

### 13.1 Backend Testing

Use standard-library `unittest` (`..\.venv\Scripts\python.exe -m unittest discover -s tests -v` from `backend/`) with isolated temporary SQLite database files (with `PRAGMA foreign_keys = ON` and WAL/busy-timeout hooks active so tests mirror production behavior accurately). Current verified baseline: **93 passing backend tests** (`0` failures/errors/skipped, including Collections CRUD/isolation and Research Reports fair scheduling, citation safety, deleted-source scrubbing, and PDF export) plus live `OllamaProvider` (`qwen2.5:1.5b`) HTTP E2E verification.

Test:
- Application startup and startup stale-job recovery.
- API request validation.
- Cookie-based authentication (`HttpOnly` `documind_session`), double-submit CSRF protection (`documind_csrf` + `X-CSRF-Token`), server-side session revocation on logout, and strict individual ownership.
- File upload, original PDF preview/download, and coordinated deletion.
- Sequential document processing.
- Retrieval and basic deterministic citation verification (tested with `MockLLMProvider` in automated suites).

### 13.2 Frontend Testing

Run automated component and accessibility tests from `frontend/` using **Vitest + `@testing-library/react` + `@testing-library/jest-dom` + `jsdom`** (**`37/37` passing across `9` files**: `auth.test.jsx`, `documents.test.jsx`, `collections.test.jsx`, `workspace.test.jsx`, `reports.test.jsx`, `accessibility.test.jsx`, `motionFoundation.test.jsx`, `landingMotion.test.jsx`, `authOrbMotion.test.jsx`), plus `oxlint` (`npm run lint`, `0` warnings/`0` errors) and production bundle build (`npm run build`):

```cmd
cd DocuMind\frontend
npm run test
npm run lint
npm run build
```

Tested frontend scope (all backend APIs mocked deterministically in `jsdom`):
- Login/registration validation, password visibility toggle, `ProtectedRoute` redirects, and `401` single-notice session expiration without `localStorage` tokens.
- Document listing, search/status filtering, Previous/Next pagination, upload progress (`aria-live`), delete modal, and `429` cooldown UI.
- Workspace fast conversation switching (`AbortController` stale-response prevention), citation badges (`VERIFIED`, `REVIEW_REQUIRED`, `SOURCE_DELETED`), source inspection, and question input validation.
- Keyboard navigation, `"Skip to main content"` links, modal `Escape` closing, `Tab`/`Shift+Tab` focus trapping, focus restoration, ARIA live regions, and `prefers-reduced-motion` scroll behavior.

### 13.3 Database Testing

Test:
- Record creation and UTC timestamp handling.
- Foreign-key enforcement (`PRAGMA foreign_keys = ON`) and `ON DELETE` rules (including `SOURCE_DELETED` citation transition).
- Unique constraints and `PRAGMA integrity_check` / `PRAGMA foreign_key_check`.
- User-level data isolation.
- Alembic batch migration execution (`render_as_batch=True`) and `sqlite-vec` extension loading (or `BLOB` + `NumPy` fallback).
- Short write transactions and `BEGIN IMMEDIATE` job claiming under WAL mode.

### 13.4 Automated RAG Evaluation (Canonical Phase 6)

Run the automated RAG evaluation suite from `DocuMind\backend`:

```cmd
..\.venv\Scripts\python.exe scripts\run_rag_eval.py --mode mock
..\.venv\Scripts\python.exe scripts\run_rag_eval.py --mode live
```

Recorded metrics on the 10-case benchmark (`backend/tests/eval/benchmark_dataset.json`):
- Retrieval quality: `Precision@4=0.6562`, `Recall@4=1.0000`, `MRR=0.9375`, `NDCG@4=0.9617`.
- Live mode (`qwen2.5:1.5b`): `6/10` overall pass rate, `Peak RSS=306.82 MB`, `Mean Embedding=39.28 ms`, `Mean Retrieval=47.68 ms`, `Mean LLM=19.50 s` (note: compact 1.5B can mark unrelated queries `insufficient_evidence=false` when a small corpus triggers `>= 0.35` retrieval similarity).
- Interactive evaluation dashboard UI remains deferred.

## 14. Sample Test Scenarios

### Scenario 1: PDF Upload & Original Preview

Expected:
- Valid text-based PDF is accepted (`202 Accepted`) and processed sequentially (`QUEUED` -> `PROCESSING` -> `COMPLETED`).
- Owner can preview/download the original PDF (`GET /documents/{id}/file`).
- Invalid files are rejected cleanly.

### Scenario 2: PDF Extraction & Scanned PDF Handling

Expected:
- Text is extracted page by page with preserved page numbers.
- Empty or scanned pages are flagged gracefully in MVP (without crashing).

### Scenario 3: Document Question Answering

Expected:
- User question is accepted.
- Relevant evidence is retrieved.
- Answer is generated from available context with verified page-level citations.

### Scenario 4: Insufficient Evidence

Expected:
- Unsupported questions are identified and `insufficient_evidence: true` is persisted.
- Fabricated citations are not returned.

### Scenario 5: Unauthorized Document Access

Expected:
- A user cannot view, preview/download, query, or delete another user's documents.
- Replayed cookies after server-side logout revocation are rejected (`401 UNAUTHORIZED`), and state-changing requests missing a valid `X-CSRF-Token` header fail (`403 CSRF_VALIDATION_FAILED`).

### Scenario 6: Citation Verification & Document Deletion

Expected:
- Valid citations map to an owned document, valid page, and traceable chunk.
- Invalid references are rejected or flagged.
- Deleting a document removes its vector entries and file, and marks historical citations `SOURCE_DELETED` without broken links.

## 15. Common Issues and Troubleshooting

### Python Not Recognized

Check Python installation and PATH configuration.

### npm Not Recognized

Verify Node.js installation and reopen Command Prompt.

### SQLite Database Locked or Foreign-Key Error

Check:
- That WAL mode, `PRAGMA foreign_keys = ON`, and `busy_timeout` are applied on every connection.
- That no long-running PDF/LLM/vector operation is executing inside an open write transaction.
- That only one sequential ingestion worker (`max_concurrency = 1`) is running.
- Run `PRAGMA integrity_check;` and `PRAGMA foreign_key_check;` to verify database health.

### Backend Port Already in Use

Check which process is using the configured port before stopping anything.

### Frontend Cannot Reach Backend

Check:
- Backend server status.
- API base URL.
- CORS configuration.
- Browser console errors.

### PDF Extraction Returns Empty Text

Check whether the PDF is scanned or image-based. In MVP, scanned PDFs are flagged gracefully; OCR support arrives in Phase 7.

### Local Model Runs Slowly

Check:
- Available memory within the **8 GB DDR4 RAM** budget.
- CPU/GPU usage.
- Model size and quantization.
- Context length.
- Disk availability.

Consider a smaller compatible model.

## 16. Git and Backup Guidelines

- Commit working milestones.
- Keep secrets and database files (`*.db`, `*.db-wal`, `*.db-shm`) outside Git.
- Maintain `.gitignore`.
- Back up the SQLite database safely using the SQLite online backup API or `.backup` (do not plain-copy while WAL is active).
- Preserve original documents when required.
- Review changes before committing.
- Document major technical decisions.

## 17. Development Completion Checklist

- [x] Hardware checked (**8 GB DDR4 RAM**, CPU-first execution, local disk verified).
- [x] Required tools installed (Python 3.13.12 with `sqlite3`, Node.js, Git).
- [x] Project structure created (including `backend/data/` for SQLite).
- [x] Python environment configured (root `.venv`).
- [x] Backend dependencies installed (`pip check` clean).
- [x] Frontend dependencies and Tailwind CSS configured (`oxlint` & `vite build` clean).
- [x] SQLite WAL mode, `foreign_keys = ON`, `busy_timeout`, and Alembic batch mode configured.
- [x] Environment variables configured (`qwen2.5:1.5b`, `LLM_NUM_CTX=2048`, `LLM_MAX_TOKENS=384`, `RAG_MAX_CONTEXT_CHUNKS=4`).
- [x] Database migrations applied and verified (`PRAGMA integrity_check`).
- [x] Backend and auth endpoints tested.
- [x] Frontend starts and connects to auth, document, and AI workspace APIs.
- [x] Automated backend tests pass (**93 tests OK**, `compileall` & `pip check` clean).
- [x] Automated frontend Vitest component, motion & accessibility tests pass (**37 tests OK across 9 files**, `oxlint` `0` warnings/`0` errors, `vite build` clean).
- [x] Local model selected and verified for **8 GB DDR4 RAM** (`qwen2.5:1.5b` live HTTP + E2E verified across both Workspace Q&A and Research Reports PDF export).
- [x] Sequential document upload, preview/download, Collections CRUD/membership, Research Reports + PDF export, and deletion tested.
- [x] RAG workflow, multi-turn citation reliability (`E1`/`E2` aliases + `REVIEW_REQUIRED` fallback), and `SOURCE_DELETED` tested.
- [x] Automated RAG evaluation suite executed (`scripts/run_rag_eval.py --mode mock` & `--mode live`).
- [x] Phase 8 security hardening, SQLite recovery/hot backup, readiness (`/api/v1/health/ready`), frontend resilience, and M6 integration checks completed.

---

## 18. Change Log

| Version | Date | Summary of Changes |
|---|---|---|
| 1.7 | 2026-12-23 | Synchronized Phase 9 updates: Section 8 report env vars, Section 10.1 2:1 fair sequential worker across `processing_jobs` and `research_reports`, Section 13.1 (**93 passing backend `unittest` tests** + live Ollama HTTP E2E), and Section 13.2 (**37 passing frontend Vitest tests across 9 files**, `oxlint` `0`/`0`, `vite build`). |
| 1.6 | 2026-12-22 | Updated Section 7.4 (`sqlite_maintenance.py`), Section 13.1 (**81 passing backend `unittest` tests**), Section 13.2 (**Vitest + Testing Library + jsdom, 17 passing frontend tests, `oxlint`, `vite build`**), Section 13.4 (`run_rag_eval.py --mode mock` & `--mode live` metrics and limitations), and Section 17 completion checklist for Phase 8 Milestones M1–M6. |
| 1.5 | 2026-12-22 | Updated verified hardware baseline to **8 GB DDR4 RAM** and local Ollama model to **`qwen2.5:1.5b`** with `LLM_NUM_CTX=2048`, `LLM_MAX_TOKENS=384`, `LLM_TEMPERATURE=0.1`, `RAG_MAX_CONTEXT_CHUNKS=4`, and `HF_HUB_OFFLINE=1`; recorded **62 passing backend `unittest` tests**, live multi-turn E2E verification, `REVIEW_REQUIRED` fallback behavior, and observed CPU latency / unrelated-question wording limitations. |
| 1.4 | 2026-12-17 | Documented finalized Phase 5 stack: `sqlite-vec` inside SQLite (with Python 3.13.12 compatibility check and SQLite `BLOB` + `NumPy` fallback), `fastembed` (`BAAI/bge-small-en-v1.5`, 384-d ONNX), Ollama (`qwen2.5:3b`) as initial local LLM (external providers optional/disabled by default), and `MockLLMProvider` for automated tests; updated `.env` variables and removed Qdrant/Chroma setup instructions. |
| 1.3 | 2026-12-17 | Documented finalized cookie-based session configuration (`SESSION_COOKIE_NAME`, `CSRF_COOKIE_NAME`, `CSRF_HEADER_NAME`, `SESSION_EXPIRE_HOURS`, `COOKIE_SAMESITE`, dev/prod `Secure` rule), built-in `scrypt`/SHA-256 token hashing, server-side logout revocation, and CSRF test expectations. |
| 1.2 | 2026-12-17 | Replaced PostgreSQL setup, `psql`, port 5432, `pgAdmin`/credentials, and `psycopg` with built-in Python `sqlite3` / SQLite setup; added WAL mode, `PRAGMA foreign_keys = ON`, `busy_timeout`, Alembic `render_as_batch=True`, `BEGIN IMMEDIATE` worker notes, safe WAL hot-backup instructions, and `PRAGMA integrity_check` / `foreign_key_check` verification; updated test DB and troubleshooting sections. |
| 1.1 | 2026-12-17 | Confirmed 16 GB RAM baseline; added Python 3.11/3.12 Windows guidance, PowerShell venv note, Vite folder-creation fix, Tailwind installation guidance, and `alembic init`/`env.py` prerequisites; documented sequential single-worker background processing (`max_concurrency = 1`) and startup recovery; placed Tesseract OCR setup in Phase 7; aligned automated RAG evaluation with Phase 6 and test scenarios with PDF preview and deleted-source cleanup. |
| 1.0 | Initial | Initial Setup and Testing Guide. |

---

**End of Document — DocuMind AI Setup and Testing Guide v1.7**