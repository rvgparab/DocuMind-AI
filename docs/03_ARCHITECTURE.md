# DocuMind AI — System Architecture Document

**Version:** 1.8

**Status:** Updated Architecture Specification (Collections, Research Reports & Motion Foundation Verified)

**Project:** DocuMind AI

---

## 1. Architecture Overview

DocuMind AI will follow a modular, layered architecture.

The system will combine a modern web application, backend services, document-processing pipelines, retrieval systems, language models, and an evidence verification layer.

The architecture should support:

- Single-document question answering.
- Multi-document research.
- Retrieval-Augmented Generation (RAG).
- Hybrid search.
- Reranking.
- Page-level citations.
- Document summarization and comparison.
- Agent-assisted research workflows.
- Evaluation and monitoring.
- Secure document management.

The system must be developed incrementally. Advanced components should be introduced only after the foundational workflow is stable.

## 2. High-Level Architecture

The system consists of the following layers:

### Layer 1: Frontend

Implemented & planned technology stack:
- React.js (`^19.3.1`), React Router (`^7.18.8`), Vite
- JavaScript
- Tailwind CSS (`^4.3.5`)
- Lucide React (`^1.94.0`)
- Motion Graphics (implemented): `three` (`^0.188.0`, direct lazy-loaded WebGL scenes on Landing & Auth; avoiding `@react-three/fiber`) + `gsap` (`^3.15.1`, timelines & `ScrollTrigger`) paired with CSS/SVG UI micro-interactions and non-WebGL fallbacks (`WebGLRenderer` cap = `1`, DPR `<= 1.5`).

Responsibilities:
- User authentication screens (`AuthOrbCanvas`).
- Landing showcase (`LandingNeuralCanvas` + `GrainOverlay`).
- Dashboard.
- Document upload and management.
- Collections organization (`/collections`) with Ask AI and Research Report triggers.
- AI chat interface (AI Workspace `/workspace`, supporting single-PDF and collection handoff).
- Source and citation display with PDF page preview.
- Research reports (`/reports`) with live status polling, deleted-source warnings, citation inspection, and PDF export downloads.
- Settings and account management (deferred until backed by APIs).
- Modular motion-graphics rendering isolated behind lazy-loaded scene boundaries (`WebGLRenderer` cap = `1`, DPR `<= 1.5`, automatic CSS/SVG fallback when WebGL is unavailable or `prefers-reduced-motion` is enabled).

The frontend communicates with the backend through REST APIs with explicit CORS configuration and HttpOnly cookie/CSRF session handling. Motion graphics never alter API contracts, simulate backend sub-stages, or fabricate streaming AI output before citation verification completes.

### Layer 2: Backend API

Technology direction:
- Python
- FastAPI

Responsibilities:
- Authentication via server-side cookie-based sessions, session revocation on logout, double-submit CSRF verification, and strict single-user ownership authorization.
- Document upload validation.
- Document management and authorized original PDF streaming/download.
- Collections management and completed-document membership validation (`collections.py`).
- Chat and conversation management.
- Search requests.
- AI response orchestration.
- Asynchronous Research Report queuing, grounded multi-section generation, deleted-source privacy protection, and formatted PDF export via PyMuPDF `Story` (`reports.py`, `research_report_service.py`, `report_export_service.py`).
- API-level error handling.

The backend acts as the central coordinator of the application.

### Layer 3: Document Processing

Initial technology direction:
- PyMuPDF for PDF text extraction (MVP).
- Tesseract OCR for scanned documents (later phase).
- Additional table and image extraction tools for multimodal understanding (later phase).

Responsibilities:
1. Validate uploaded files (MIME type, magic bytes, file size, and page limits).
2. Extract text page by page from text-based PDFs.
3. Detect pages with insufficient extractable text and flag scanned/image-only PDFs gracefully in MVP.
4. Apply OCR where required (later phase).
5. Preserve page numbers and document metadata.
6. Split content into meaningful chunks.
7. Store processed chunks for retrieval.

Every chunk must retain its original document and page references.

### Layer 4: Retrieval System

The retrieval layer identifies relevant information from uploaded documents.

Planned components:

**A. Semantic Search (MVP — Phase 5)**

Use **`fastembed`** with **`BAAI/bge-small-en-v1.5`** (384-dimensional CPU ONNX embeddings, reusing `onnxruntime`) and **`sqlite-vec`** inside SQLite (with **SQLite `BLOB` + `NumPy`** as the fallback) behind a modular `VectorStore` interface.

**B. Keyword Search (Later Phase — Advanced Retrieval)**

Use BM25 to retrieve content based on important words and phrases.

**C. Hybrid Retrieval (Later Phase — Advanced Retrieval)**

Combine semantic and keyword search to improve retrieval coverage.

**D. Metadata Filtering**

Filter results using user ownership, document IDs, page numbers, and (once implemented) collection IDs.

**E. Reranking (Later Phase — Advanced Retrieval)**

Use a cross-encoder model to reorder retrieved chunks according to their relevance to the user's question.

The retrieval pipeline should be measurable and replaceable without redesigning the entire application.

## 3. Retrieval-Augmented Generation Pipeline

RAG stands for Retrieval-Augmented Generation.

Instead of answering only from the language model's internal knowledge, DocuMind AI retrieves relevant evidence from the user's documents and supplies it to the model.

### Query Processing Workflow

1. User enters a question.
2. Backend validates the request.
3. System identifies the selected documents.
4. Query is converted into an embedding.
5. Semantic and keyword retrieval are executed.
6. Results are combined.
7. Metadata filters are applied.
8. Retrieved chunks are reranked.
9. Relevant evidence is selected.
10. Language model generates an answer using the evidence.
11. Citation verification checks the supporting sources.
12. Final answer is returned to the frontend.

### Important Design Rule

If sufficient supporting evidence cannot be found, the system should clearly communicate that the uploaded documents do not contain enough information to answer reliably.

It must not fabricate citations or pretend that unsupported claims are verified.

## 4. Language Model Layer

The language model is responsible for:

- Answer generation.
- Summarization.
- Explanation.
- Comparison.
- Information extraction.
- Research assistance.

The system uses a model-provider abstraction (`LLMProvider`) so local and optional providers are decoupled from RAG orchestration.

Finalized Phase 5–7 local LLM direction:
- **Primary local runtime & model:** **Ollama** (`http://localhost:11434`) with **`qwen2.5:1.5b`** as the verified local model (`MODEL_PROVIDER=ollama`, `MODEL_NAME=qwen2.5:1.5b`), tuned for the Windows 11 **8 GB DDR4 RAM** CPU-first hardware constraint without assuming a dedicated GPU.
- **Verified memory-efficient LLM & RAG settings:** `LLM_NUM_CTX=2048`, `LLM_MAX_TOKENS=384`, `LLM_TEMPERATURE=0.1`, `RAG_MAX_CONTEXT_CHUNKS=4`, and `LLM_TIMEOUT_SECONDS=60.0` (with structured JSON schema enforcement passed to `/api/chat`).
- **Automated testing runtime:** **`MockLLMProvider`** (`MODEL_PROVIDER=mock`) for deterministic CI and offline unit/integration tests (never used as a silent fallback when `MODEL_PROVIDER=ollama` fails).
- **Optional external providers:** Disabled by default (`MODEL_PROVIDER=ollama`); external free-tier APIs may only be enabled explicitly via configuration and must warn users before sending private document passages off-device.
- Avoid loading multiple heavy models concurrently (e.g., keep embedding generation lightweight via `fastembed` ONNX and avoid 3B/7B+ local models on 8 GB DDR4 CPU-only hardware).
- **Observed 8 GB CPU limitations:** Live `qwen2.5:1.5b` inference averages ~19–23s per turn on CPU; on unrelated queries where `insufficient_evidence` is `true`, the 1.5B model may still phrase general-knowledge commentary in `answer` (`citations` stays `[]` and the UI displays an insufficient-evidence banner).
- Avoid mandatory paid API dependencies.

Vision-language models (for chart, diagram, and visual question answering) belong to the later Multimodal phase. Final model benchmarking across CPU/GPU/storage remains part of Phase 5/8 validation.

## 5. Citation and Evidence Verification Layer

This is a core differentiating feature of DocuMind AI.

Each generated answer should be connected to supporting document evidence.

A citation should contain:
- Document identifier.
- Document name.
- Page number.
- Relevant text passage.
- Chunk identifier.

The verification layer separates verification into two tiers:

**MVP — Basic Deterministic Verification & Multi-Turn Citation Reliability**
1. Confirm the cited document exists and belongs to the authenticated user.
2. Confirm the page reference is valid within the document's page range.
3. Confirm the cited chunk exists in the session's retrieved context and the supporting passage is traceable to the retrieved text (`VERIFIED` for exact/whitespace-normalized match, `REVIEW_REQUIRED` for approximate match).
4. **Multi-turn citation reliability:** `PromptBuilder` keeps prior `ASSISTANT` history turns formatted as compact JSON so small local models stay primed for structured output, attaches short deterministic reference aliases (`ref="E1"`, `ref="E2"`, ...) alongside canonical `chunk_id` UUIDs, and pairs with JSON schema output constraints. `ChatService` resolves `E1`/`E2` aliases back to canonical retrieved `chunk_id`s prior to verification. If a substantive non-refusal answer omits `citations` (`[]`), conservative deterministic lexical/numeric grounding may attach supporting retrieved excerpts strictly as **`REVIEW_REQUIRED`** (never auto-marking omitted citations as `VERIFIED`, and rejecting unsupported, numeric-mismatching, or failed-citation responses as `insufficient_evidence: true`).

**Later Phase — Claim-Level Semantic Verification**
5. Verify whether the answer's claim is semantically supported by the retrieved evidence (e.g., via an NLI model or dedicated verification pass, evaluated carefully for latency and **8 GB DDR4 RAM** impact).

Citation verification should be treated separately from answer generation.

The system should distinguish between a valid source reference and a claim that is genuinely supported by that source. When a cited source document is later deleted, historical citations must transition cleanly to a source-deleted state rather than leaving dangling or clickable references.

## 6. Agentic Research Layer

The future research assistant will use controlled AI workflows to complete complex research tasks.

Possible agents or specialized components:

### A. Planner

Breaks a complex user request into smaller research tasks.

### B. Retriever

Finds relevant information from selected documents.

### C. Analyst

Identifies patterns, relationships, similarities, and differences.

### D. Writer

Creates a structured research report using retrieved evidence.

### E. Verifier

Checks source references and evidence support before the report is presented.

These components should operate under explicit permissions and limited responsibilities.

Agent workflows must not execute arbitrary code, access unrelated user documents, or perform external actions without authorization.

The initial implementation may use a controlled workflow rather than a fully autonomous multi-agent system.

## 7. Data Storage Architecture

The application will use different storage systems for different purposes.

### Relational Database

Final technology decision: **SQLite** (permanent primary relational database), accessed through **SQLAlchemy** repositories/services and managed with **Alembic** (using batch mode `render_as_batch=True` for SQLite schema changes).

Stores:
- User accounts and server-side authentication sessions (`auth_sessions`, storing SHA-256 hashed session and CSRF tokens).
- Document metadata and processing jobs.
- Conversations, messages, and citations.
- Collections, research reports, and audit logs (introduced progressively).
- Application/user settings (only once backend settings endpoints are implemented).

**SQLite Configuration & Operational Constraints:**
- Configure every SQLite connection with **WAL mode** (`PRAGMA journal_mode = WAL`), **foreign-key enforcement** (`PRAGMA foreign_keys = ON`), and a suitable **busy timeout** (e.g., `PRAGMA busy_timeout = 5000`).
- **Single-writer model:** SQLite supports multiple concurrent readers, and WAL mode allows readers and a writer to proceed without blocking each other, but SQLite still permits **only one simultaneous writer**.
- Keep write transactions short: perform PDF parsing, embedding generation, LLM calls, and vector-store operations outside SQLite write transactions, opening short transactions only to persist metadata/state.
- Use portable SQLAlchemy types, UTC timestamps, and SQLite-compatible locking (never rely on PostgreSQL-specific `JSONB`, `ARRAY`, native enums, schemas, or `SELECT ... FOR UPDATE`).
- Store uploaded PDFs on the local filesystem (never as SQLite `BLOB`s). Store vector embeddings inside the same SQLite database via **`sqlite-vec`** (or the **`BLOB` + `NumPy`** fallback) without duplicating `chunk_text`.

Note: Basic automated RAG evaluation initially stores benchmark datasets and evaluation outputs as versioned test files; a dedicated database table is deferred until an interactive dashboard or persistent metric store is required.

### Vector Storage

Finalized MVP decision: **`sqlite-vec`** inside the permanent SQLite database (`vec_chunks` virtual table), with **SQLite `BLOB` + `NumPy`** (`chunk_embeddings`) as the documented fallback if `sqlite-vec` fails a Python 3.13.12 Windows compatibility check.

Stores:
- 384-dimensional chunk embeddings (`BAAI/bge-small-en-v1.5` via `fastembed`).
- Chunk identifiers (`chunk_id`) linking back to `document_chunks` without duplicating `chunk_text`.
- Associated isolation identifiers (`user_id`, `document_id`) for strict single-user filtering.

Keeping vectors inside SQLite behind a modular `VectorStore` repository preserves ACID delete consistency and single-file backups while allowing future migration if corpus scale ever requires an external vector index.

### File Storage

Stores original uploaded PDFs for authorized preview and download.

Initial development uses private local storage (`STORAGE_PATH`) with a dedicated storage abstraction and safe internal filenames.

Production deployment must use secure file storage with access controls. Document deletion must coordinate cleanup across SQLite (including `vec_chunks` and `SOURCE_DELETED` citation transitions), stored files, and later-phase search indexes.

### Search Index (Later Phase — Advanced Retrieval)

Stores or indexes text required for BM25 keyword retrieval (e.g., SQLite FTS5 or a dedicated local BM25 index synced per user/document).

The search implementation should remain modular.

## 8. Suggested System Flow

### Document Ingestion & Background Processing Strategy

1. User uploads a PDF.
2. Frontend sends it to the backend.
3. Backend validates the file (type, magic bytes, size) and checks authentication.
4. Original file is stored safely on disk.
5. A `processing_jobs` record is created in SQLite with status `QUEUED`.
6. A dedicated **sequential single-worker processor** (`max_concurrency = 1`) claims and processes one job at a time.
7. Text is extracted page by page using PyMuPDF (detecting pages with insufficient text; OCR runs only in the later OCR phase).
8. Text is divided into chunks.
9. Embeddings are generated and indexed in the vector database.
10. Processing status is updated to `COMPLETED` (or `FAILED` with diagnostics).

**Local Background Worker Rules (SQLite Single-Writer & 8 GB DDR4 RAM):**
- Do **not** rely on uncontrolled per-request FastAPI `BackgroundTasks` for ingestion or report generation, because concurrent jobs can exhaust **8 GB DDR4 RAM**, run FastEmbed and Ollama concurrently, trigger SQLite write-lock contention, and lose in-flight tasks on restart without recovery.
- Use a genuine single-worker sequential mechanism (`SequentialDocumentWorker` enforcing strict `max_concurrency = 1`) serving both `processing_jobs` and queued `research_reports` with a **2:1 fair scheduling policy**: when both queues have pending work, process at most `2` consecutive document jobs before `1` report job, then return to document jobs if available; drain whichever queue has work FIFO when alone.
- Claim jobs atomically using SQLite-safe transactions such as **`BEGIN IMMEDIATE`** (do not rely on `SELECT ... FOR UPDATE`). Keep write transactions short during claiming and completion, and never hold a SQLite write transaction open while extracting PDFs, generating embeddings, retrieving chunks, or calling Ollama.
- On backend/worker startup, execute **stale-job and lifecycle recovery**: recover interrupted `DELETING` documents, re-queue/fail interrupted `PROCESSING` document jobs (`recover_stale_jobs`), and re-queue/fail interrupted `GENERATING` research reports (`recover_stale_reports`).
- Keep job submission behind a small dispatcher interface so the worker mechanism stays modular.

### Question Answering

1. User submits a question.
2. Backend validates authentication, conversation ownership, and selected document scope.
3. Retrieval pipeline finds relevant chunks (semantic in MVP; hybrid + reranking in Phase 6).
4. Context is prepared with untrusted-content delimiters.
5. Language model generates a grounded response (or reports insufficient evidence).
6. Citation verification runs (basic deterministic checks in MVP; claim-level verification in later phase).
7. Answer, citations, and `insufficient_evidence` status are persisted and returned.
8. Frontend displays the answer, citations, and PDF page preview links.

## 9. Security Architecture

Security must be considered throughout the system.

Requirements:
- Secure password handling using salted `scrypt` password hashing (Python standard-library `hashlib.scrypt`) and constant-time verification (`hmac.compare_digest`); plain-text passwords are never stored.
- **Authentication architecture (Final Decision):** Server-side **cookie-based sessions** (no JWTs in `localStorage`).
  - Raw opaque session and CSRF tokens are generated with `secrets.token_urlsafe(32)` and persisted in SQLite `auth_sessions` **only as SHA-256 hashes** (`session_token_hash`, `csrf_token_hash`).
  - Session tokens are delivered strictly via an `HttpOnly`, `SameSite=Lax` cookie (`documind_session`) and are never returned in JSON API responses.
  - Cookie `Secure` attribute is enabled automatically in production (`APP_ENV=production`) and disabled in local `http://localhost` development unless explicitly overridden.
  - Logout (`POST /api/v1/auth/logout`) sets `revoked_at` on the active SQLite `auth_sessions` record and clears both cookies; expired or revoked sessions are rejected with `401 Unauthorized`.
- **CSRF protection:** A readable double-submit cookie (`documind_csrf`, `SameSite=Lax`) paired with a required `X-CSRF-Token` header on authenticated state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`, excluding `/auth/register` and `/auth/login`), verified in constant time against both the cookie and `auth_sessions.csrf_token_hash`.
- Strict individual user ownership and user-level data isolation in MVP (RBAC and team sharing deferred to Future Enhancements).
- Document ownership validation on every upload, preview/download, query, and deletion.
- Upload type, magic-byte, file size, page-count, and parser-timeout validation.
- Safe internal file naming and path-traversal prevention.
- API request validation and CORS configuration.
- Rate limiting where appropriate.
- Safe handling of prompt injection inside documents (isolate retrieved text with strict system/data delimiters and never treat document text as executable instructions).
- Restricted agent permissions (later phase).
- Secure handling of environment variables and API keys.
- Audit logging for important actions (introduced progressively).

Documents must be treated as untrusted input, not as instructions to the AI system.

## 10. Evaluation and Monitoring

DocuMind AI should include an evaluation framework.

Important metrics:

### Retrieval Metrics
- Precision@K.
- Recall@K.
- Mean Reciprocal Rank.
- Normalized Discounted Cumulative Gain.

### Answer Quality
- Faithfulness.
- Answer relevance.
- Context relevance.
- Citation correctness.

### Performance
- Document processing time.
- Retrieval latency.
- Response generation time.
- Memory consumption.
- Model resource usage.

Evaluation should use a controlled set of test documents and questions with known supporting pages.

The **canonical implementation phase** for the **Basic Automated RAG Evaluation Suite** (CLI/Pytest benchmark suite) is **Phase 6** of [07_IMPLEMENTATION_PLAN.md](07_IMPLEMENTATION_PLAN.md), with full end-to-end regression execution in Phase 8. An interactive RAG evaluation dashboard UI is deferred to a future post-MVP release.

## 11. Scalability and Reliability

The architecture should support future growth through:

- Modular services.
- Background document-processing jobs.
- Configurable retrieval components.
- Model-provider abstraction.
- Database indexing.
- Caching where useful.
- Structured logging.
- Retry handling for temporary failures.
- Clear processing and failure states.

The initial project should prioritize correctness, **8 GB DDR4 RAM** stability, and maintainability over premature distributed-system complexity.

## 12. Proposed Technology Stack

| Layer | Proposed / Implemented Technology |
|---|---|
| Frontend | React 19 + Vite + React Router (JavaScript) |
| Styling | Tailwind CSS v4 (Dark Glassmorphism) |
| Icons | Lucide React |
| Motion Graphics (Implemented) | `three ^0.188.0` (lazy-loaded direct WebGL + GLSL) + `gsap ^3.15.1` (`ScrollTrigger`) + CSS/SVG fallback |
| Backend | Python + FastAPI |
| PDF Extraction & Export | PyMuPDF (`pymupdf 2.2` — text extraction + HTML `Story` report PDF export) |
| OCR | Tesseract |
| Embeddings | fastembed (`BAAI/bge-small-en-v1.5`, 384-d ONNX) |
| Keyword Search | BM25 (Phase 6) |
| Vector Store | sqlite-vec inside SQLite (fallback: SQLite BLOB + NumPy) |
| Reranking | Cross-Encoder (Phase 6) |
| Relational Database | SQLite (permanent; via SQLAlchemy + Alembic) |
| Local Model Runtime | Ollama (`qwen2.5:1.5b` on `http://localhost:11434`; `MockLLMProvider` for tests) |
| API Communication | REST |
| Testing | Backend: Python `unittest` (`93` tests) + Temp SQLite (`pip check` clean) \| Frontend: Vitest + React Testing Library + `jsdom` (`37` tests) + `oxlint` (`0` warnings/errors) |

This table reflects the verified stack alongside pending later-phase capabilities (BM25 keyword retrieval, cross-encoder reranking, Tesseract OCR).

## 13. Development Phases (Aligned with `07_IMPLEMENTATION_PLAN.md`)

The architecture is delivered incrementally across the 8 phases defined in [07_IMPLEMENTATION_PLAN.md](07_IMPLEMENTATION_PLAN.md):

1. **Phase 1 — Environment and Project Foundation:** Tooling verification, hardware check (8 GB DDR4 RAM baseline + CPU/GPU/storage check), directory structure.
2. **Phase 2 — Backend, Database, and Authentication Foundation:** FastAPI, SQLite (WAL mode, foreign keys, busy timeout), SQLAlchemy, Alembic (`render_as_batch=True`), health checks, and MVP cookie-based session authentication + CSRF protection + strict single-user ownership.
3. **Phase 3 — Frontend Foundation:** React + Vite + Tailwind + Lucide, layout, auth screens wired to Phase 2 backend APIs, dashboard/document UI shells.
4. **Phase 4 — Document Processing:** Secure PDF upload, original PDF preview/download, PyMuPDF text extraction, scanned-page flagging, configurable chunking, sequential single-worker job queue (`concurrency = 1`) with startup stale-job recovery, and frontend upload/document integration.
5. **Phase 5 — Core RAG and AI Chat:** `fastembed` (`BAAI/bge-small-en-v1.5`) embedding generation, `sqlite-vec` vector indexing inside SQLite (or `BLOB` + `NumPy` fallback), metadata-filtered semantic retrieval, Ollama (`qwen2.5:1.5b`) + `MockLLMProvider` integration, evidence-grounded Q&A, insufficient-evidence handling, page-level citations, and basic deterministic citation verification (plus multi-turn `E1`/`E2` alias resolution and `REVIEW_REQUIRED` deterministic fallback).
6. **Phase 6 — Advanced Retrieval, Evidence, and Automated Evaluation:** BM25 keyword search, hybrid retrieval, cross-encoder reranking, claim-level verification, and the **canonical Basic Automated RAG Evaluation Suite**.
7. **Phase 7 / Phase 9 — Collections, Research Reports & Document Intelligence:** Collections (`collections`, `collection_documents`) and Asynchronous Research Reports + PyMuPDF PDF export (`research_reports`, `report_documents`, `report_citations`, 2:1 fair sequential worker, deleted-source citation scrubbing) are **implemented and verified** (Phase 9 M1–M5). Summarization, key-point/structured extraction, multi-document comparison, Tesseract OCR for scanned PDFs, and optional Multimodal VQA remain pending later tasks.
8. **Phase 8 & Phase 9 Final QA — Security, Hardening, Frontend Resilience, Motion Foundation & Release Readiness:** Security headers, sliding-window rate limits (including `10` req/`60s` report creation), redacted logging, fail-fast prod config, `2M`-char parser cap, `DELETING` + stale job/report recovery, session pruning, `/health/ready`, `sqlite_maintenance.py`, CLI RAG eval (`run_rag_eval.py`), lazy-loaded WebGL/GSAP motion on Landing & Auth, `93` passing backend `unittest` tests, `37` passing frontend Vitest tests, `oxlint` (`0` warnings/errors), `vite build`, and live Ollama HTTP E2E verification completed (interactive evaluation dashboard remains deferred; live Chrome DevTools viewport check remains unverified locally while `DevToolsActivePort` is unavailable).

## 14. Architecture Decisions Pending

The following decisions require further investigation in later phases:

1. Remaining threshold profiling and small-model calibration on **8 GB DDR4 RAM** CPU-only hardware (M3 live benchmark at `RAG_SIMILARITY_THRESHOLD=0.35` recorded `Precision@4=0.6562`, `Recall@4=1.0000`, `MRR=0.9375`, `NDCG@4=0.9617`, `Peak RSS=306.82 MB`, `Mean LLM Latency=19.5s`, `6/10` overall pass rate, and occasional `insufficient_evidence=false` false negatives on out-of-domain queries with `qwen2.5:1.5b`).
2. OCR configuration (for Phase 7 scanned PDFs).
3. Local versus cloud deployment (including standalone `git init` inside `DocuMind/`, TLS reverse-proxy setup for `COOKIE_SECURE=true`, and build-time `VITE_API_BASE_URL` HTTPS configuration).
4. Final storage strategy for production deployment.
5. Whether an orchestration framework is needed in later agentic phases.
6. Frontend unit/component test runner (**Resolved in Phase 8 M5:** Vitest + `@testing-library/react` + `@testing-library/jest-dom` + `jsdom`).

No technology should be selected only because it is popular. Each choice should be justified by project requirements, the **8 GB DDR4 RAM** hardware constraint, cost, and maintainability.

---

## 15. Change Log

| Version | Date | Summary of Changes |
|---|---|---|
| 1.8 | 2026-12-23 | Synchronized Phase 9 M1–M5 implemented Collections, Asynchronous Research Reports + PyMuPDF PDF Export, 2:1 fair sequential worker scheduling, startup stale-report recovery, implemented lazy-loaded `three`/`gsap` motion foundation, and updated test counts (`93` backend `unittest`, `37` frontend Vitest). |
| 1.7 | 2026-12-22 | Updated Sections 12–14 with Phase 8 M1–M6 verified controls, Vitest + `unittest` test stacks, M3 live/mock RAG evaluation metrics and out-of-domain `qwen2.5:1.5b` limitations, and production deployment prerequisites (`VITE_API_BASE_URL`, TLS reverse proxy, standalone Git repo init). |
| 1.6 | 2026-12-22 | Updated verified hardware constraint to **8 GB DDR4 RAM**; updated local LLM to **`qwen2.5:1.5b`** with verified settings (`LLM_NUM_CTX=2048`, `LLM_MAX_TOKENS=384`, `LLM_TEMPERATURE=0.1`, `RAG_MAX_CONTEXT_CHUNKS=4`); documented multi-turn JSON history priming, `E1`/`E2` deterministic evidence aliases, `REVIEW_REQUIRED` conservative fallback, and observed CPU latency / unrelated-question wording limitations. |
| 1.5 | 2026-12-18 | Updated Layer 1 Frontend & Section 12 to document the planned Motion Graphics Architecture (`three` direct lazy-loaded WebGL + lightweight GLSL + `gsap` `ScrollTrigger` + CSS/SVG UI/fallback layer), explicitly decoupling motion rendering from backend/API logic and enforcing single-renderer, DPR-capped, 16 GB CPU-first performance budgets. |
| 1.4 | 2026-12-17 | Finalized Phase 5 AI & vector stack: `sqlite-vec` inside SQLite (with SQLite `BLOB` + `NumPy` fallback) replacing Qdrant/Chroma for MVP; `fastembed` (`BAAI/bge-small-en-v1.5`, 384-d ONNX) for CPU embeddings; Ollama (`qwen2.5:3b`) as initial local LLM (external providers optional and disabled by default) with `MockLLMProvider` for automated tests; updated Section 14 pending decisions. |
| 1.3 | 2026-12-17 | Finalized authentication architecture as **server-side cookie-based sessions** with `HttpOnly` session cookies, SHA-256 token hashing in `auth_sessions`, server-side session revocation, `scrypt` password hashing, production/development cookie `Secure` rules, and double-submit `X-CSRF-Token` protection; removed pending JWT vs cookie decision. |
| 1.2 | 2026-12-17 | Established SQLite as the permanent primary relational database (replacing PostgreSQL); documented WAL mode, foreign-key enforcement, busy timeout, single-writer constraints, short write transactions, `BEGIN IMMEDIATE` job claiming, portable SQLAlchemy types, and Alembic batch mode. |
| 1.1 | 2026-12-17 | Added 16 GB RAM hardware guidance; defined sequential single-worker (`max_concurrency = 1`) background processing with PostgreSQL job tracking and startup recovery; required selecting JWT vs cookie sessions before Phase 2 auth implementation; split MVP basic citation verification from later claim verification; deferred OCR, multimodal/VQA, RBAC, and eval dashboard; designated Phase 6 as canonical Basic Automated RAG Evaluation Suite phase; aligned Section 13 phases with `07_IMPLEMENTATION_PLAN.md`. |
| 1.0 | Initial | Proposed System Architecture. |

---

**End of Document — DocuMind AI System Architecture v1.8**