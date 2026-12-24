# DocuMind AI

**Local-First, Evidence-Grounded Document Intelligence & Multi-Document RAG Workspace**

DocuMind AI is a full-stack document research platform built as a modular monolith for local CPU-first hardware (**Windows 11, 8 GB DDR4 RAM**). Authenticated users can upload private PDFs, inspect extracted text and original PDF previews, and ask questions across multiple documents with **page-level citations**, deterministic SQLite citation verification, and clean deleted-source preservation.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Implemented Features](#implemented-features)
- [Screenshots](#screenshots)
- [Technology Stack](#technology-stack)
- [System Architecture Overview](#system-architecture-overview)
- [Document Processing Pipeline](#document-processing-pipeline)
- [RAG & Citation Verification Pipeline](#rag--citation-verification-pipeline)
- [Project Folder Structure](#project-folder-structure)
- [Prerequisites & Hardware Baseline](#prerequisites--hardware-baseline)
- [Local Installation](#local-installation)
- [Environment Configuration](#environment-configuration)
- [Running the Application](#running-the-application)
- [Running Tests, Linting & Evaluations](#running-tests-linting--evaluations)
- [API Overview & Health Checks](#api-overview--health-checks)
- [Security & Privacy Architecture](#security--privacy-architecture)
- [Current Limitations & Known Issues](#current-limitations--known-issues)
- [Roadmap](#roadmap)
- [Documentation Index](#documentation-index)
- [Contributing & License](#contributing--license)

---

## Project Overview

Many document-chat prototypes rely on cloud APIs, external vector databases, and unverified LLM citations. DocuMind AI instead keeps relational metadata, vector search (`sqlite-vec`), local embeddings (`BAAI/bge-small-en-v1.5`), and LLM inference (`qwen2.5:1.5b` via Ollama) self-contained on local hardware—while enforcing strict per-user isolation, cookie-session CSRF protection, sequential worker durability, and deterministic verification against canonical SQLite records.

---

## Implemented Features

- **Authentication & Isolation**
  - Registration, login, current-user lookup, and server-side session revocation on logout.
  - Salted `scrypt` password hashing, `HttpOnly` session cookies (`documind_session`), SHA-256 hashed session/CSRF tokens in `auth_sessions`, and double-submit `X-CSRF-Token` validation.
  - Strict single-user ownership enforced across documents, pages, chunks, vectors, conversations, messages, and citations.
- **PDF Ingestion & Document Management**
  - Authenticated PDF upload (`202 Accepted`) with extension, MIME type, `%PDF-` signature, file size (`25 MB` default), page count (`500` max), and extracted-character (`2,000,000` chars max) bounds.
  - Sequential single-worker ingestion (`max_concurrency = 1`) with SQLite `BEGIN IMMEDIATE` job claiming, startup stale-job recovery, and interrupted `DELETING` recovery.
  - Document list with filename search, status filter, pagination, extracted-page inspector, authorized inline PDF preview/download, and delete confirmation modal.
- **Evidence-Grounded Multi-Document AI Chat**
  - Multi-document conversation creation, renaming, deletion, and incremental attach/detach scoping (`COMPLETED` documents only).
  - Semantic retrieval inside `sqlite-vec` (`vec_chunks`, 384-dimensional normalized vectors scored via exact cosine similarity `1 - d^2 / 2`) plus prompt-injection delimiters (`<document_evidence>`).
  - Synchronous question answering via local Ollama (`qwen2.5:1.5b`) with `MockLLMProvider` reserved for deterministic testing.
  - Page-level citation verification (`VERIFIED`, `REVIEW_REQUIRED`, `FAILED`, `SOURCE_DELETED`), `"Open PDF Page N"` jumping, and redacted historical snapshots when source PDFs are deleted.
- **Collections Management**
  - Create, search, sort, rename, and delete user-owned collections (`/collections`) with safe deletion that preserves underlying PDFs.
  - Add/remove `COMPLETED` PDFs without duplicate membership, filter documents inside collections, and jump straight into scoped multi-document **AI Workspace** conversations or **Research Reports**.
- **Research Reports & PDF Export**
  - Queue evidence-backed multi-section research reports (`POST /api/v1/reports` returning `202 Accepted`) from selected completed PDFs (`<= 10`) or an owned collection.
  - Fair sequential background execution (`max_concurrency = 1`, processing at most `2` queued document jobs before `1` queued report job) with startup stale-report recovery and no open SQLite write locks during retrieval or Ollama inference.
  - Structured report reader (`/reports`) with automatic polling, executive summary, section findings, evidence-gap notices, deterministic citation badges (`VERIFIED`, `REVIEW_REQUIRED`, `FAILED`, `SOURCE_DELETED`), `"Open PDF Page N"` jumping, deleted-source privacy banners (`quoted_text` scrubbed), and formatted PDF export (`GET /api/v1/reports/{id}/export?format=pdf`).
- **Operational Hardening, Motion Graphics & QA**
  - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Cache-Control`, HSTS in production, PDF preview `frame-ancestors` CSP).
  - Thread-safe in-memory sliding-window rate limits returning HTTP `429 RATE_LIMIT_EXCEEDED` + `Retry-After` (including dedicated per-user report creation throttling).
  - Redacted structured request logging with `X-Request-ID`, fail-fast `APP_ENV=production` validation, `/api/v1/health/ready` dependency probe, and WAL-safe SQLite online backup CLI (`sqlite_maintenance.py`).
  - Lazy-loaded WebGL + GSAP motion foundation (`LandingNeuralCanvas`, `AuthOrbCanvas`, `GrainOverlay`, `WebGLSceneHost`) with DPR (`<= 1.5`) and particle caps, automatic CSS fallback, and zero WebGL overhead inside authenticated research workspaces (`/collections`, `/workspace`, `/reports`).
  - React `ErrorBoundary` fallbacks, synchronized HTTP `401` expiry redirect without `localStorage` tokens, HTTP `429` cooldown UI, `AbortController` race-free switching, accessible modal/drawer focus traps (`Escape` + `Tab` + focus restoration), `"Skip to main content"` links, and `prefers-reduced-motion` support.
  - Reproducible CLI RAG evaluation suite (`run_rag_eval.py`) and automated backend (`unittest`) + frontend (`vitest`) test suites.
- **About & Interactive User Guide**
  - Dedicated authenticated guide route (`/about` via `AboutPage`) with an interactive **User Journey Flowchart** (`UserJourneyFlowchart`), clickable table of contents, step-by-step walkthrough of every workspace page, citation status legend (`VERIFIED`, `REVIEW_REQUIRED`, `FAILED`, `SOURCE_DELETED`), accurate privacy/security notes, and honest feature-boundary disclosures.

---

## Screenshots

> **Status:** Live UI screenshots have not yet been captured and committed to this repository. No image files currently exist inside [`screenshots/`](screenshots/README.md); the table below tracks the planned captures and exact capture checklist.

See [`screenshots/README.md`](screenshots/README.md) for capture guidelines and what each screen should highlight.

| Screen | Status | Planned Asset Path |
|---|---|---|
| Landing Page (Dark Glassmorphism + Neural Backdrop) | *Not yet captured* | `screenshots/landing.png` |
| Dashboard & KPI Summary | *Not yet captured* | `screenshots/dashboard.png` |
| Documents Library, Upload Progress & PDF Preview | *Not yet captured* | `screenshots/documents.png` |
| Collections Directory & Scoped Document Membership | *Not yet captured* | `screenshots/collections.png` |
| AI Workspace with Multi-PDF Scope & Verified Citations | *Not yet captured* | `screenshots/workspace-citations.png` |
| Research Reports with a Completed Report & PDF Export | *Not yet captured* | `screenshots/research-reports.png` |

---

## Technology Stack

| Layer | Technology | Version / Configuration |
|---|---|---|
| **Frontend UI** | React + Vite + React Router | React `19.3.1`, Vite `8.4.4`, React Router `7.18.8` (JavaScript) |
| **Styling, Icons & Motion** | Tailwind CSS + Lucide React + Three/GSAP | Tailwind CSS `4.3.5` (`@tailwindcss/vite`), Lucide React `1.94.0`, `three 0.188.0`, `gsap 3.15.1` (lazy-loaded WebGL on Landing & Auth) |
| **Backend API** | FastAPI + Uvicorn + Pydantic Settings | FastAPI `0.168.1`, Uvicorn `0.58.0`, Pydantic `2.14.4`, `pydantic-settings 2.16.4` |
| **Database & Migrations** | SQLite + SQLAlchemy + Alembic | Permanent SQLite (WAL mode, `foreign_keys=ON`, `busy_timeout=5000`), SQLAlchemy `2.1.10`, Alembic `1.20.1` (`render_as_batch=True`) |
| **Vector Search** | `sqlite-vec` | `sqlite-vec 0.1.9` (`vec_chunks` virtual table inside SQLite) |
| **Embeddings** | FastEmbed (CPU ONNX) | `fastembed 0.10.0` (`BAAI/bge-small-en-v1.5`, 384 dimensions, normalized) |
| **PDF Extraction** | PyMuPDF | `pymupdf 2.2` (text-based PDF extraction & chunking) |
| **Local LLM Runtime** | Ollama + `httpx` | Local Ollama (`http://localhost:11434`, `qwen2.5:1.5b`, `httpx 0.29.0`) + `MockLLMProvider` |
| **Testing & Lint** | `unittest`, Vitest, Testing Library, `oxlint` | Python `unittest` (`93` tests), Vitest `5.1.2` + `@testing-library/react 16.3.3` + `jsdom 31.3.0` (`39` tests across `10` files), `oxlint 1.98.0` (`0` warnings / `0` errors) |

---

## System Architecture Overview

```text
+-------------------------------------------------------------------------+
| React 19 + Vite Frontend (http://localhost:5173)                        |
| Pages: Landing / Auth / Dashboard / Docs / Collections / Workspace / Reports / About |
| Auth: HttpOnly cookie credentials + X-CSRF-Token double-submit header   |
+------------------------------------+------------------------------------+
                                     | REST JSON & File Streaming (/api/v1)
                                     v
+-------------------------------------------------------------------------+
| FastAPI Modular Monolith (http://localhost:8000)                        |
| Middleware: SecurityHeaders -> CORS -> RequestLogging -> CSRF           |
| Routes: /health, /auth, /documents, /collections, /conversations,       |
|         /messages, /citations, /reports                                 |
| Services: AuthService, DocumentService, CollectionService, Retrieval,   |
|           ChatService, ResearchReportService, ReportExportService,      |
|           CitationVerifier, PromptBuilder, Sequential Worker (2:1 fair) |
+------------------+----------------------------+-------------------------+
                   |                            |
                   v                            v
+----------------------------------+   +----------------------------------+
| Permanent SQLite (documind.db)   |   | Local Filesystem & AI Runtimes   |
| - WAL mode + foreign_keys=ON     |   | - storage/<user_id>/<uuid>.pdf   |
| - Users, Sessions, Docs, Pages,  |   | - backend/model_cache/ (ONNX)    |
|   Chunks, Jobs, Collections,     |   | - Ollama localhost:11434         |
|   Chats, Citations, Reports      |   |   (qwen2.5:1.5b, 2048 ctx)       |
| - vec_chunks (sqlite-vec, 384-d) |   |                                  |
+----------------------------------+   +----------------------------------+
```

---

## Document Processing Pipeline

1. **Upload Validation (`POST /api/v1/documents/upload`):** Checks authentication, CSRF header, upload rate limit, `.pdf` filename extension sanitization, MIME type, streaming size ceiling (`25 MB`), and `%PDF-` header magic bytes before persisting to `STORAGE_PATH/<user_id>/<uuid>.pdf`.
2. **Queued Tracking:** Inserts a `Document` (`QUEUED`) and `ProcessingJob` (`QUEUED`) inside a short SQLite transaction and returns `202 Accepted`.
3. **Sequential Worker (`max_concurrency = 1`):** A dedicated background worker thread claims one job atomically using SQLite `BEGIN IMMEDIATE` to prevent multi-writer lock contention and protect RAM on 8 GB systems.
4. **Bounded Text Extraction & Chunking:** PyMuPDF extracts text page by page while enforcing `MAX_PDF_PAGES` (`500`) and streaming `MAX_EXTRACTED_CHARS_PER_DOC` (`2,000,000`). Empty/image-only PDFs fail gracefully with a clear scanned-PDF notice (OCR is planned for Phase 7).
5. **Offline Embedding & Indexing:** Generates 384-d normalized vectors in small batches (`EMBEDDING_BATCH_SIZE=16`) outside SQLite write locks, inserts vectors with `user_id` and `document_id` metadata into `vec_chunks`, and marks the document `COMPLETED` only after indexing succeeds.
6. **Crash Recovery & Coordinated Deletion:** On startup, interrupted `PROCESSING` jobs and interrupted `DELETING` documents recover idempotently. Deleting a document cleans up SQLite records, `vec_chunks` rows, and stored PDF files while retaining safe historical `SOURCE_DELETED` citation metadata.

---

## RAG & Citation Verification Pipeline

1. **Authorized Scope Resolution:** Verifies conversation ownership and ensures attached document IDs belong strictly to the authenticated user and have `COMPLETED` status.
2. **Semantic Retrieval (`RetrievalService`):** Embeds the user's question with `BAAI/bge-small-en-v1.5`, queries `sqlite-vec` filtered by `user_id` and attached `document_id`s (`RAG_TOP_K=5`, `RAG_SIMILARITY_THRESHOLD=0.35`, `RAG_MAX_CONTEXT_CHUNKS=4`), and hydrates canonical chunk metadata from SQLite.
3. **Prompt Construction (`PromptBuilder`):** Wraps retrieved passages inside `<document_evidence ref="E1" chunk_id="..." ...>` blocks with tag sanitization against embedded prompt-injection text, bounded conversation history formatted as JSON, and strict JSON output instructions.
4. **Local Generation (`OllamaProvider`):** Calls local Ollama `/api/chat` (`qwen2.5:1.5b`, `num_ctx=2048`, `max_tokens=384`, `temperature=0.1`). If `insufficient_evidence` triggers before generation (no retrieved context above threshold), the LLM call is skipped completely.
5. **Deterministic Citation Verification (`CitationVerifier`):** Resolves citations against retrieved context and SQLite rows (supporting `chunk_id` and `E1`/`E2` aliases):
   - Exact or whitespace-normalized verbatim quote match -> **`VERIFIED`**
   - Supported answer omitting explicit citation array (conservative server-side fallback) or high token overlap -> **`REVIEW_REQUIRED`**
   - Unsupported/fabricated reference -> **`FAILED`** (rejected; triggers safe insufficient-evidence persistence if no valid evidence supports the answer)
   - Subsequent source document deletion -> **`SOURCE_DELETED`** (clears `quoted_text` and disables PDF link while keeping conversation history intact)

---

## Project Folder Structure

```text
DocuMind/
├── .gitignore                        # Root ignore rules (secrets, SQLite DBs/backups, storage, model_cache, venv, node_modules)
├── LICENSE                           # Standard MIT License (Copyright (c) 2026 rvgparab)
├── README.md                         # Project overview, setup, testing, security & roadmap guide
├── backend/
│   ├── alembic/                      # Alembic migrations with render_as_batch=True for SQLite
│   ├── app/
│   │   ├── api/v1/routes/            # auth.py, documents.py, collections.py, conversations.py, reports.py, health.py
│   │   ├── core/                     # config.py, security.py, security_headers.py, rate_limit.py, logging_config.py, exceptions.py
│   │   ├── db/                       # base.py, session.py (WAL + foreign_keys + busy_timeout), types.py
│   │   ├── models/                   # ORM models (users, auth_sessions, documents, pages, chunks, jobs, collections, chats, reports)
│   │   ├── repositories/             # user, auth_session, document, collection, conversation, report repositories
│   │   ├── schemas/                  # Pydantic v2 request/response envelopes
│   │   ├── services/                 # auth, document, collection, worker, pdf_extractor, embedding, vector_store, retrieval, prompt_builder, llm_provider, citation_verifier, chat, research_report, report_export
│   │   └── main.py                   # FastAPI entrypoint, lifespan startup recovery & ASGI middleware stack
│   ├── scripts/
│   │   ├── run_rag_eval.py           # CLI RAG evaluation benchmark runner (--mode mock | live)
│   │   └── sqlite_maintenance.py     # WAL-safe SQLite online hot backup & PRAGMA verification CLI
│   ├── tests/                        # 93 backend unittest tests + tests/eval/ dataset, evaluator & versioned reports
│   ├── .env.example                  # Backend configuration template (copy to backend/.env)
│   ├── alembic.ini
│   └── requirements.txt
├── docs/                             # 8 architecture, DB, API, design, PRD, agent, plan & testing specifications
├── frontend/
│   ├── public/                       # Static Vite public assets
│   ├── src/
│   │   ├── assets/                   # DocuMind branding SVGs/assets
│   │   ├── components/               # about/ (UserJourneyFlowchart), auth/, collections/, documents/, motion/, reports/, workspace/, ui/
│   │   ├── context/                  # AuthContext (session hydration + 401 listener)
│   │   ├── hooks/                    # useAuth, useDialogA11y, useMotionPreference, useRateLimitCooldown
│   │   ├── layouts/                  # AppLayout, AuthLayout (skip links, accessible drawers/sidebars)
│   │   ├── pages/                    # Landing, Login, Register, Dashboard, Documents, Collections, Workspace, Reports, About, NotFound
│   │   ├── services/                 # apiClient.js, authService.js, documentService.js, collectionService.js, chatService.js, reportService.js
│   │   └── test/                     # 10 Vitest suites (about, auth, documents, collections, workspace, reports, accessibility, motion) + setupTests.js
│   ├── .env.example                  # Frontend VITE_API_BASE_URL template
│   ├── .oxlintrc.json
│   ├── package.json
│   └── vite.config.js                # React + Tailwind v4 + Vitest/jsdom configuration
├── screenshots/                      # Capture guide for UI release screenshots (pending real captures)
└── storage/                          # Local private PDF upload root (gitignored)
```

---

## Prerequisites & Hardware Baseline

### Verified Hardware Target
- **OS:** Windows 11
- **Memory:** **8 GB DDR4 RAM** (CPU-first execution; no dedicated GPU assumed)
- **Disk Space:** Sufficient local disk space for SQLite database, uploaded PDFs, `fastembed` ONNX cache (~66 MB), and Ollama `qwen2.5:1.5b` weights (~1 GB)

### Required Software
- **Python:** Python `3.13.12` (verified; standard-library `sqlite3` included—no external SQL server needed)
- **Node.js & npm:** Node.js LTS (`v24.18.0` / `npm 11.16.0` verified)
- **Git:** Git (`2.55.0` verified)
- **Ollama:** Local Ollama runtime for Windows (`ollama pull qwen2.5:1.5b`)

---

## Local Installation

Run commands in **Windows PowerShell** from the cloned repository root (for example, `git clone <repo-url>` then `cd DocuMind`):

### 1. Backend Environment & Database Migration
```powershell
# From the repository root (DocuMind/)

# Create and activate root virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# If PowerShell blocks script activation, run executables directly via ..\.venv\Scripts\python.exe

# Install Python dependencies
cd backend
..\.venv\Scripts\python.exe -m pip install --upgrade pip
..\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Copy backend environment template
Copy-Item .env.example .env

# Create data directory and apply SQLite + vec_chunks Alembic migrations
New-Item -ItemType Directory -Force -Path data
..\.venv\Scripts\python.exe -m alembic upgrade head
cd ..
```

### 2. Local LLM & Embedding Cache
```powershell
# Pull the 8 GB RAM verified Ollama model
ollama pull qwen2.5:1.5b
```
On first embedding use (with network enabled, or after populating `./model_cache` for `BAAI/bge-small-en-v1.5`), FastEmbed caches the `Qdrant/bge-small-en-v1.5-onnx-Q` tokenizer/ONNX files into `EMBEDDING_CACHE_DIR`. Once cached and tested offline, set `HF_HUB_OFFLINE=1` inside `backend/.env`.

### 3. Frontend Setup
```powershell
# From the repository root (DocuMind/)
cd frontend
npm install

# Optional (defaults to http://<hostname>:8000/api/v1 in dev)
Copy-Item .env.example .env
cd ..
```

---

## Environment Configuration

Maintain secrets solely inside local ignored `.env` files—**never commit `.env`**. Reference templates live in [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example).

### Key Backend Variables (`backend/.env.example`)

| Variable | Example Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `development \| testing \| production` (`production` enforces fail-fast guardrails) |
| `DATABASE_URL` | `sqlite:///./data/documind.db` | Permanent local SQLite file path |
| `SQLITE_BUSY_TIMEOUT_MS` | `5000` | Lock wait timeout per SQLite connection |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174` | Explicit allowed origins (`*` rejected; HTTPS required in production) |
| `SESSION_COOKIE_NAME` / `CSRF_COOKIE_NAME` | `documind_session` / `documind_csrf` | Session & double-submit CSRF cookie names |
| `RATE_LIMIT_ENABLED` / `*_REQUESTS` | `true` / `20` (auth/upload/chat), `10` (reports) per `60s` | Thread-safe sliding-window rate limiting |
| `STORAGE_PATH` | `../storage` | Private local upload directory |
| `MAX_UPLOAD_SIZE_MB` / `MAX_PDF_PAGES` / `MAX_EXTRACTED_CHARS_PER_DOC` | `25` / `500` / `2000000` | Upload & PyMuPDF memory safety bounds |
| `MODEL_PROVIDER` / `MODEL_NAME` | `ollama` / `qwen2.5:1.5b` | Local LLM provider (`mock` allowed only in automated tests) |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local loopback Ollama runtime URL |
| `LLM_NUM_CTX` / `LLM_MAX_TOKENS` / `LLM_TEMPERATURE` | `2048` / `384` / `0.1` | 8 GB RAM CPU-first generation parameters |
| `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS` / `EMBEDDING_CACHE_DIR` | `BAAI/bge-small-en-v1.5` / `384` / `./model_cache` | CPU ONNX embedding model & local cache |
| `RAG_TOP_K` / `RAG_SIMILARITY_THRESHOLD` / `RAG_MAX_CONTEXT_CHUNKS` | `5` / `0.35` / `4` | Semantic retrieval & prompt context budget |
| `REPORT_MAX_DOCUMENTS` / `REPORT_MAX_SECTIONS` / `REPORT_MAX_ATTEMPTS` | `10` / `3` / `2` | Bounded research report synthesis and retry settings |

### Frontend Variable (`frontend/.env.example`)
- `VITE_API_BASE_URL=http://localhost:8000/api/v1` (must use explicit HTTPS origin when building `dist/` for production)

---

## Running the Application

Start Ollama, the FastAPI backend, and the Vite frontend in three terminals:

```powershell
# Terminal 1 — Start local Ollama service (if not already running as a Windows service)
ollama serve

# Terminal 2 — Start FastAPI backend + sequential document worker (from repository root)
cd backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 3 — Start React + Vite frontend (from repository root)
cd frontend
npm run dev
```

- **Frontend UI:** `http://localhost:5173`
- **Backend API:** `http://localhost:8000`
- **Swagger UI (`APP_ENV=development` only):** `http://localhost:8000/docs`

---

## Running Tests, Linting & Evaluations

### Backend Regression Suite (`93` `unittest` cases)
```powershell
# From the repository root
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe -m pip check
```

### Frontend Component Tests, Lint & Build (`39` Vitest tests across `10` files)
```powershell
# From the repository root
cd frontend
npm run test
npm run lint
npm run build
```

### Automated RAG Evaluation Benchmark (`MockLLM` or Live `Ollama`)
```powershell
# From the repository root
cd backend

# Deterministic offline evaluation using MockLLMProvider + isolated temp SQLite
..\.venv\Scripts\python.exe scripts\run_rag_eval.py --mode mock

# Live evaluation against local Ollama qwen2.5:1.5b (outputs saved under tests/eval/results/)
..\.venv\Scripts\python.exe scripts\run_rag_eval.py --mode live
```

### SQLite Integrity Check & WAL-Safe Hot Backup
Never copy `documind.db` with plain file copy while the app is running under WAL mode. Use the maintenance CLI instead:

```powershell
# From the repository root
cd backend

# Verify WAL mode, foreign_keys=ON, PRAGMA integrity_check & foreign_key_check
..\.venv\Scripts\python.exe scripts\sqlite_maintenance.py --verify-only

# Create a consistent WAL-safe hot backup (defaults to backend/backups/documind_backup_<utc>.db) and verify the snapshot
..\.venv\Scripts\python.exe scripts\sqlite_maintenance.py --backup .\backups\documind_backup.db
```

---

## API Overview & Health Checks

Interactive OpenAPI schemas are exposed at `http://localhost:8000/docs` when `APP_ENV=development` (disabled automatically when `APP_ENV=production`).

| Group | Endpoints | Notes |
|---|---|---|
| **Health** | `GET /api/v1/health`, `GET /api/v1/health/ready` | Readiness checks SQLite WAL/FK, `vec_chunks`, writable storage, and sequential worker (`503` if degraded) |
| **Auth** | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` | `HttpOnly` cookie sessions (`documind_session`), double-submit `X-CSRF-Token`, IP rate limits on register/login |
| **Documents** | `POST /api/v1/documents/upload`, `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `GET /api/v1/documents/{id}/status`, `GET /api/v1/documents/{id}/pages`, `GET /api/v1/documents/{id}/file`, `DELETE /api/v1/documents/{id}` | Strict owner isolation; pagination (`page_size <= 100`), search/status filter, inline PDF preview, coordinated delete |
| **Collections** | `POST\|GET /api/v1/collections`, `GET\|PATCH\|DELETE /api/v1/collections/{id}`, `POST /api/v1/collections/{id}/documents`, `DELETE /api/v1/collections/{id}/documents/{doc_id}` | Owner-isolated document collections, duplicate-safe `COMPLETED` PDF membership, pagination & search |
| **Chat & Citations** | `POST\|GET /api/v1/conversations`, `GET\|PATCH\|DELETE /api/v1/conversations/{id}`, `POST /api/v1/conversations/{id}/documents`, `DELETE /api/v1/conversations/{id}/documents/{doc_id}`, `GET\|POST /api/v1/conversations/{id}/messages`, `GET /api/v1/messages/{id}`, `GET /api/v1/messages/{id}/citations`, `GET /api/v1/citations/{id}` | Grounded Q&A, citation statuses (`VERIFIED`, `REVIEW_REQUIRED`, `FAILED`, `SOURCE_DELETED`), paginated chronological history |
| **Research Reports** | `POST /api/v1/reports` (`202`), `GET /api/v1/reports`, `GET\|PATCH\|DELETE /api/v1/reports/{id}`, `GET /api/v1/reports/{id}/export?format=pdf` | Multi-section RAG synthesis (`10` req/`60s` rate limit), sequential fair worker, deleted-source warnings, PyMuPDF PDF export |

---

## Security & Privacy Architecture

- **Cookie Sessions & CSRF:** No JWTs or bearer secrets are stored in `localStorage`. Raw session and CSRF tokens are hashed (`SHA-256`) before persistence in SQLite (`auth_sessions`); state-changing requests (`POST`/`PUT`/`PATCH`/`DELETE`) validate both `documind_csrf` and `X-CSRF-Token` against the session hash.
- **Strict Ownership & Upload Safety:** Every document and conversation query scopes by authenticated `user_id`. Filenames are stripped of traversal characters, stored under server-generated UUID paths (`resolve_stored_file_path` enforces `is_relative_to`), and streamed inline with explicit `Content-Security-Policy: frame-ancestors` for allowed CORS origins.
- **HTTP Headers, Rate Limits & Logging:** `SecurityHeadersMiddleware` sets `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `X-Permitted-Cross-Domain-Policies: none`, plus `default-src 'none'` CSP, `X-Frame-Options: DENY`, `Cache-Control: no-store`, and `Pragma: no-cache` on standard API routes (`HSTS` added in production), while `/api/v1/documents/{id}/file` sets `Content-Security-Policy: frame-ancestors 'self' <CORS_ORIGINS>` and `Cache-Control: private, no-store` for authorized iframe previews. In-memory sliding-window rate limits enforce `429 RATE_LIMIT_EXCEEDED` + `Retry-After` on auth, upload, and chat routes. `SensitiveDataFilter` redacts cookies, CSRF headers, passwords, prompts, and chunk text from `app` logs.
- **Production Fail-Fast Guardrails:** Under `APP_ENV=production`, startup refuses `http://` or `localhost` CORS origins, wildcard `*` origins, `COOKIE_SECURE=false`, disabled rate limiting, or `MODEL_PROVIDER=mock`.
- **Prompt-Injection Defense:** Document chunks are wrapped inside sanitized `<document_evidence>` XML-like delimiters and treated strictly as untrusted data; citations are verified deterministically against retrieved SQLite chunks.

---

## Current Limitations & Known Issues

- **Measured CPU Latency & Resource Scope:** In the synthetic 10-case benchmark (`scripts/run_rag_eval.py --mode live`) on the tested **Windows 11 / 8 GB DDR4 RAM** CPU-first machine, `qwen2.5:1.5b` measured `19.50 s` mean LLM latency (`39.28 ms` embedding, `47.68 ms` retrieval, `306.82 MB` Peak Process RSS), and `17.52 s`–`30.44 s` per turn in isolated live E2E checks. These are observed benchmark measurements rather than hard SLA guarantees: larger PDFs, multi-turn history, or concurrent OS load will increase runtime and memory usage. Streaming responses are not yet implemented.
- **Compact Model Out-of-Domain Behavior:** On small corpora with `RAG_SIMILARITY_THRESHOLD=0.35`, `qwen2.5:1.5b` can occasionally return `insufficient_evidence: false` on out-of-domain questions (`6/10` overall pass rate in M3 live eval) or include general-knowledge phrasing inside `answer` when declining.
- **Text-Based PDFs Only (No OCR Yet):** Image-only/scanned PDFs fail gracefully with a user-visible notice until Phase 7 Tesseract OCR is added.
- **Single-Process Constraints:** SQLite WAL supports multiple readers with a single writer (`max_concurrency = 1` ingestion worker), and rate limiting is in-memory per Uvicorn worker process. Behind a reverse proxy, trusted `X-Forwarded-For` handling is needed for per-client auth rate limits.
- **Browser Visual QA Note:** All 39 frontend Vitest assertions across 10 test files pass in `jsdom` with mocked API modules (`oxlint` clean, `vite build` clean), and live isolated HTTP + Ollama (`qwen2.5:1.5b`) E2E checks pass across registration, PDF indexing, Collections, Research Reports (`79.19s` live report generation), PDF export, deleted-source privacy, and SQLite integrity. Live Chrome DevTools responsive inspection (`375px` / `768px` / `1280px` / `1440px`) remains unverified locally until Chrome remote debugging (`DevToolsActivePort`) is enabled.

---

## Roadmap

### Completed (Verified Baseline)
- **Phase 1–2:** FastAPI backend, SQLite WAL + `foreign_keys=ON` + Alembic batch migrations, `scrypt` + `HttpOnly` cookie auth + CSRF protection, health endpoints.
- **Phase 3–4:** React 19 + Vite + Tailwind v4 UI, authenticated PDF upload/preview/download, PyMuPDF extraction, `max_concurrency = 1` sequential worker, crash recovery, coordinated deletion.
- **Phase 5 & Live Ollama E2E:** `fastembed` (`BAAI/bge-small-en-v1.5`), `sqlite-vec` (`vec_chunks`), local `OllamaProvider` (`qwen2.5:1.5b`) + `MockLLMProvider`, deterministic citation verification (`VERIFIED` / `REVIEW_REQUIRED` / `SOURCE_DELETED`), full AI Workspace UI.
- **Phase 8 (Milestones 1–6):** Security headers, sliding-window rate limits, redacted structured logging, production config validation, `2M`-char parser bound, session pruning, `/health/ready`, `sqlite_maintenance.py`, automated RAG eval harness (`run_rag_eval.py`), frontend `ErrorBoundary`/`401`/`429`/accessibility/pagination/race-fix, `81` -> `93` backend tests.
- **Phase 9 (Milestones M1–M6, Motion Foundation & User Guide):** Isolated Git initialization (`main`), tightened `.gitignore`, root `README.md`, lazy-loaded Three.js/GSAP Landing Neural Canvas & Auth Holographic Orb (`39` passing Vitest tests across `10` files), full **Collections** (DB, backend CRUD/membership APIs, responsive UI + Workspace/Report integration), full **Research Reports & PDF Export** (DB, 2:1 fair sequential worker integration, grounded RAG synthesis, citation safety, deleted-source privacy, PyMuPDF PDF export, and responsive Report Reader UI), and the **About & User Guide** page (`/about` via `AboutPage` + `UserJourneyFlowchart`).

### Planned / Future Enhancements
- **Phase 6 (Remaining Retrieval Upgrades):** BM25 keyword search, hybrid retrieval, cross-encoder reranking, claim-level semantic verification.
- **Phase 7 (Remaining Capabilities):** Tesseract OCR for scanned PDFs, document summarization, key-point & structured extraction, multi-document comparison, optional multimodal/VQA exploration.
- **Deferred Enhancements:** Token-streaming SSE/WebSocket answers, interactive RAG evaluation dashboard UI, team sharing / RBAC, email-based password reset.

---

## Documentation Index

| Document | Description |
|---|---|
| [01_PRD.md](docs/01_PRD.md) | Product Requirements Document, target users, MVP vs. future module scope |
| [02_DESIGN.md](docs/02_DESIGN.md) | UI/UX design system, dark glassmorphism tokens, accessibility & motion architecture |
| [03_ARCHITECTURE.md](docs/03_ARCHITECTURE.md) | Modular monolith layers, RAG flow, local worker & vector-store decisions |
| [04_DATABASE.md](docs/04_DATABASE.md) | SQLite + `sqlite-vec` schema, constraints, deletion lifecycle & migration rules |
| [05_API.md](docs/05_API.md) | REST API contracts, cookie auth, CSRF headers, error codes & rate limiting |
| [06_AGENTS.md](docs/06_AGENTS.md) | Engineering rules, security invariants & hardware constraints |
| [07_IMPLEMENTATION_PLAN.md](docs/07_IMPLEMENTATION_PLAN.md) | Phased development roadmap & milestone completion status |
| [08_SETUP_AND_TESTING.md](docs/08_SETUP_AND_TESTING.md) | Windows 11 installation, SQLite maintenance, testing & troubleshooting guide |

---

## Contributing & License

- **Contributions:** Open a focused branch from `main`, preserve strict single-user ownership and cookie/CSRF protections, keep database changes inside Alembic batch migrations, and verify all backend (`unittest`), frontend (`vitest`, `oxlint`, `vite build`), and SQLite (`sqlite_maintenance.py --verify-only`) checks before proposing changes. Never commit `.env` files, SQLite databases, backups, `model_cache/`, or uploaded files in `storage/`.
- **License:** Released under the [MIT License](LICENSE) (`Copyright (c) 2026 rvgparab`).
