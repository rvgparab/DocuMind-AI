# DocuMind AI — Implementation Plan

**Version:** 1.8

**Status:** Phases 1–5 + Phase 8 M1–M6 + Phase 9 M1–M6 (Collections, Research Reports + PDF Export, Motion Foundation) Verified (OCR & Hybrid/Reranking Pending)

**Project:** DocuMind AI

---

## 1. Implementation Strategy

DocuMind AI will be developed using an incremental, milestone-based approach.

The project aims to become an advanced AI document intelligence platform. However, development will begin with a reliable foundation and gradually introduce advanced capabilities.

The development strategy follows these principles:

- Build the foundation before advanced AI features.
- Implement one major module at a time in strict dependency order (backend auth and APIs before protected frontend integration).
- Test each module before integration.
- Maintain the approved architecture and **8 GB DDR4 RAM** CPU-first hardware constraints.
- Use free and open-source technologies wherever practical.
- Use AI coding agents to accelerate development while understanding the generated code.
- Avoid unnecessary complexity during early development.

## 2. Development Phases Overview

The project will be divided into eight phases (aligned with Section 13 of [03_ARCHITECTURE.md](03_ARCHITECTURE.md)).

| Phase | Name | Priority |
|---|---|---|
| 1 | Environment and Project Foundation | Critical |
| 2 | Backend, Database and Authentication Foundation | Critical |
| 3 | Frontend Foundation | Critical |
| 4 | Document Processing and Storage | Critical |
| 5 | Core RAG and AI Chat | Critical |
| 6 | Advanced Retrieval, Evidence and Automated Evaluation | High |
| 7 | Document Intelligence, OCR, Collections and Research Agents | High |
| 8 | Regression Evaluation, Security and Deployment | High |

---

## 3. Phase 1 — Environment and Project Foundation

### Objective

Prepare the development environment and create a clean project structure.

### Tasks

- [x] Verify Windows 11 development environment (**8 GB DDR4 RAM** DDR4 baseline verified).
- [x] Check CPU, GPU and available disk space before choosing local AI models (`qwen2.5:1.5b` selected for 8 GB CPU-first).
- [x] Verify Python installation (Python `3.13.12` active with root `.venv` and `sqlite3`).
- [x] Verify Node.js and npm.
- [x] Verify Git installation and initialize a dedicated local Git repository inside `DocuMind/` (`git init -b main`, unstaged working tree without remote push).
- [x] Set up the project folder structure (`backend/` with `data/`, `storage/`, and Vite-scaffolded `frontend/`).
- [x] Configure environment variables and `.env.example` templates.
- [x] Create top-level project README (`README.md`).
- [x] Configure `.gitignore` (excluding `.env`, `storage/`, `model_cache/`, and SQLite `*.db`, `*.db-wal`, `*.db-shm` files).
- [x] Create maintained `backend/requirements.txt` and `frontend/package.json`.

### Completion Criteria

- Development tools are installed and working.
- Project folders are organized.
- Git repository is initialized.
- Frontend and backend can be started independently.
- No credentials are committed to Git.

---

## 4. Phase 2 — Backend, Database and Authentication Foundation

### Objective

Create the backend service, establish reliable database connectivity, and implement MVP authentication and user ownership before building protected frontend workflows.

### Tasks

- [x] Configure server-side cookie-based session authentication (`HttpOnly` `documind_session` cookie, `documind_csrf` + `X-CSRF-Token` double-submit CSRF protection, SHA-256 token hashing in `auth_sessions`, dev/prod `Secure` cookie rules).
- [x] Set up FastAPI and CORS configuration (`allow_credentials=True`).
- [x] Create modular backend structure.
- [x] Configure application settings.
- [x] Configure local SQLite database connection with SQLAlchemy (enabling WAL mode, `PRAGMA foreign_keys = ON` on every connection, and `busy_timeout`).
- [x] Integrate SQLAlchemy with portable column types (no PostgreSQL-specific `JSONB`, `UUID`, `ARRAY`, or native enum types) and UTC timestamps.
- [x] Initialize Alembic (`alembic init`, configure `alembic.ini` and `env.py` with `render_as_batch=True` and explicit constraint naming conventions for SQLite).
- [x] Create initial authentication models (`users`, `auth_sessions`) first, followed by document and chat MVP models (`documents`, `document_pages`, `document_chunks`, `conversations`, `conversation_documents`, `messages`, `citations`, `processing_jobs`) in their corresponding phases.
- [x] Implement database session management and repository/service boundaries keeping write transactions short.
- [x] Implement salted `scrypt` password hashing and MVP authentication endpoints (`/auth/register`, `/auth/login`, `/auth/logout` with server-side session revocation, `/auth/me`).
- [x] Implement strict single-user ownership dependencies and CSRF protection on state-changing routes (email password reset and RBAC remain deferred).
- [x] Add health-check endpoints (`/health`, `/health/ready`).
- [x] Add structured error handling (`error_code` envelope).
- [x] Add backend, SQLite integrity/migration, CSRF, ownership, and authentication tests.

### Completion Criteria

- FastAPI application starts successfully.
- SQLite database is created and passes WAL mode, foreign-key enforcement, and `PRAGMA integrity_check` verification.
- Initial Alembic batch migrations execute cleanly.
- Health endpoints return expected results.
- Registration, login, logout invalidation, and `/auth/me` pass automated tests.

---

## 5. Phase 3 — Frontend Foundation

### Objective

Create the user interface shell, connect authentication to Phase 2 backend APIs, and prepare document screens for Phase 4 integration.

### Tasks

- [x] Set up React using Vite (JavaScript template).
- [x] Install and configure Tailwind CSS.
- [x] Install and configure Lucide React.
- [x] Configure client-side routing and API client base configuration.
- [x] Create reusable UI components.
- [x] Create application layout and collapsible navigation sidebar (progressively enabling sections as backend modules arrive).
- [x] Build landing page.
- [x] Build login and registration pages and wire them to Phase 2 `/auth/*` APIs (Forgot Password deferred).
- [x] Build dashboard shell and document management UI shells (wired to real document APIs in Phase 4).
- [x] Implement loading, empty and error states.
- [x] Set up Vitest + `@testing-library/react` + `@testing-library/jest-dom` + `jsdom` (Phase 8 M5 -> expanded in Phase 9) and verify `37` component, motion, and accessibility tests across `9` files.

### Completion Criteria

- Frontend application runs successfully.
- Navigation and protected route redirects work.
- Login and registration work end-to-end against Phase 2 backend APIs.
- Reusable UI components and layout shells are established.

---

## 6. Phase 4 — Document Processing and Storage

### Objective

Allow authenticated users to upload text-based PDFs, view/download original files, process them sequentially within **8 GB DDR4 RAM** limits, and manage document deletion cleanly.

### Tasks

- [x] Implement secure PDF upload (`POST /documents/upload` returning `202 Accepted`).
- [x] Validate MIME type, magic bytes, file size, and page/extracted-character limits (`MAX_EXTRACTED_CHARS_PER_DOC=2000000`).
- [x] Store original documents safely with generated internal filenames.
- [x] Implement authorized original PDF preview/download (`GET /documents/{document_id}/file`).
- [x] Save document metadata and enforce strict owner-only access on all document endpoints.
- [x] Implement a genuine **sequential single-worker background processor (`max_concurrency = 1`)** backed by SQLite `processing_jobs` using SQLite-safe `BEGIN IMMEDIATE` atomic claiming and short write transactions.
- [x] Implement startup stale-job recovery for `processing_jobs` left in `PROCESSING` and interrupted `DELETING` documents after an unexpected restart.
- [x] Extract text page by page using PyMuPDF and preserve page numbers.
- [x] Detect pages with insufficient extractable text and surface clear scanned-PDF notices in MVP (Tesseract OCR belongs to Phase 7).
- [x] Implement text cleaning and configurable chunking.
- [x] Store extracted pages and document chunks.
- [x] Implement status polling (`UPLOADED`, `QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`) and failure/retry handling.
- [x] Implement coordinated multi-store `DELETE /documents/{document_id}` (`DELETING` status, `SOURCE_DELETED` citation transition, file and index cleanup).
- [x] Connect Phase 3 Dashboard and Document Management UI (including PDF preview/download and pagination) to Phase 4 APIs.
- [x] Test different text-based and scanned/empty PDFs plus ownership and deletion rules.

### Completion Criteria

- Users can upload supported text-based PDFs and preview/download original files.
- Document metadata, pages, and chunks are stored with preserved page numbers.
- Sequential single-worker processing and startup recovery work reliably.
- Processing status updates accurately (`QUEUED` -> `PROCESSING` -> `COMPLETED`/`FAILED`) and scanned PDFs fail/flag gracefully.
- Deleting a document cleans up SQLite, stored files, and vector index entries, and prevents broken historical citations.

---

## 7. Phase 5 — Core RAG and AI Chat *(Implemented & Verified with Phase 7 Live Ollama E2E)*

### Objective

Build the first functional AI-powered document question-answering workflow with page-level citations and basic citation verification within the **8 GB DDR4 RAM** budget.

### Tasks

- [x] Evaluate and configure a lightweight local language model suitable for **8 GB DDR4 RAM** CPU-first execution (`qwen2.5:1.5b`, `LLM_NUM_CTX=2048`, `LLM_MAX_TOKENS=384`, `LLM_TEMPERATURE=0.1`, `RAG_MAX_CONTEXT_CHUNKS=4`).
- [x] Set up the local Ollama runtime (`http://localhost:11434`) with `OllamaProvider` and `MockLLMProvider` (no silent fallback).
- [x] Select and integrate `fastembed` (`BAAI/bge-small-en-v1.5`, 384-d ONNX) and `sqlite-vec` (`vec_chunks`) inside permanent SQLite.
- [x] Generate document chunk embeddings inside the sequential ingestion pipeline.
- [x] Index document chunks with user/document metadata isolation.
- [x] Implement semantic retrieval and conversation/attachment/citation APIs (`/conversations*`, `/messages*`, `/citations*`).
- [x] Implement message storage including `insufficient_evidence` persistence.
- [x] Build AI Workspace UI (document selector, chat history, evidence/citation panel with PDF page preview links, dark glassmorphism polish) and connect to chat APIs.
- [x] Construct prompts with untrusted-document isolation delimiters (`<document_evidence>`), JSON assistant history priming, `E1`/`E2` evidence aliases, and JSON-schema constraints.
- [x] Generate evidence-grounded answers and handle insufficient evidence.
- [x] Implement **basic deterministic citation verification** (plus conservative `REVIEW_REQUIRED` deterministic server-side grounding when a supported answer omits explicit citations).
- [x] Handle deleted-source citations gracefully in conversation history (`SOURCE_DELETED`).
- [x] Verify question answering, multi-turn citations, isolation, and deletion end-to-end against live Ollama (`qwen2.5:1.5b`) and the **62-test** backend `unittest` suite (noting remaining limitations: ~19–23s CPU latency/turn and 1.5B unrelated-question wording inside `answer` while `insufficient_evidence=true`).

### Completion Criteria

- Users can select one or more processed PDFs and ask natural-language questions.
- Relevant document chunks are retrieved with strict user isolation.
- Answers are grounded in evidence and link to original PDF pages.
- Basic deterministic citation verification flags invalid/untraceable references.
- Unsupported questions return `insufficient_evidence: true` without fabricated citations.

## 8. Phase 6 — Advanced Retrieval, Evidence and Automated Evaluation

### Objective

Improve retrieval accuracy and citation reliability, and establish the **canonical Basic Automated RAG Evaluation Suite**.

### Tasks

- [ ] Implement BM25 keyword retrieval.
- [ ] Combine semantic and keyword retrieval (hybrid search).
- [ ] Implement metadata filtering.
- [ ] Add cross-encoder reranking (benchmarked against **8 GB DDR4 RAM** memory/latency limits).
- [ ] Evaluate chunking strategies and improve context selection.
- [ ] Add later-tier claim-level semantic citation verification (optional/benchmarked for **8 GB DDR4 RAM**).
- [ ] Add supporting passage display improvements.
- [x] **Implement the Basic Automated RAG Evaluation Suite (Implemented ahead of BM25/Reranking in Phase 8 M3):**
  - [x] Create a curated benchmark dataset with ground-truth supporting pages (`backend/tests/eval/benchmark_dataset.json`).
  - [x] Build a reproducible CLI/unittest automated evaluation harness (`backend/tests/eval/rag_evaluator.py`, `backend/scripts/run_rag_eval.py`) measuring retrieval relevance (Precision@K, Recall@K, MRR, NDCG), citation correctness, insufficient-evidence accuracy, and latency (`--mode mock` and `--mode live`).
  - [x] Store evaluation outputs as versioned benchmark artifacts (`backend/tests/eval/results/*.json|*.md`; interactive evaluation dashboard UI remains deferred).
- [ ] Benchmark MVP semantic retrieval vs Phase 6 hybrid + reranked retrieval.

### Completion Criteria

- Hybrid retrieval and reranking work and measurably improve retrieval quality on the benchmark dataset.
- Metadata filters and user isolation are respected.
- Claim/citation verification accurately flags unsupported or invalid references.
- Basic automated RAG evaluation runs reproducibly via CLI/Pytest.

## 9. Phase 7 — Document Intelligence, OCR, Collections and Research Agents

### Objective

Expand DocuMind AI with document organization, scanned PDF OCR, multi-document analysis, and controlled research agent workflows.

### Tasks

#### Collections *(Implemented & Verified — Phase 9 M1/M2/M4)*
- [x] Implement `collections` and `collection_documents` models and Alembic batch migration (`e0fab1871548`).
- [x] Implement Collections REST APIs (`/api/v1/collections*`) with strict ownership, `COMPLETED`-PDF validation, duplicate prevention, search, and pagination.
- [x] Build Collections UI (`/collections`), restore sidebar navigation cleanly, and integrate collection scoping into AI Workspace (`/workspace?collectionId=...`) and Research Reports (`/reports?collectionId=...`).

#### Scanned PDF OCR *(Pending)*
- [ ] Integrate Tesseract OCR for pages flagged with insufficient extractable text.
- [ ] Test scanned PDFs and update `extraction_method` (`OCR`).

#### Document Intelligence *(Pending)*
- [ ] Document summarization (`POST /documents/{id}/summarize`).
- [ ] Key-point extraction (`POST /documents/{id}/key-points`).
- [ ] Structured information extraction (`POST /documents/{id}/extract`).
- [ ] Multi-document comparison (`POST /documents/compare`).

#### Research Assistant & Structured Reports *(Implemented & Verified — Phase 9 M1/M3/M5)*
- [x] Implement `research_reports`, `report_documents`, and `report_citations` models (`e0fab1871548`) with `SOURCE_DELETED` scrubbing on document deletion.
- [x] Implement asynchronous Research Reports API (`/api/v1/reports*`, `202 Accepted`, `10` req/`60s` rate limit), 2:1 fair sequential worker integration (`max_concurrency = 1`), startup stale-report recovery, deterministic citation verification (`VERIFIED`, `REVIEW_REQUIRED`, `FAILED`, `SOURCE_DELETED`), and PyMuPDF `Story` PDF export (`/reports/{id}/export?format=pdf`).
- [x] Build Research Reports UI (`/reports`) with report builder modal (Selected PDFs or Collection), live status polling, structured reader, page citation preview jumps, deleted-source privacy banners, rename/delete modals, and real PDF downloads.

#### Extended Multimodal Milestone (Hardware-Permitting)
- [ ] Table and chart/diagram extraction.
- [ ] Explore visual question answering (VQA) if compatible with verified **8 GB DDR4 RAM** / CPU / GPU constraints.

### Completion Criteria

- Users can organize documents into collections and process scanned PDFs via OCR.
- Users can summarize and compare multiple documents with supporting evidence.
- Research workflows follow controlled, permission-restricted steps and generate cited reports.

## 10. Phase 8 — Regression Evaluation, Security and Deployment

### Objective

Verify system security, run full regression evaluations using the Phase 6 suite, tune performance for **8 GB DDR4 RAM**, and prepare deployment documentation.

### Tasks

#### Regression AI Evaluation (Phase 8 M3)
- [x] Run the Automated RAG Evaluation Suite in both `--mode mock` and `--mode live` (`Precision@4=0.6562`, `Recall@4=1.0000`, `MRR=0.9375`, `NDCG@4=0.9617`, `Peak RSS=306.82 MB`, `Mean LLM Latency=19.5s`, `6/10` live pass rate noting `qwen2.5:1.5b` out-of-domain `insufficient_evidence` caveats).

#### Security & Reliability Hardening (Phase 8 M1–M2)
- [x] Test cookie-based authentication, CSRF protection, `SecurityHeadersMiddleware` (including PDF `frame-ancestors`), thread-safe sliding-window `429` rate limits, redacted structured logging, and `APP_ENV=production` fail-fast validation.
- [x] Test strict individual user ownership and cross-user access prevention.
- [x] Test file validation (magic bytes, size, page caps, `MAX_EXTRACTED_CHARS_PER_DOC=2000000` limit) and multi-store document deletion + interrupted `DELETING` startup recovery + stale `auth_sessions` pruning.
- [x] Test prompt-injection resistance and `SOURCE_DELETED` historical preservation.
- [x] Review secret management, `.gitignore`, `.env.example`, and sanitized API error handling.

#### Performance, Frontend Resilience & Testing (Phase 8 M3–M5)
- [x] Benchmark document processing, retrieval, and model response time on the **8 GB DDR4 RAM** target hardware (`run_rag_eval.py`).
- [x] Harden frontend resilience (`ErrorBoundary`, `401` single-notice expiry sync, `429` `Retry-After` cooldowns, `AbortController` race fixes, pagination, accessibility/focus trapping, and `17` passing Vitest tests + `oxlint`).

#### Deployment Readiness & Final QA (Phase 8 M6 + Phase 9 M6)
- [x] Document WAL-safe SQLite online backup/verification (`backend/scripts/sqlite_maintenance.py`), startup checks (`/api/v1/health/ready`), root `README.md`, and local Git initialization.
- [x] Perform isolated end-to-end integration verification (`93` backend `unittest` tests, `37` frontend Vitest tests across `9` files, `oxlint` `0`/`0`, `vite build`, live HTTP + Ollama `qwen2.5:1.5b` E2E run across Collections, Reports, PDF export, and deleted-source privacy).
- [ ] Complete live interactive Chrome DevTools multi-viewport inspection (`375px` / `768px` / `1280px` / `1440px` — blocked locally while `chrome_devtools` `DevToolsActivePort` remote debugging is disabled).

### Completion Criteria

- Security and ownership isolation tests pass.
- Phase 6 automated RAG evaluation results and **8 GB DDR4 RAM** performance limits are documented.
- Application can be deployed using documented instructions and core workflows pass end to end.

---

## 11. Motion Graphics & Interaction Roadmap (Track Phases A–F)

This track upgrades DocuMind AI's visual identity to a cinematic, GPU-aware WebGL (`three`) + `gsap` + GLSL + CSS/SVG architecture built cleanly on top of the completed Phase 1–5 core application and Phase 6 AI Workspace UI. It follows Section 13 of [02_DESIGN.md](02_DESIGN.md) and preserves strict separation between **motion-graphics rendering**, **UI interaction animations**, and **future backend-dependent features**.

### Current Baseline (Implemented in Phase 9 Motion Track)
- **Installed Frontend Stack:** React `19.3.1`, React Router `7.18.8`, Vite `8.4.4`, Tailwind CSS `4.3.5`, Lucide React `1.94.0`, `three 0.188.0`, `gsap 3.15.1`.
- **Implemented Motion Layer:** `useMotionPreference.js`, `GrainOverlay.jsx`, `WebGLSceneHost.jsx`, lazy-loaded `LandingNeuralCanvas.jsx` (capped at 800 desktop / 250 mobile particles, 120 edges, DPR `<= 1.5`), lazy-loaded `AuthOrbCanvas.jsx` on Login/Register, GSAP `ScrollTrigger` hero choreography, CSS `AmbientBackdrop`, CSS 3D `IntelligenceOrb`, `.glass-card-3d`, `.btn-glow`, `.text-gradient-electric`, `.skeleton-shimmer`, `.animate-fade-up`, and full `prefers-reduced-motion` + CSS fallbacks. (`/collections`, `/workspace`, and `/reports` keep heavy WebGL disabled.)

### Track Phase A — Motion Graphics Foundation and Rendering Architecture
- **Objective:** Approve and install `three` and `gsap`, establish shared CSS + GSAP motion tokens (`gsap.matchMedia()`), and build the core reusable rendering/overlay infrastructure (`WebGLSceneHost`, `GrainOverlay`, `useMotionPreference`).
- **Likely Files:** `frontend/package.json`, `frontend/src/index.css`, `frontend/src/hooks/useMotionPreference.js` (new), `frontend/src/components/motion/WebGLSceneHost.jsx` (new), `frontend/src/components/motion/GrainOverlay.jsx` (new), `frontend/src/components/ui/MotionPrimitives.jsx` (new).
- **Technical Safeguards:** Single `WebGLRenderer` instance guarantee, `Math.min(devicePixelRatio, 1.5)`, `webglcontextlost`/`webglcontextrestored` handling, `document.hidden` frame pausing, explicit `.dispose()` cleanup, and automatic non-WebGL CSS fallback.
- **Backend/API Requirements:** None.
- **Testing & Acceptance Criteria:** Zero memory leaks on route navigation/unmount; clean CSS fallback when WebGL is disabled or `prefers-reduced-motion: reduce` is active; `npm run lint` and `npm run build` pass.

### Track Phase B — Landing Page Cinematic Experience
- **Objective:** Build a lazy-loaded (`React.lazy()`) full-screen Three.js 3D particle + neural-lattice environment (`<= 800` desktop / `<= 250` mobile particles, `<= 120` connecting edges) with a lightweight procedural GLSL fluid-gradient shader, decoupled SVG/CSS grain overlay, GSAP masked hero typography, `ScrollTrigger` section reveals, interactive 3D feature cards, and optional smooth marquee.
- **Likely Files:** `frontend/src/components/motion/LandingNeuralCanvas.jsx` (new, lazy-loaded), `frontend/src/pages/LandingPage.jsx`.
- **Dependencies:** Track Phase A (`three`, `gsap`, `WebGLSceneHost`, `GrainOverlay`).
- **Backend/API Requirements:** None.
- **Testing & Acceptance Criteria:** Main bundle stays lean via `React.lazy()` chunk splitting; smooth frame pacing on **8 GB DDR4 RAM** CPU-first laptops; crisp readability and instant CSS fallback without WebGL.

### Track Phase C — Authentication and Dashboard Motion Design
- **Objective:** Add a lazy-loaded WebGL holographic 3D `IntelligenceCore` orb + atmospheric grain/parallax behind `AuthLayout` (falling back seamlessly to the existing CSS `IntelligenceOrb`), plus GSAP staggered Dashboard KPI card entrances, subtle depth/hover interactions, Spring Pop status feedback, and real `totalDocuments` count-up without visual clutter.
- **Likely Files:** `frontend/src/components/motion/AuthOrbCanvas.jsx` (new, lazy-loaded), `frontend/src/layouts/AuthLayout.jsx`, `frontend/src/pages/DashboardPage.jsx`, `frontend/src/layouts/AppLayout.jsx`.
- **Dependencies:** Track Phase A (`WebGLSceneHost`, `gsap`, `GrainOverlay`).
- **Backend/API Requirements:** None (uses real `GET /api/v1/documents` totals).
- **Testing & Acceptance Criteria:** Auth inputs/alerts remain 100% legible and clickable; WebGL canvas disposes cleanly upon login redirect; Dashboard avoids distracting continuous backdrop loops.

### Track Phase D — AI Workspace Motion and Reactive Visuals
- **Objective:** Keep heavy WebGL disabled on `/workspace` for maximum document readability and local CPU/RAM headroom; add reactive retrieval/generation indicator (**Wave Dots** + **Search Lens** + lightweight intelligence pulse), smooth message card entrances, citation **Marker Highlight** emphasis, and polished source/mobile panel transitions.
- **Likely Files:** `frontend/src/pages/WorkspacePage.jsx`, `frontend/src/components/workspace/ChatMessageList.jsx`, `frontend/src/components/workspace/CitationsPanel.jsx`, `frontend/src/components/workspace/QuestionInput.jsx`.
- **Dependencies:** Track Phase A UI motion primitives & CSS/GSAP tokens.
- **Backend/API Requirements:**
  - **Frontend-only now:** Reactive pre-response indicator, message transitions, and citation highlight work with synchronous `POST /api/v1/conversations/{conversation_id}/messages`.
  - **Future Backend Enhancement Required for Token Streaming:** True token-by-token **AI streaming text** requires a future SSE/WebSocket endpoint emitting retrieval progress, answer deltas, and final `CitationVerifier` citations (never stream unverified citations).
- **Testing & Acceptance Criteria:** Insufficient-evidence and `SOURCE_DELETED` states stay unmistakable; zero typing latency; PDF preview jumping works cleanly.

### Track Phase E — Document Processing and Loading Experience
- **Objective:** Upgrade XHR PDF upload tracking to an SVG **Progress Ring** + animated **Striped Bar** driven by real `uploadProgress` (`0–100%`), render a **Dual Ring** + honest 4-step coarse milestone **Progress Steps** (`Uploaded -> Queued -> Processing -> Completed/Failed`), and animate upload/delete alerts smoothly.
- **Likely Files:** `frontend/src/components/documents/DocumentUploadCard.jsx`, `frontend/src/components/documents/DocumentStatusBadge.jsx`, `frontend/src/pages/DocumentsPage.jsx`.
- **Dependencies:** Track Phase A `ProgressRing` / `DualRing` primitives.
- **Backend/API Requirements:**
  - **Frontend-only now:** Real XHR byte progress (`0–100%`) and coarse polling status from `GET /api/v1/documents/{document_id}/status`.
  - **Future Backend Enhancement Required for Sub-Stage Progress:** Per-stage indicators (`Extracting -> Chunking -> Embedding -> Indexing` or `%`) require future `processing_stage` and `progress_percent` fields on `processing_jobs` and `DocumentStatusData` (never simulate sub-stages).
- **Testing & Acceptance Criteria:** Upload bytes, coarse status transitions, and scanned/corrupted `FAILED` error displays behave accurately.

### Track Phase F — Performance, Accessibility and Browser Verification
- **Objective:** Verify CPU/GPU load, browser memory stability, DPR cap (`<= 1.5`), particle bounds, `webglcontextlost` recovery, non-WebGL CSS fallback, `prefers-reduced-motion: reduce`, mobile simplification, and full interactive workflows across `/`, `/login`, `/register`, `/dashboard`, `/documents`, and `/workspace`.
- **Likely Files:** Targeted optimizations in `frontend/src/components/motion/*` and `frontend/src/index.css`.
- **Dependencies:** Track Phases A–E complete.
- **Backend/API Requirements:** None (live verification runs against existing FastAPI + Vite dev stack).
- **Testing & Acceptance Criteria:**
  - `npm run lint` (0 errors, 0 warnings) and `npm run build` succeed with lazy chunks verified.
  - Zero memory leaks or console errors across repeated route switches; full keyboard navigation and reduced-motion compliance verified.

---

## 12. Development Priority

### Must Have (MVP — Phases 1–5)

- Project setup and database foundation.
- User authentication (Register, Login, Logout invalidation, `/auth/me`) and strict individual ownership.
- Text-based PDF upload, sequential single-worker extraction, processing status, and original PDF preview/download.
- Document chunking, semantic retrieval, and multi-document AI chat.
- Page-level citations, basic deterministic citation verification, and clean deleted-source citation handling.

### Should Have (Phases 6–7)

- Hybrid retrieval (BM25 + semantic) and cross-encoder reranking.
- Claim-level semantic verification.
- Basic automated RAG evaluation suite (**Phase 6**).
- Collections, document summarization, key-point/structured extraction, and document comparison.
- Scanned PDF OCR (Tesseract).

### Advanced & Deferred Features (Phase 7+ / Future)

- Agentic research workflows and structured report generation.
- Multimodal understanding (table, chart, and diagram analysis; VQA).
- Interactive RAG evaluation dashboard UI (deferred).
- Team sharing and role-based access control / RBAC (deferred).
- Email-based password reset (deferred until email delivery is designed).

Features should be implemented according to dependencies rather than attempting all features simultaneously.

---

## 13. Testing Strategy

Each phase must include testing.

Testing categories:

- Unit testing.
- API testing.
- Database testing.
- Frontend component testing.
- Integration testing.
- End-to-end testing.
- Security testing.
- AI evaluation.

A phase should not be marked complete until its critical acceptance criteria are met.

---

## 14. Git and Progress Management

Recommended Git workflow:

- Create a feature branch for substantial features.
- Make small, focused commits.
- Use meaningful commit messages.
- Review changes before merging.
- Avoid committing secrets or generated files.
- Keep documentation synchronized with implementation.

Maintain a progress record containing:
- Current phase.
- Completed tasks.
- Pending tasks.
- Known issues.
- Decisions made.
- Next development task.

---

## 15. Project Success Criteria

DocuMind AI will be considered a successful advanced portfolio project when:

1. Users can securely upload and manage documents.
2. The system can process text-based and scanned PDFs.
3. Users can ask questions across multiple documents.
4. Answers are grounded in retrieved evidence.
5. Citations link to actual document pages.
6. Hybrid retrieval and reranking improve retrieval quality.
7. Users can summarize and compare documents.
8. Research workflows can generate cited reports.
9. AI quality is evaluated using measurable metrics.
10. Security, testing and setup documentation are available.

---

## 16. Implementation Rules

- Follow the approved architecture.
- Do not skip foundational dependencies.
- Do not implement every advanced feature in the first release.
- Test each major module independently.
- Record technical decisions.
- Keep the application modular.
- Prefer free and open-source tools where practical.
- Benchmark local models before final selection.
- Maintain beginner-friendly setup instructions.
- Do not claim unfinished functionality is complete.

---

## 17. Change Log

| Version | Date | Summary of Changes |
|---|---|---|
| 1.8 | 2026-12-23 | Synchronized Phase 9 completion: Git init & root `README.md`, implemented Motion Foundation (`three`/`gsap` Landing & Auth scenes), Collections (M1/M2/M4), Research Reports & PDF Export (M1/M3/M5), and Phase 9 M6 QA (`93` backend `unittest`, `37` frontend Vitest, `oxlint`, `vite build`, live HTTP + Ollama E2E), while keeping OCR, Document Summarization/Comparison, BM25/Reranking, and Chrome DevTools live viewport verification accurately noted as pending/unverified. |
| 1.7 | 2026-12-22 | Synchronized completed Phases 1–4 checklists, marked Automated RAG Evaluation Suite (Phase 8 M3) and Phase 8 M1–M6 Security, SQLite Lifecycle, Frontend Resilience, Vitest (`17` tests), `unittest` (`81` tests), and Live Integration Verification complete while keeping Phase 6 BM25/Reranking, Phase 7 OCR/Collections/Reports, and Motion Track A–F explicitly unchecked. |
| 1.6 | 2026-12-22 | Updated hardware constraint to verified **8 GB DDR4 RAM**; marked Phase 5 Core RAG & AI Workspace MVP tasks complete following Phase 7 live Ollama (`qwen2.5:1.5b`, `num_ctx=2048`, `max_tokens=384`, `temperature=0.1`, `rag_max_context_chunks=4`) E2E verification, multi-turn citation reliability (`E1`/`E2` aliases + `REVIEW_REQUIRED` conservative fallback), and **62 passing backend tests**; kept Phase 6 advanced RAG, Phase 7 OCR/Collections/Reports, Phase 8, and Motion Track Phases A–F unchecked. |
| 1.5 | 2026-12-18 | Upgraded Section 11 to the 6-phase Motion Graphics & Interaction Roadmap (Track Phases A–F) incorporating lazy-loaded `three` (direct WebGL scenes), `gsap` + `ScrollTrigger`, GLSL fluid gradient shaders + decoupled film grain, DPR/particle limits, WebGL context-loss/CSS fallback safeguards, and separated backend-dependent features. |
| 1.4 | 2026-12-18 | Added Section 11 (Animation & Interaction Engineering Roadmap — Track Phases A–E), separating frontend-only CSS/SVG/native improvements from future backend/API dependencies (token streaming SSE/WebSocket and worker `processing_stage`/`progress_percent`). |
| 1.3 | 2026-12-17 | Finalized Phase 2 authentication as server-side cookie-based sessions (`auth_sessions`, `HttpOnly` cookies, SHA-256 token hashing, salted `scrypt` password hashing, server-side logout revocation, and double-submit `X-CSRF-Token` CSRF protection); removed pending JWT vs cookie task. |
| 1.2 | 2026-12-17 | Replaced PostgreSQL installation and configuration tasks with SQLite initialization, WAL mode, `PRAGMA foreign_keys = ON`, `busy_timeout`, portable SQLAlchemy types, Alembic `render_as_batch=True` migrations, and `BEGIN IMMEDIATE` sequential job claiming. |
| 1.1 | 2026-12-17 | Added 16 GB RAM constraints; moved backend authentication into Phase 2 before protected frontend/document integration; added PDF preview/download and genuine sequential single-worker processing (`max_concurrency = 1`) with startup recovery to Phase 4; moved basic citation verification to Phase 5 and OCR to Phase 7; designated Phase 6 as the canonical Basic Automated RAG Evaluation Suite phase; moved multimodal/VQA into Phase 7 extended tasks and kept evaluation dashboard, RBAC, and email password reset deferred. |
| 1.0 | Initial | Proposed Implementation Plan. |

---

**End of Document — DocuMind AI Implementation Plan v1.8**