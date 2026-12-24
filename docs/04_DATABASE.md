# DocuMind AI — Database Design Document

**Version:** 1.6

**Status:** Synchronized Schema Specification (SQLite + Phase 5 Vector Storage + Phase 9 M1 Collections & Reports)

**Project:** DocuMind AI

---

## 1. Database Overview

DocuMind AI uses **SQLite** as its permanent primary relational database, accessed through **SQLAlchemy** repositories/services and migrated with **Alembic**.

There is no planned migration to PostgreSQL or a cloud relational database subscription.

The relational database manages:
- User accounts and server-side cookie authentication sessions (`auth_sessions`).
- Documents and document metadata.
- Document pages and chunk records.
- Sequential document processing jobs.
- Conversations, messages, and citations.
- Document collections (post-MVP).
- Research reports and report-document links (later phase).
- Audit logs (introduced progressively).

Note on evaluation records: Basic automated RAG evaluation (Phase 6 of `07_IMPLEMENTATION_PLAN.md`) initially stores benchmark datasets and evaluation results as versioned test files; a dedicated database table is deferred until an interactive evaluation dashboard or persistent metric history is introduced.

Vector embeddings are stored inside the permanent SQLite database using the `sqlite-vec` virtual table (`vec_chunks`, 384-dimensional float vectors from `fastembed` `BAAI/bge-small-en-v1.5`), with a fallback SQLite `BLOB` + `NumPy` table (`chunk_embeddings`) if `sqlite-vec` cannot load reliably in the Python 3.13.12 Windows environment. Keyword search indexes (SQLite FTS5 / BM25) remain deferred to later phases. Original uploaded PDFs are stored on the local filesystem, not as SQLite `BLOB`s.

The database architecture supports multiple users while maintaining strict individual user data isolation.

## 2. SQLite Architecture, Configuration, and Limitations

### 2.1 Required Per-Connection Configuration

Every SQLAlchemy database connection to SQLite must explicitly configure:

- **Foreign-key enforcement:** `PRAGMA foreign_keys = ON` (SQLite disables foreign-key checks by default per connection; omitting this breaks `ON DELETE CASCADE` and `ON DELETE SET NULL` guarantees).
- **WAL mode:** `PRAGMA journal_mode = WAL` (Write-Ahead Logging allows multiple concurrent readers alongside a writer without blocking reads).
- **Busy timeout:** `PRAGMA busy_timeout = 5000` (waits up to 5 seconds on transient lock contention instead of failing immediately with `database is locked`).
- **Synchronous mode:** `PRAGMA synchronous = NORMAL` (recommended pairing with WAL mode for local performance while maintaining durability across application crashes).
- **Extension loading (when `sqlite-vec` is active):** Enable extension loading strictly per connection inside SQLAlchemy's `connect` listener (`conn.enable_load_extension(True)`, `sqlite_vec.load(conn)`, then immediately `conn.enable_load_extension(False)`).

### 2.2 Concurrency and Single-Writer Constraints

- **One writer at a time:** SQLite supports multiple concurrent readers, and WAL mode improves read/write concurrency, but SQLite **never allows multiple simultaneous writers** (write locks are database-wide).
- **Keep write transactions short:** Never hold a SQLite write transaction open while parsing PDFs, running OCR, generating embeddings, calling local LLMs, or updating external vector indexes. Complete external/CPU-heavy work first, then open a short transaction to commit database changes.
- **Sequential single-worker ingestion:** Document processing uses a genuine sequential single-worker processor (`max_concurrency = 1`) so background ingestion does not compete for write locks or exceed the **8 GB DDR4 RAM** budget.
- **SQLite-safe job claiming:** Use `BEGIN IMMEDIATE` transactions when claiming a queued job in `processing_jobs` so write locks are acquired upfront without deadlocking. Do **not** rely on PostgreSQL row-level locking or `SELECT ... FOR UPDATE` (which SQLite does not support).

### 2.3 Portable Data Types & Schema Rules

- Do **not** use PostgreSQL-specific `JSONB`, `ARRAY`, database schemas, or native `ENUM` types.
- **UUID identifiers:** Store UUIDs using SQLAlchemy portable UUID/string columns (`String(36)` / SQLAlchemy `Uuid` storing canonical 36-character UUID text in SQLite).
- **JSON columns:** Use SQLAlchemy portable `JSON` (stored as `TEXT` in SQLite) rather than `JSONB`.
- **Timestamps:** Store consistent **UTC** timestamps across all tables using SQLAlchemy `DateTime(timezone=True)` normalized to UTC at the application/ORM boundary (stored as ISO-8601 UTC `DATETIME` in SQLite rather than `TIMESTAMPTZ`).
- **Status & role values:** Use validated `VARCHAR` / `TEXT` columns backed by Pydantic/SQLAlchemy validation (and optional `CHECK` constraints) rather than native DB enum types.
- **Integers:** Use `INTEGER` (SQLite `INTEGER` supports up to 64-bit signed values, covering byte sizes like `file_size`).

## 3. Database Design Principles

1. Use unique primary keys for database entities.
2. Enforce foreign keys on every SQLite connection to maintain relationships.
3. Use consistent UTC timestamps to track important events.
4. Avoid unnecessary duplicate data.
5. Apply indexes to frequently searched fields.
6. Maintain document ownership information.
7. Keep database access modular through SQLAlchemy repositories/services and avoid database-specific SQL where possible.
8. Keep write transactions short and atomic.
9. Keep original PDFs on the filesystem, separate from extracted text and chunks.
10. Support future schema extensions cleanly using Alembic batch migrations.

## 4. Entity Relationship Overview

The primary relationships are:

- One user can own multiple documents.
- One user can create multiple collections.
- One collection can contain multiple documents.
- One document can contain multiple pages.
- One document can be divided into multiple chunks.
- One user can create multiple conversations.
- One conversation can contain multiple messages.
- One AI message can have multiple citations.
- One citation references a document chunk (nullable on source deletion).
- One user can generate multiple research reports.
- One research report references one or more source documents.

Document-to-collection membership supports many-to-many relationships.

## 5. Proposed Database Tables

*(Type notation below uses portable SQLAlchemy/SQLite-compatible types: `UUID (String(36))`, `VARCHAR(n)`, `TEXT`, `INTEGER`, `BOOLEAN`, `DATETIME (UTC)`, and `JSON`.)*

### 5.1 users

Stores registered user information.

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| full_name | VARCHAR(150) | User's name |
| email | VARCHAR(255) | Unique email |
| password_hash | TEXT | Secure password hash |
| role | VARCHAR(30) | User role |
| is_active | BOOLEAN | Account status |
| created_at | DATETIME (UTC) | Account creation time |
| updated_at | DATETIME (UTC) | Last update |

Requirements:
- Email must be unique.
- Passwords must never be stored in plain text.
- Role values must be validated (`USER` default in MVP under strict individual ownership; additional roles reserved for future RBAC enhancements).
- Account status must be checked during authentication.

### 5.1a auth_sessions

Stores server-side cookie authentication sessions (finalized auth mechanism: `HttpOnly` cookie sessions with CSRF protection; no JWTs in `localStorage`).

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| user_id | UUID (String(36)) | Session owner (`ON DELETE CASCADE`) |
| session_token_hash | VARCHAR(64) | Unique SHA-256 hash of opaque session token |
| csrf_token_hash | VARCHAR(64) | SHA-256 hash of session-bound CSRF token |
| expires_at | DATETIME (UTC) | Session expiration timestamp |
| revoked_at | DATETIME (UTC) | Revocation timestamp set on logout (nullable) |
| created_at | DATETIME (UTC) | Session creation time |

Requirements:
- Raw session and CSRF tokens must never be stored in SQLite; store only SHA-256 hashes (`session_token_hash`, `csrf_token_hash`).
- Active sessions must satisfy `revoked_at IS NULL` and `expires_at > utc_now()`, and belong to an active user (`users.is_active = true`).
- `POST /api/v1/auth/logout` revokes the session by setting `revoked_at` in SQLite so replaying cleared cookies fails immediately.
- Deleting a user cascades and deletes associated `auth_sessions` rows via `PRAGMA foreign_keys = ON`.

### 5.2 documents

Stores uploaded document metadata.

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| user_id | UUID (String(36)) | Owner, foreign key (`ON DELETE CASCADE`) |
| original_name | VARCHAR(255) | Original file name |
| stored_name | VARCHAR(255) | Internal storage name |
| storage_path | TEXT | Relative/internal filesystem reference |
| mime_type | VARCHAR(100) | File MIME type |
| file_size | INTEGER | Size in bytes (64-bit SQLite integer) |
| page_count | INTEGER | Number of pages |
| processing_status | VARCHAR(30) | Current processing status |
| processing_error | TEXT | Error details, if any |
| created_at | DATETIME (UTC) | Upload time |
| updated_at | DATETIME (UTC) | Last update |

Suggested processing statuses:
- UPLOADED
- QUEUED
- PROCESSING
- COMPLETED
- FAILED
- DELETING

Requirements:
- Every document must belong to a user.
- File size and type must be validated.
- Internal storage names must be generated safely (original PDFs live in filesystem storage, not as SQLite `BLOB`s).
- Failed processing must not delete the original document automatically.
- Setting status to `DELETING` prevents new queries/jobs against a document while multi-store cleanup is underway.

### 5.3 document_pages

Stores page-level extracted text and metadata.

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| document_id | UUID (String(36)) | Parent document (`ON DELETE CASCADE`) |
| page_number | INTEGER | Original page number |
| extracted_text | TEXT | Extracted page content |
| extraction_method | VARCHAR(30) | `TEXT` or `OCR` |
| extraction_status | VARCHAR(30) | Extraction result |
| created_at | DATETIME (UTC) | Creation time |

Requirements:
- Page numbers must start at 1.
- Each document must have unique page numbers.
- Extraction method must be recorded (`TEXT` in MVP; `OCR` reserved for the later OCR phase).
- Empty or unreadable pages (such as scanned pages in MVP) must be handled and flagged explicitly.
- Future multimodal table/figure extraction will introduce dedicated extension tables or structured metadata without breaking this table.

### 5.4 document_chunks

Stores chunk-level text used by the retrieval system.

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| document_id | UUID (String(36)) | Parent document (`ON DELETE CASCADE`) |
| page_id | UUID (String(36)) | Source page (`ON DELETE CASCADE`) |
| chunk_index | INTEGER | Chunk position |
| chunk_text | TEXT | Chunk content |
| token_count | INTEGER | Approximate token count |
| metadata | JSON | Additional retrieval metadata |
| created_at | DATETIME (UTC) | Creation time |

Requirements:
- Every chunk must reference its source document and source page.
- Chunk ordering must be preserved.
- Chunking strategy should be versioned in metadata or processing records.

Vector embeddings are stored inside the same SQLite database (`vec_chunks` via `sqlite-vec`, or `chunk_embeddings` fallback) and linked directly by `chunk_id` (`String(36)` UUID), reusing `document_chunks.chunk_text` without duplicating chunk text.

### 5.4a `vec_chunks` (Primary `sqlite-vec`) or `chunk_embeddings` (Fallback `BLOB` + `NumPy`)

- **Primary (`sqlite-vec` virtual table `vec_chunks`):**
  - `chunk_id` (`TEXT PRIMARY KEY`, matches `document_chunks.id`)
  - `document_id` (`TEXT` metadata/partition key, matches `documents.id`)
  - `user_id` (`TEXT` metadata/partition key for strict tenant isolation, matches `users.id`)
  - `embedding` (`float[384]`, L2-normalized vector from `BAAI/bge-small-en-v1.5`)
- **Fallback (standard SQLite table `chunk_embeddings`, used only if `sqlite-vec` fails Windows/Python 3.13.12 load verification):**
  - `chunk_id` (`String(36)`, PK, FK -> `document_chunks.id`, `ON DELETE CASCADE`)
  - `document_id` (`String(36)`, indexed, FK -> `documents.id`, `ON DELETE CASCADE`)
  - `user_id` (`String(36)`, indexed, FK -> `users.id`, `ON DELETE CASCADE`)
  - `dimensions` (`Integer`, default `384`)
  - `embedding` (`LargeBinary` / `BLOB`, `float32[384]` raw bytes for vectorized `NumPy` cosine similarity)
  - `created_at` (`DateTime(timezone=True)`, UTC)
- **Constraint & lifecycle rules:**
  - Chunk text and page citations always remain in `document_chunks` / `document_pages` (never duplicated into vector metadata).
  - Every semantic search query filters strictly by `user_id` (and optionally scoped `document_id` list owned by that user).

### 5.5 collections *(Implemented — Alembic `e0fab1871548`)*

Stores user-created document collections (`ix_collections_user_id_updated_at`).

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| user_id | UUID (String(36)) | Collection owner (`ON DELETE CASCADE`, indexed) |
| name | VARCHAR(150) | Collection name |
| description | TEXT | Optional description |
| created_at | DATETIME (UTC) | Creation time |
| updated_at | DATETIME (UTC) | Last update |

Requirements:
- Collection names must be non-empty (`1..150` chars).
- Each collection belongs strictly to one user.

### 5.6 collection_documents *(Implemented — Alembic `e0fab1871548`)*

Connects collections and documents.

| Column | Type | Description |
|---|---|---|
| collection_id | UUID (String(36)) | Collection reference (`ON DELETE CASCADE`, PK) |
| document_id | UUID (String(36)) | Document reference (`ON DELETE CASCADE`, PK, indexed) |
| added_at | DATETIME (UTC) | Membership creation time |

Primary key:
- Composite key: `collection_id + document_id` (both non-null).

Requirements:
- Prevent duplicate membership.
- Validate that both records belong to the same user before creating membership.

### 5.7 conversations

Stores chat sessions.

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| user_id | UUID (String(36)) | Conversation owner (`ON DELETE CASCADE`) |
| title | VARCHAR(255) | Conversation title |
| created_at | DATETIME (UTC) | Creation time |
| updated_at | DATETIME (UTC) | Last activity |

Requirements:
- Each conversation belongs to one user.
- Conversation history must be isolated by user.
- Conversation titles may be generated from the first user question.

### 5.8 conversation_documents

Stores the documents selected for a conversation.

| Column | Type | Description |
|---|---|---|
| conversation_id | UUID (String(36)) | Conversation reference (`ON DELETE CASCADE`) |
| document_id | UUID (String(36)) | Selected document (`ON DELETE CASCADE`) |
| added_at | DATETIME (UTC) | Selection time |

Primary key:
- Composite key: `conversation_id + document_id` (both non-null).

Requirements:
- Selected documents must belong to the conversation owner.
- The system must validate document access before retrieval.

### 5.9 messages

Stores user messages and AI responses.

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| conversation_id | UUID (String(36)) | Parent conversation (`ON DELETE CASCADE`) |
| role | VARCHAR(20) | `USER`, `ASSISTANT` or `SYSTEM` |
| content | TEXT | Message content |
| insufficient_evidence | BOOLEAN | True if assistant lacked sufficient document evidence (default false) |
| model_name | VARCHAR(150) | Model used, if applicable |
| token_usage | JSON | Usage information, if available |
| created_at | DATETIME (UTC) | Message creation time |

Requirements:
- Message roles must be validated.
- Messages must retain conversation ordering.
- AI messages should be linked to their supporting citations.
- Sensitive information should not be unnecessarily logged.

### 5.10 citations

Stores references supporting AI-generated answers.

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| message_id | UUID (String(36)) | AI message reference (`ON DELETE CASCADE`) |
| chunk_id | UUID (String(36)) | Supporting chunk (nullable; `ON DELETE SET NULL`) |
| document_id | UUID (String(36)) | Source document (nullable; `ON DELETE SET NULL`) |
| document_name | VARCHAR(255) | Snapshot of original document name at citation time |
| page_number | INTEGER | Source page |
| quoted_text | TEXT | Supporting passage (scrubbed on source deletion) |
| verification_status | VARCHAR(30) | Verification result |
| created_at | DATETIME (UTC) | Creation time |

Suggested verification statuses:
- PENDING
- VERIFIED
- FAILED
- REVIEW_REQUIRED
- SOURCE_DELETED

Requirements:
- At creation time, a citation must reference a valid owned source document, valid page number, and traceable chunk (`VERIFIED` for exact/whitespace-normalized quote match, or `REVIEW_REQUIRED` for approximate match or deterministic server-grounded fallback when the LLM omits explicit citations on a supported answer).
- Page number must match the original document.
- Quoted text must be traceable to the source chunk.
- Citation existence alone must not be treated as proof that a claim is semantically supported.
- **Deleted-source handling:** When a source document is deleted, `document_id` and `chunk_id` become `NULL` (`ON DELETE SET NULL`), `verification_status` is updated to `SOURCE_DELETED`, and `quoted_text` is replaced with a deletion notice (or cleared) while preserving `document_name` and `page_number`. Historical messages remain intact without broken links, retained private document text, or misleading verification badges.

### 5.11 research_reports *(Implemented — Alembic `e0fab1871548`)*

Stores generated research reports (`valid_report_status` check constraint for `QUEUED`, `GENERATING`, `COMPLETED`, `FAILED`; composite index `ix_research_reports_user_id_created_at`).

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| user_id | UUID (String(36)) | Report owner (`ON DELETE CASCADE`, indexed) |
| title | VARCHAR(255) | Report title |
| research_question | TEXT | Original research request |
| status | VARCHAR(30) | `QUEUED`, `GENERATING`, `COMPLETED`, or `FAILED` (indexed) |
| content | JSON | Structured executive summary, sections & evidence gaps |
| error_message | TEXT | Failure diagnostic, if failed (nullable) |
| attempts | INTEGER | Sequential worker generation attempt count (default `0`) |
| model_name | VARCHAR(150) | Local/configured model name used (nullable) |
| token_usage | JSON | Prompt/completion token counts (nullable) |
| started_at | DATETIME (UTC) | Worker start timestamp (nullable) |
| completed_at | DATETIME (UTC) | Completion or failure timestamp (nullable) |
| created_at | DATETIME (UTC) | Creation time |
| updated_at | DATETIME (UTC) | Last update |

### 5.11a report_documents *(Implemented — Alembic `e0fab1871548`)*

Connects generated research reports to analyzed source documents (`POST /reports`).

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Surrogate PK so `document_id` can become `NULL` on source deletion in SQLite |
| report_id | UUID (String(36)) | Research report reference (`ON DELETE CASCADE`, indexed) |
| document_id | UUID (String(36)) | Source document reference (`ON DELETE SET NULL`, nullable, indexed) |
| document_name | VARCHAR(255) | Snapshot of original document name |
| added_at | DATETIME (UTC) | Association time |

### 5.11b report_citations *(Implemented — Alembic `e0fab1871548`)*

Stores page-level citations supporting individual sections of a research report (`valid_report_citation_status` check constraint matching `citations`).

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| report_id | UUID (String(36)) | Research report reference (`ON DELETE CASCADE`, indexed) |
| section_id | VARCHAR(64) | Section identifier within `research_reports.content` |
| chunk_id | UUID (String(36)) | Supporting chunk (`ON DELETE SET NULL`, nullable, indexed) |
| document_id | UUID (String(36)) | Source document (`ON DELETE SET NULL`, nullable, indexed) |
| document_name | VARCHAR(255) | Snapshot of original document name |
| page_number | INTEGER | Source page number |
| quoted_text | TEXT | Verbatim/normalized quote (scrubbed to `NULL` on source deletion) |
| verification_status | VARCHAR(30) | `PENDING`, `VERIFIED`, `FAILED`, `REVIEW_REQUIRED`, or `SOURCE_DELETED` |
| created_at | DATETIME (UTC) | Creation time |

Requirements:
- All associated documents must belong to the report owner at report creation time.
- Enforce a unique constraint/index on `(report_id, document_id)` when `document_id` is non-null.

### 5.12 processing_jobs

Tracks sequential document-processing tasks (`max_concurrency = 1` locally).

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| document_id | UUID (String(36)) | Related document (`ON DELETE CASCADE`) |
| job_type | VARCHAR(50) | Processing operation |
| status | VARCHAR(30) | Job status (`QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`) |
| attempts | INTEGER | Retry count |
| error_message | TEXT | Failure information |
| started_at | DATETIME (UTC) | Start time |
| completed_at | DATETIME (UTC) | Completion time |
| created_at | DATETIME (UTC) | Job creation time |

Requirements:
- Jobs must be claimed atomically using a SQLite-safe **`BEGIN IMMEDIATE`** transaction and executed sequentially (`max_concurrency = 1`).
- Keep write transactions short (claim job -> commit -> release write lock -> parse/chunk/embed -> short commit to update status).
- Startup recovery must detect any job left in `PROCESSING` after an application restart/crash and either re-queue it (`QUEUED` while `attempts` is below the retry limit) or mark it `FAILED` with a clear diagnostic message.
- Duplicate processing for the same document/job type must be controlled.
- Failed jobs must retain useful diagnostic information.

### 5.13 audit_logs

Records important security and account activities (introduced progressively).

| Column | Type | Description |
|---|---|---|
| id | UUID (String(36)) | Primary key |
| user_id | UUID (String(36)) | Associated user, nullable (`ON DELETE SET NULL`) |
| action | VARCHAR(100) | Action performed |
| entity_type | VARCHAR(100) | Affected entity |
| entity_id | UUID (String(36)) | Affected record |
| metadata | JSON | Additional details |
| created_at | DATETIME (UTC) | Event time |

Requirements:
- Avoid storing passwords, tokens, or sensitive document contents.
- Restrict access to audit records.
- Record important operations such as document deletion and authentication events.

## 6. Entity Relationship Summary

| Parent | Child | Relationship |
|---|---|---|
| users | documents | One-to-many |
| users | collections | One-to-many |
| collections | collection_documents | One-to-many |
| documents | collection_documents | One-to-many |
| documents | document_pages | One-to-many |
| documents | document_chunks | One-to-many |
| users | conversations | One-to-many |
| conversations | messages | One-to-many |
| conversations | conversation_documents | One-to-many |
| documents | conversation_documents | One-to-many |
| messages | citations | One-to-many |
| document_chunks | citations | One-to-many |
| users | research_reports | One-to-many |
| research_reports | report_documents | One-to-many |
| documents | report_documents | One-to-many |
| research_reports | report_citations | One-to-many |
| documents | report_citations | One-to-many |
| document_chunks | report_citations | One-to-many |
| documents | processing_jobs | One-to-many |

## 7. Indexing Strategy

Recommended indexes:

- `users.email` — unique index.
- `documents.user_id`.
- `documents.processing_status`.
- `document_pages(document_id, page_number)` — unique composite index.
- `document_chunks(document_id, chunk_index)` — unique composite index.
- `collections.user_id`.
- `conversations.user_id`.
- `messages(conversation_id, created_at)`.
- `citations.message_id`.
- `citations.chunk_id`.
- `citations.document_id`.
- `report_documents(report_id, document_id)` — unique index (for non-null `document_id`).
- `processing_jobs.status`.
- `audit_logs(user_id, created_at)`.

Indexes should be reviewed using actual query patterns (`EXPLAIN QUERY PLAN` in SQLite) as the application grows.

## 8. Data Integrity and Deletion

- Enforce `PRAGMA foreign_keys = ON` on **every** SQLite connection.
- Define deletion behaviour explicitly:
  - `document_pages`, `document_chunks`, `collection_documents`, `conversation_documents`, and `processing_jobs` use `ON DELETE CASCADE` when a parent `document` is deleted.
  - `collection_documents` uses `ON DELETE CASCADE` when a parent `collection` is deleted.
  - `messages` uses `ON DELETE CASCADE` when a parent `conversation` is deleted.
  - `citations` and `report_citations` use `ON DELETE CASCADE` on `message_id` / `report_id`, and `ON DELETE SET NULL` on `document_id` and `chunk_id`.
  - `report_documents` uses `ON DELETE CASCADE` on `report_id`, and `ON DELETE SET NULL` on `document_id`.
- **Coordinated Multi-Store Document Deletion Sequence:**
  1. In a short SQLite transaction, mark the document `processing_status = 'DELETING'` so no new chats, previews, or processing jobs use it.
  2. Delete associated embeddings from `vec_chunks` (when `sqlite-vec` is active; or rely on `ON DELETE CASCADE` in step 4 when the `chunk_embeddings` fallback table is used) and remove later-phase BM25 keyword index entries by `document_id`.
  3. Delete the original PDF file from local filesystem storage.
  4. In a short SQLite transaction: update related `citations` and `report_citations` (`verification_status = 'SOURCE_DELETED'`, clear `quoted_text = None` so private deleted-source text is not exposed, retain `document_name` + `page_number`), preserve `report_documents` filename snapshots, and delete the `documents` row (cascading `document_pages`, `document_chunks`, `conversation_documents`, `collection_documents`, and `processing_jobs`, and setting citation/report FKs to `NULL`).
  5. If vector or file cleanup fails mid-way, keep the document in `DELETING` (hidden from normal listings) and log an error for cleanup retry rather than leaving orphaned data.
- Keep write transactions short and atomic; never run external file or vector-store I/O inside an active SQLite write lock if avoidable (or ensure cleanup retries are idempotent).

## 9. Security and Data Isolation

- Every user-owned query must enforce ownership.
- Never trust a user ID supplied by the frontend without verifying it against the authenticated session.
- Validate document ownership before upload, preview, download, retrieval, update, or deletion.
- Prevent cross-user access through collection and conversation relationships.
- Use parameterized database queries via SQLAlchemy ORM/Core (never string-interpolated SQL).
- Protect the local SQLite database file path and filesystem storage directory via OS file permissions and environment-based configuration.
- Never expose internal storage paths to unauthorized users.

## 10. Database Migration Strategy (Alembic + SQLite)

Use **Alembic** with **SQLAlchemy**.

Requirements:
- Configure **batch mode (`render_as_batch=True`)** in Alembic `env.py` so SQLite supports column alterations, constraint updates, and foreign-key changes cleanly via copy-and-move table migrations.
- Name constraints explicitly via SQLAlchemy `MetaData(naming_convention=...)` so Alembic batch migrations can reliably drop/alter unnamed SQLite constraints.
- All schema changes must be version-controlled.
- Do not make untracked manual schema changes.
- Test migrations on a disposable copy of the SQLite database before applying them to important data.
- Maintain a documented migration history.

## 11. Final Database Technology Stack

- **Primary relational database:** SQLite (permanent; built into Python via `sqlite3`, configured with WAL mode, `foreign_keys=ON`, and `busy_timeout`).
- **Backend database integration:** SQLAlchemy (repositories/services layer; portable types only).
- **Migration management:** Alembic (with `render_as_batch=True`).
- **Vector storage:** `sqlite-vec` (`vec_chunks` inside SQLite, 384-dim `BAAI/bge-small-en-v1.5`), with SQLite `BLOB` + `NumPy` (`chunk_embeddings`) fallback if `sqlite-vec` cannot load reliably on Python 3.13.12 Windows.
- **File storage:** Local filesystem (never SQLite `BLOB`s for uploaded PDFs).

## 12. Implemented Relational & Vector Tables

Applied through Alembic head (`e0fab1871548`):

1. `users`
2. `auth_sessions`
3. `documents`
4. `document_pages`
5. `document_chunks`
6. `vec_chunks` (`sqlite-vec` 384-d virtual table)
7. `conversations`
8. `conversation_documents`
9. `messages`
10. `citations`
11. `processing_jobs`
12. `collections`
13. `collection_documents`
14. `research_reports`
15. `report_documents`
16. `report_citations`

`audit_logs` and `password_reset_tokens` remain future additions.

## 13. Open Database Decisions

1. SQLAlchemy execution style (standard synchronous SQLite `sqlite:///...` vs `aiosqlite` async driver — noting standard sync SQLAlchemy with FastAPI `def` endpoints or controlled worker access is often simpler with SQLite `BEGIN IMMEDIATE`).
2. `sqlite-vec` vs `chunk_embeddings` (`BLOB` + `NumPy`) activation — resolved by the Step 2 Python 3.13.12 Windows compatibility check (chunk text is never duplicated in either option).
3. Soft-delete vs hard-delete retention extensions beyond the core `ON DELETE` rules.
4. Final SQLite backup schedule (using SQLite's online backup API / `.backup` command safely with WAL mode).
5. Whether a dedicated evaluation table is needed later when an interactive evaluation dashboard is introduced (Phase 6 basic automated evaluation uses versioned test files initially).

---

## 14. Change Log

| Version | Date | Summary of Changes |
|---|---|---|
| 1.6 | 2026-12-23 | Documented Phase 9 M1 implemented tables (`collections`, `collection_documents`, `research_reports`, `report_documents`, `report_citations`, Alembic `e0fab1871548`) and coordinated document-deletion scrubbing across `report_citations`. |
| 1.5 | 2026-12-22 | Updated worker concurrency hardware budget reference to **8 GB DDR4 RAM** and clarified `REVIEW_REQUIRED` citation persistence for deterministic server-grounded fallback citations. |
| 1.3 | 2026-12-17 | Finalized `auth_sessions` schema for server-side cookie-based sessions (SHA-256 `session_token_hash` and `csrf_token_hash`, `expires_at`, `revoked_at`, `ON DELETE CASCADE` on `user_id`); removed pending JWT vs cookie decision. |
| 1.4 | 2026-12-17 | Synchronized Phase 5 vector storage decision: `sqlite-vec` (`vec_chunks`, 384-dim `BAAI/bge-small-en-v1.5`) inside SQLite with SQLite `BLOB` + `NumPy` (`chunk_embeddings`) fallback, extension-loading connection rules, deletion cleanup update, and removal of pending Qdrant vs Chroma decision. |
| 1.2 | 2026-12-17 | Rewrote database specification for **SQLite** as the permanent primary relational database (replacing PostgreSQL); added WAL mode, `PRAGMA foreign_keys = ON`, `busy_timeout`, single-writer rules, short write transactions, and `BEGIN IMMEDIATE` job claiming; replaced PostgreSQL-specific `UUID`/`JSONB`/`TIMESTAMPTZ`/`BIGINT` with portable SQLAlchemy types (`String(36)` UUIDs, `JSON`, UTC `DATETIME`, 64-bit `INTEGER`); updated `report_documents` with a surrogate PK to support `ON DELETE SET NULL` in SQLite; added Alembic `render_as_batch=True` and naming-convention requirements. |
| 1.1 | 2026-12-17 | Added `messages.insufficient_evidence`, `citations.document_name`, `SOURCE_DELETED` citation status, nullable `citations` FKs (`ON DELETE SET NULL`), `documents` `DELETING` status, `report_documents` join table, conditional `auth_sessions`/`revoked_tokens` table, explicit multi-store deletion sequence, and sequential/startup-recovery rules for `processing_jobs`; resolved evaluation record contradiction in favor of file-based Phase 6 automated evaluation initially. |
| 1.0 | Initial | Proposed Database Specification. |

---

**End of Document — DocuMind AI Database Design v1.6**