# DocuMind AI — API Specification

**Version:** 1.6

**Status:** Updated API Specification (Collections & Research Reports Verified)

**Project:** DocuMind AI

---

## 1. API Overview

DocuMind AI will use REST APIs to enable communication between the React frontend and the FastAPI backend.

The API layer will handle:

- Authentication and user accounts (MVP).
- Document uploads, management, and original PDF preview/download (MVP).
- Document processing status (MVP).
- Collections and completed-document membership (Phase 9 M2).
- Conversations, messages, and evidence-grounded Q&A (MVP).
- Citation and evidence retrieval (MVP).
- Structured Research Report generation and PDF export (Phase 9 M3).
- Document summarization, comparison, and extracted structured analysis (later release).

User settings/account-deletion endpoints and interactive evaluation dashboard endpoints are deferred until backend support and UI scope are prioritized.

The API should be modular, secure, consistent, and versioned.

## 2. API Standards

### Base URL

Development:

`http://localhost:8000/api/v1`

All application endpoints should initially use the `/api/v1` prefix.

### Request Format

- JSON for standard requests.
- Multipart form data for file uploads.
- UTF-8 encoding.
- UUID identifiers (canonical UUID strings) for database entities.

### Response Format

Successful responses should follow a consistent structure:

```json
{
  "success": true,
  "message": "Request completed successfully",
  "data": {}
}
```

Error responses should follow:

```json
{
  "success": false,
  "message": "A useful error message",
  "error_code": "RESOURCE_NOT_FOUND",
  "details": null
}
```

Recommended standard `error_code` values include `VALIDATION_ERROR`, `UNAUTHORIZED`, `FORBIDDEN`, `RESOURCE_NOT_FOUND`, `CONFLICT`, `DOCUMENT_NOT_READY`, `REPORT_NOT_READY`, `FILE_TOO_LARGE`, `UNSUPPORTED_MEDIA_TYPE`, `PROCESSING_FAILED`, `MODEL_UNAVAILABLE`, `EMBEDDING_UNAVAILABLE`, `RETRIEVAL_UNAVAILABLE`, `LLM_GENERATION_FAILED`, `RATE_LIMIT_EXCEEDED`, and `INTERNAL_ERROR`.

### HTTP Status Codes

| Status | Meaning |
|---|---|
| 200 | Successful request |
| 201 | Resource created |
| 202 | Request accepted for background processing |
| 204 | Successful request with no response body |
| 400 | Invalid request |
| 401 | Authentication required |
| 403 | Access forbidden |
| 404 | Resource not found |
| 409 | Resource conflict |
| 413 | File too large |
| 415 | Unsupported file type |
| 422 | Validation error |
| 429 | Rate limit exceeded |
| 500 | Internal server error |
| 503 | Service temporarily unavailable |

## 3. Authentication APIs

Authentication must be implemented before exposing protected user resources.

### 3.1 Register User

`POST /auth/register`

Purpose: Create a new user account.

Request:

```json
{
  "full_name": "Example User",
  "email": "user@example.com",
  "password": "StrongPassword123"
}
```

Expected response: 201 Created.

The response must not expose password hashes.

### 3.2 Login

`POST /auth/login`

Purpose: Authenticate an existing user.

Request:

```json
{
  "email": "user@example.com",
  "password": "StrongPassword123"
}
```

Expected response: 200 OK (returns `UserPublic` profile data inside `APIResponse`; **never** returns session or CSRF tokens in JSON response bodies).

**Authentication & Cookie Architecture (Finalized):**
- Uses server-side **cookie-based sessions** backed by SQLite `auth_sessions` (no JWTs in `localStorage`).
- On login, the server generates opaque random session and CSRF tokens (`secrets.token_urlsafe(32)`), stores only their SHA-256 hashes in `auth_sessions`, and sets:
  - `documind_session`: `HttpOnly`, `SameSite=Lax` cookie (`Secure=true` in production, `false` in local `http://localhost` development unless overridden).
  - `documind_csrf`: readable `SameSite=Lax` double-submit CSRF cookie (matching `Secure` setting) that frontend requests send back in the `X-CSRF-Token` header on state-changing routes.
- Password hashing uses salted `scrypt` (`hashlib.scrypt`) with constant-time verification.

### 3.3 Get Current User

`GET /auth/me`

Purpose: Return the authenticated user's profile (verified against an active, non-revoked, unexpired `auth_sessions` record).

### 3.4 Logout

`POST /auth/logout`

Purpose: End the authenticated session via server-side revocation (`revoked_at` set in SQLite `auth_sessions`) and clear both `documind_session` and `documind_csrf` cookies so logged-out credentials cannot be reused. Requires valid `X-CSRF-Token` header matching the CSRF cookie and session record (`403 CSRF_VALIDATION_FAILED` otherwise).

### 3.5 Forgot Password (Deferred)

`POST /auth/forgot-password`

Status: **Deferred** until an email delivery mechanism is designed.

### 3.6 Reset Password (Deferred)

`POST /auth/reset-password`

Status: **Deferred** until an email delivery mechanism is designed.

## 4. Document Management APIs

### 4.1 Upload Document

`POST /documents/upload`

Purpose: Upload a PDF.

Request type: `multipart/form-data`

Field:
- `file`: PDF document.

Expected response: 202 Accepted.

Example response:

```json
{
  "success": true,
  "message": "Document uploaded and queued for processing",
  "data": {
    "document_id": "uuid",
    "processing_status": "QUEUED"
  }
}
```

Requirements:
- Validate file type and size.
- Verify authentication.
- Generate a safe internal filename.
- Associate the document with the authenticated user.
- Queue document processing.
- Never trust the original filename as a storage path.

### 4.2 List Documents

`GET /documents`

Purpose: Return documents owned by the authenticated user (excluding records currently in `DELETING` state).

Optional query parameters:
- `page`
- `page_size`
- `status`
- `search`
- `collection_id` (added in the later Collections release)

### 4.3 Get Document Details

`GET /documents/{document_id}`

Purpose: Return metadata and processing information for one owned document.

### 4.4 Get Processing Status

`GET /documents/{document_id}/status`

Purpose: Return the current document-processing status (`document_id`, `processing_status`, `processing_error`, `page_count`).

### 4.5 Delete Document

`DELETE /documents/{document_id}`

Purpose: Delete an owned document using the coordinated cleanup workflow: transition status to `DELETING`, mark historical citations as `SOURCE_DELETED` (clearing `quoted_text` and nullifying document/chunk FKs while preserving `document_name` and `page_number`), remove vector/search index entries, delete the stored PDF file, and remove the document row.

### 4.6 Get Document Pages

`GET /documents/{document_id}/pages`

Purpose: Retrieve page-level extracted text and metadata (`page_number`, `extracted_text`, `extraction_method`, `extraction_status`).

Access must be restricted to the document owner.

### 4.7 Preview or Download Original PDF

`GET /documents/{document_id}/file`

Purpose: Stream the original PDF (`Content-Type: application/pdf`) for inline browser preview or file download (e.g., via optional `?download=true` query parameter setting `Content-Disposition: attachment` vs `inline`).

Access must be strictly restricted to the document owner, and files must be served safely without exposing internal filesystem paths.

## 5. Collection APIs *(Implemented — Phase 9 M2)*

Authenticated collection endpoints enforcing strict individual ownership and `COMPLETED`-document membership without duplicate links.

### Create Collection

`POST /collections` (`201 Created`)

Request:

```json
{
  "name": "Machine Learning Research",
  "description": "Research papers related to machine learning",
  "document_ids": ["optional-completed-doc-uuid"]
}
```

### List Collections

`GET /collections` (`page`, `page_size <= 100`, optional `search` -> `{items, total, page, page_size, total_pages}`).

### Get Collection

`GET /collections/{collection_id}` (optional `search` filter across member PDFs; returns `CollectionDetailData` with `documents`).

### Update Collection

`PATCH /collections/{collection_id}` (partial update of `name` and/or `description`; blank `description` converts to `null`).

### Delete Collection

`DELETE /collections/{collection_id}` (`200 OK`; removes collection and membership rows only without deleting underlying PDFs).

### Add Document

`POST /collections/{collection_id}/documents` (`201 Created`, rejects non-`COMPLETED` documents with `409 DOCUMENT_NOT_READY` and duplicates gracefully)

Request:

```json
{
  "document_id": "uuid"
}
```

### Remove Document

`DELETE /collections/{collection_id}/documents/{document_id}` (`200 OK`; removes membership link without deleting the PDF).

## 6. Conversation APIs

### 6.1 Create Conversation

`POST /conversations`

Request (MVP scopes conversations to owned `document_ids`; optional `collection_id` scoping may be added in the later Collections release):

```json
{
  "title": "Research on Artificial Intelligence",
  "document_ids": [
    "document-uuid-1",
    "document-uuid-2"
  ]
}
```

### 6.2 List Conversations

`GET /conversations`

Purpose: Return a paginated list of the authenticated user's conversations (`page`, `page_size` returning `{items, total, page, page_size, total_pages}`).

### 6.3 Get Conversation

`GET /conversations/{conversation_id}`

Purpose: Return lightweight conversation metadata (`id`, `title`, `document_ids`, `created_at`, `updated_at`) and `attached_documents` without loading full message history (messages are fetched via paginated `GET /conversations/{conversation_id}/messages`).

### 6.4 Update Conversation

`PATCH /conversations/{conversation_id}`

Purpose: Partially update conversation `title` (when supplied) and/or replace the full `document_ids` selection (when supplied; an empty list `[]` detaches all documents, while omitted fields remain unchanged).

### 6.5 Delete Conversation

`DELETE /conversations/{conversation_id}`

Purpose: Delete a conversation and its messages/citations (`200 OK`).

### 6.6 Attach Documents to Conversation

`POST /conversations/{conversation_id}/documents`

Purpose: Incrementally attach one or more owned `document_ids` to the conversation scope and return updated `attached_documents`.

### 6.7 Detach Document from Conversation

`DELETE /conversations/{conversation_id}/documents/{document_id}`

Purpose: Detach a single document from an owned conversation (`404 RESOURCE_NOT_FOUND` if not attached).

## 7. AI Chat and RAG APIs

### 7.1 Ask a Question

`POST /conversations/{conversation_id}/messages` (`201 Created`)

Purpose: Submit a question and receive a synchronous evidence-grounded response.

Request:

```json
{
  "question": "What are the major findings in these documents?"
}
```

Expected response:

```json
{
  "success": true,
  "message": "Answer generated successfully",
  "data": {
    "message_id": "uuid",
    "conversation_id": "uuid",
    "user_message_id": "uuid",
    "answer": "The documents identify several major findings...",
    "citations": [
      {
        "citation_id": "uuid",
        "message_id": "uuid",
        "chunk_id": "uuid",
        "document_id": "uuid",
        "document_name": "research-paper.pdf",
        "page_number": 5,
        "quoted_text": "Example supporting passage",
        "verification_status": "VERIFIED",
        "source_available": true
      }
    ],
    "insufficient_evidence": false,
    "model_name": "qwen2.5:1.5b",
    "token_usage": {
      "prompt_tokens": 504,
      "completion_tokens": 85,
      "total_tokens": 589
    }
  }
}
```

Requirements:
- Validate conversation ownership and ensure attached documents are in `COMPLETED` status (`409 DOCUMENT_NOT_READY` otherwise).
- Use only documents authorized for that conversation.
- Run the retrieval pipeline and generate an answer using retrieved evidence.
- Run citation verification (resolving deterministic reference aliases such as `E1`/`E2` to retrieved `chunk_id`s; marking exact matches `VERIFIED`, approximate matches or server-grounded omitted-citation fallbacks `REVIEW_REQUIRED`, and rejecting unsupported answers as `insufficient_evidence: true` with `citations: []`).
- Persist and indicate `insufficient_evidence` when appropriate (note: compact local 1.5B models may occasionally include general-knowledge phrasing in `answer` when `insufficient_evidence: true` and `citations: []`, which the UI flags explicitly).
- Do not fabricate page numbers or sources.

### 7.2 Get Messages

`GET /conversations/{conversation_id}/messages`

Purpose: Retrieve the conversation's paginated message history (`page`, `page_size`), including persisted `insufficient_evidence` flags and associated citations. If a cited document was deleted, the citation returns `verification_status: "SOURCE_DELETED"` with `source_available: false`, `document_id: null`, `chunk_id: null`, `quoted_text: null`, and preserved `document_name` + `page_number`.

### 7.3 Get Message Details

`GET /messages/{message_id}`

Purpose: Retrieve a message, its `insufficient_evidence` state, and its associated citations.

### 7.4 Get Message Citations

`GET /messages/{message_id}/citations`

Purpose: Return the list of safe citation snapshots associated with a single owned message.

### 7.5 Get Citation Details

`GET /citations/{citation_id}`

Purpose: Return source document, page number, quoted passage, and verification status (including `SOURCE_DELETED` state if the source document has been deleted).

The endpoint must verify that the authenticated user owns the conversation/message and source document.

## 8. Document Intelligence APIs (Later Release — Phase 7)

These features will be implemented in Phase 7 after core RAG and advanced retrieval are stable. Persistence/caching rules for generated outputs will be finalized prior to Phase 7 implementation.

### 8.1 Summarize Document

`POST /documents/{document_id}/summarize`

Request:

```json
{
  "summary_type": "detailed"
}
```

### 8.2 Extract Key Points

`POST /documents/{document_id}/key-points`

### 8.3 Compare Documents

`POST /documents/compare`

Request:

```json
{
  "document_ids": [
    "document-uuid-1",
    "document-uuid-2"
  ],
  "question": "Compare their main conclusions"
}
```

### 8.4 Extract Structured Information

`POST /documents/{document_id}/extract`

Purpose: Extract specified information into a structured format.

All generated results should retain source references where possible.

## 9. Research Report APIs *(Implemented — Phase 9 M3)*

Authenticated endpoints for asynchronous research report synthesis, polling, citation verification, and formatted PDF export.

### Generate Report

`POST /reports` (`202 Accepted`; rate-limited at `10` requests per `60s` per user returning `429 RATE_LIMIT_EXCEEDED` + `Retry-After`)

Request (requires at least one owned `COMPLETED` `document_id` up to `10` docs, or an owned `collection_id` containing completed docs):

```json
{
  "title": "Research Report",
  "research_question": "Analyze the selected documents",
  "document_ids": ["document-uuid-1", "document-uuid-2"],
  "collection_id": null
}
```

Returns `ReportSummaryData` (`status: "QUEUED"`), processed sequentially (`max_concurrency = 1`, `2:1` fair scheduler).

### List Reports

`GET /reports` (`page`, `page_size <= 100`, optional `status` in `QUEUED|GENERATING|COMPLETED|FAILED`, optional `search` -> `{items, total, page, page_size, total_pages}`).

### Get Report

`GET /reports/{report_id}` (returns `ReportDetailData` including `executive_summary`, `evidence_gaps`, `has_deleted_sources`, `deleted_source_names`, `deleted_source_warning`, `source_documents`, and `sections[].citations[]` with `VERIFIED`, `REVIEW_REQUIRED`, `FAILED`, or `SOURCE_DELETED` status; deleted-source citations enforce `quoted_text: null`, `source_available: false`).

### Rename Report

`PATCH /reports/{report_id}` (`{ "title": "..." }`, returns updated `ReportSummaryData`).

### Delete Report

`DELETE /reports/{report_id}` (`200 OK`; deletes only report records without touching source PDFs).

### Export Report PDF

`GET /reports/{report_id}/export?format=pdf` (`200 OK`, `Content-Type: application/pdf`, `Content-Disposition: attachment; filename="..."`, `Cache-Control: no-store`). Rejects non-`COMPLETED` reports with `409 REPORT_NOT_READY` and unsupported formats with `422 VALIDATION_ERROR`.

## 10. Health and System APIs

### Health Check

`GET /health`

Purpose: Check whether the backend is running.

### Readiness Check

`GET /health/ready`

Purpose: Check whether required dependencies are available.

Possible dependencies:
- SQLite database.
- Vector database.
- File storage.
- Model runtime.

The readiness endpoint must avoid exposing credentials or sensitive infrastructure information.

## 11. API Security Requirements

- Protected endpoints require authentication.
- Strict individual user ownership must be checked on every resource operation in MVP (team sharing and RBAC are future enhancements).
- Validate all request bodies.
- Validate uploaded files (MIME type, magic bytes, size).
- Apply upload size restrictions.
- Configure explicit CORS origins (`allow_credentials=True` for cookie sessions) and enforce double-submit `X-CSRF-Token` protection on authenticated state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`, excluding `/auth/register` and `/auth/login`).
- Use safe error messages.
- Apply rate limiting where appropriate.
- Do not expose stack traces to clients.
- Protect authentication credentials.
- Prevent unauthorized access to document pages and citations.
- Avoid logging passwords, tokens, and document contents unnecessarily.

## 12. API Validation and Testing

Use:
- Pydantic for request and response validation.
- Python standard-library `unittest` (`backend/tests/`) for automated backend API tests.
- FastAPI's generated OpenAPI documentation.
- Live HTTP scripts / browser client for manual API testing.

Every endpoint should have tests for:
1. Successful request.
2. Invalid input.
3. Missing authentication.
4. Unauthorized resource access.
5. Missing resource.
6. Relevant failure conditions.

## 13. API Development Priority

### MVP

- Register.
- Login.
- Logout (with server-side session revocation and cookie clearing).
- Current user.
- Upload PDF.
- List documents.
- Get document details.
- Check processing status.
- Get document pages.
- Preview / download original PDF (`GET /documents/{document_id}/file`).
- Delete document (with multi-store cleanup and citation transition).
- Create, list, get, update, and delete conversations.
- Ask a question (RAG + basic citation verification).
- Get messages.
- Get citation details.
- Health and readiness checks.

### Implemented Post-MVP APIs *(Phase 9 Verified)*

- Collections CRUD and document membership (`/collections`, `/collections/{id}`, `/collections/{id}/documents*`).
- Asynchronous Research Reports (`POST /reports`, `/reports`, `/reports/{id}`, `PATCH /reports/{id}`, `DELETE /reports/{id}`, `GET /reports/{id}/export?format=pdf`).

### Later Releases (Remaining Phase 7+)

- Document summarization.
- Key-point extraction.
- Document comparison.
- Structured information extraction.

### Deferred / Future Enhancements

- Forgot / Reset password (deferred until email delivery is designed).
- User settings and account deletion endpoints.
- Interactive RAG evaluation dashboard endpoints (Phase 6 basic automated evaluation runs via CLI/Pytest without dedicated API endpoints).
- Automated question generation from documents.

## 14. API Design Decisions Pending

1. Streaming chat responses (current `/conversations/{conversation_id}/messages` runs synchronously returning `201 Created`).
2. Rate-limiting strategy (**Resolved in Phase 8 M1 for single-process deployment:** thread-safe in-memory sliding-window limiter with `RATE_LIMIT_ENABLED=true`, `RATE_LIMIT_WINDOW_SECONDS=60`, `20` req/min per-IP on `/auth/register` & `/auth/login`, and `20` req/min per-user on `/documents/upload` & `/conversations/{id}/messages`, returning `429 RATE_LIMIT_EXCEEDED` + `Retry-After` header; distributed Redis limiting remains future multi-node work).
3. API versioning and compatibility policy.
4. Export formats and output persistence for research reports / document intelligence (Phase 7+).

These decisions should be finalized before the relevant endpoints are implemented.

---

## 15. Change Log

| Version | Date | Summary of Changes |
|---|---|---|
| 1.6 | 2026-12-23 | Documented implemented Collections APIs (`/api/v1/collections*`) and Research Reports + PDF Export APIs (`/api/v1/reports*`, `10` req/`60s` rate limit, `REPORT_NOT_READY`, `SOURCE_DELETED` response guarantees). |
| 1.5 | 2026-12-22 | Closed resolved single-process rate-limiting strategy in Section 14 (`429 RATE_LIMIT_EXCEEDED` + `Retry-After`, `20` req/60s buckets) and reflected M2 `/health/ready` (`503 SERVICE_UNAVAILABLE`) dependency checks. |
| 1.4 | 2026-12-22 | Synchronized implemented Phase 5–7 conversation/chat APIs (`POST /conversations/{id}/documents`, `DELETE /conversations/{id}/documents/{doc_id}`, `GET /messages/{id}/citations`, lightweight `GET /conversations/{id}`, `PATCH` semantics, `question` request key, pagination `{items, total, page, page_size, total_pages}`, `REVIEW_REQUIRED` fallback citation status, `DOCUMENT_NOT_READY` / `EMBEDDING_UNAVAILABLE` / `RETRIEVAL_UNAVAILABLE` / `LLM_GENERATION_FAILED` codes); closed resolved sync chat & pagination items in Section 14. |
| 1.3 | 2026-12-17 | Finalized cookie-based session authentication (`HttpOnly` `documind_session`, `documind_csrf` + `X-CSRF-Token` CSRF protection, SHA-256 token hashing in `auth_sessions`, server-side logout revocation, dev/prod `Secure` cookie rules, salted `scrypt` password hashing) and removed pending JWT vs cookie decision. |
| 1.2 | 2026-12-17 | Updated readiness check and background job notes for permanent SQLite database while preserving all REST API contracts and UUID formats. |
| 1.1 | 2026-12-17 | Added `GET /documents/{document_id}/file` for original PDF preview/download to MVP; deferred `/auth/forgot-password`, `/auth/reset-password`, user settings endpoints, and evaluation dashboard endpoints; required finalizing JWT vs cookie-based sessions with logout invalidation before Phase 2; updated `DELETE /documents/{id}` and citation responses for `SOURCE_DELETED` historical behavior; clarified `POST /reports` as `202 Accepted`; added `error_code` conventions and `document_ids` conversation updates. |
| 1.0 | Initial | Proposed API Specification. |

---

**End of Document — DocuMind AI API Specification v1.6**