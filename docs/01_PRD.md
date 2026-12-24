# DocuMind AI
## Product Requirements Document (PRD)

**Version:** 2.4

**Status:** Updated Specification (Collections & Research Reports Verified; Advanced Retrieval & OCR Pending)

**Project Type:** Advanced AI Engineering Project

**Category:** Generative AI / RAG / Agentic AI

---

## 1. Project Overview

DocuMind AI is an intelligent document research and analysis platform that enables users to upload, understand, search, compare and analyze multiple documents using Artificial Intelligence.

The platform combines Retrieval-Augmented Generation (RAG), semantic search, hybrid retrieval, reranking, multimodal document processing and AI agent workflows.

Users can interact with their documents through natural-language conversations and receive evidence-based answers supported by precise citations.

The system aims to transform traditional document reading into an intelligent, interactive and verifiable research experience.

## 2. Problem Statement

Students, researchers and professionals frequently work with large volumes of digital documents, including research papers, reports, academic notes and business documents.

Finding relevant information across multiple documents is time-consuming.

Existing basic document chat systems may also produce unsupported answers, miss relevant information and struggle with complex document structures.

DocuMind AI addresses these challenges through advanced document retrieval, contextual reasoning, evidence-based responses and intelligent research workflows.

## 3. Project Objectives

1. Build a platform supporting multiple PDF documents.
2. Develop an advanced RAG pipeline.
3. Implement semantic and keyword-based hybrid retrieval.
4. Improve retrieval accuracy through reranking.
5. Generate evidence-based answers with page-level citations.
6. Support document summarization and comparison.
7. Explore multimodal document understanding.
8. Introduce AI agents for structured research workflows.
9. Evaluate retrieval and answer-generation quality.
10. Implement secure document management and user access control.
11. Build a modular and scalable application architecture.

## 4. Target Audience

### Students
- Academic notes and textbooks.
- Exam preparation.
- Understanding lengthy study material.
- Research assistance.

### Researchers
- Research paper analysis.
- Comparing multiple studies.
- Extracting findings and references.
- Identifying relevant information.

### Businesses and Professionals
- Business report analysis.
- Internal document search.
- Policy and report understanding.
- Knowledge management.

## 5. Core Product Modules

### Module 1: Document Management
- Upload multiple text-based PDF documents.
- Preview and download original uploaded PDFs.
- Validate uploaded files.
- Track document processing status.
- View document metadata.
- Remove documents and associated indexed data safely across storage, database, and search indexes.
- Enforce strict individual user ownership in MVP (organize documents into collections and shared permissions belong to later/future releases).

### Module 2: Intelligent Document Processing
- Extract text from text-based PDFs.
- Preserve page numbers and document structure.
- Detect scanned or image-only pages with insufficient extractable text and report status gracefully in MVP.
- Perform configurable text chunking.
- Generate document embeddings.
- Process tables and structured content (later phase).
- Support OCR for scanned documents (later phase).
- Extract useful metadata.

### Module 3: Advanced RAG Engine
- Semantic retrieval.
- Keyword retrieval using BM25.
- Hybrid retrieval.
- Metadata filtering.
- Configurable chunking strategies.
- Cross-encoder reranking.
- Context selection and compression.
- Evidence-grounded response generation.

### Module 4: Multi-Document AI Chat
- Ask questions across multiple uploaded documents.
- Maintain conversational context.
- Retrieve relevant passages.
- Provide contextual answers.
- Support follow-up questions.
- Identify insufficient document evidence.
- Display supporting citations.

### Module 5: Citation and Evidence System
- Display source document names.
- Display relevant page numbers.
- Show supporting text passages.
- Link answers to their evidence and original PDF page preview.
- Verify basic citation integrity in MVP (valid document ownership, valid page number, traceable chunk/passage; including deterministic reference resolution and conservative `REVIEW_REQUIRED` grounding status when a supported answer omits explicit citations).
- Distinguish supported information from uncertain responses and later-phase claim-level semantic verification.
- Allow users to verify generated answers.
- Handle deleted source documents cleanly in historical conversations without misleading or broken links.

### Module 6: Document Intelligence (Advanced Release)
- Generate document summaries.
- Extract important points.
- Identify key concepts.
- Generate questions from documents (future enhancement / extended intelligence).
- Compare multiple documents.
- Identify similarities and differences.
- Extract selected information into structured formats.

### Module 7: Multimodal Document Understanding
- Process text-based documents.
- Extract tables.
- Handle charts and diagrams.
- Support scanned documents through OCR.
- Explore visual question answering using suitable vision models.

### Module 8: Research Assistant & Structured Reports *(Core Research Reports Implemented in Phase 9)*
- Plan retrieval sections against selected completed PDFs or a curated collection.
- Search across authorized document collections or selected documents.
- Synthesize structured multi-section research reports with executive summaries, findings, and evidence-gap notices (`POST /api/v1/reports`).
- Verify citations deterministically (`VERIFIED`, `REVIEW_REQUIRED`, `FAILED`, `SOURCE_DELETED`), scrub quotations when sources are deleted, and export formatted PDFs.
- Extend later with broader multi-agent comparison and summarization workflows.

### Module 9: RAG Evaluation and Monitoring
- Implement a basic automated RAG evaluation suite in Phase 6 of the implementation plan (CLI/Pytest benchmark over a curated test dataset).
- Measure retrieval relevance.
- Evaluate answer faithfulness.
- Measure answer relevance.
- Track citation correctness.
- Monitor response latency.
- Track token usage where applicable.
- Maintain a test dataset for regression evaluation.
- Defer an interactive RAG evaluation dashboard UI to a future post-MVP release.

### Module 10: Security and User Management
- User authentication (included in MVP).
- Strict individual user ownership and isolated per-user data in MVP (role-based access control and team sharing deferred to Future Enhancements).
- Email-based password reset deferred until an email delivery mechanism is designed.
- Secure file handling.
- Input validation.
- Protection against malicious instructions embedded in documents.
- Safe AI agent execution.

## 6. Functional Requirements

The application must:

- Allow users to upload and manage multiple PDF documents.
- Support original PDF preview and download for the document owner.
- Process and index document content.
- Preserve page-level source information.
- Generate searchable embeddings.
- Support hybrid information retrieval (Advanced Release).
- Rerank retrieved passages (Advanced Release).
- Generate answers using relevant evidence.
- Provide verifiable citations with basic citation verification in MVP.
- Support multi-document conversations.
- Perform document summarization and comparison (Advanced Release).
- Handle questions with insufficient supporting information.
- Support document deletion across all data stores and strict individual user access control.
- Provide meaningful error handling.
- Maintain an automated evaluation test suite for system quality.

## 7. Non-Functional Requirements

**Accuracy:** Generated answers must be grounded in relevant document evidence.

**Reliability:** Processing and retrieval failures must be handled gracefully.

**Performance:** Retrieval and response generation should be efficient.

**Scalability:** Architecture should support additional documents and users.

**Security:** User documents and private information must remain protected.

**Maintainability:** Use modular, reusable and well-documented code.

**Usability:** Provide a clean interface for technical and non-technical users.

**Observability:** Important errors, processing stages and performance metrics should be traceable.

## 8. Initial Technology Direction

The final technology stack will be selected in the Architecture Document.

Proposed technologies:

- Frontend: React and Tailwind CSS.
- Backend: Python and FastAPI.
- Document processing: PyMuPDF.
- OCR: Tesseract.
- Embeddings: Sentence Transformers.
- Vector search: Qdrant or Chroma.
- Keyword retrieval: BM25.
- Reranking: Cross-encoder models.
- Database: SQLite (permanent primary relational database, managed via SQLAlchemy and Alembic).
- AI orchestration: Evaluate LangChain and LlamaIndex.
- Local model experimentation: Ollama or compatible local inference tools.

Technology choices must prioritize free and open-source options.

## 9. Project Scope

### MVP — Foundation
- User authentication (register, login, logout, current user) with strict single-user ownership.
- PDF upload (text-based PDFs) and original PDF preview/download.
- Multiple document management and processing status tracking.
- Text extraction and graceful flagging of scanned/image-only pages.
- Page-aware chunking.
- Embedding generation.
- Vector retrieval (semantic search).
- Basic AI question answering with insufficient-evidence handling.
- Page-level citations and basic deterministic citation verification.

### Advanced & Implemented Post-MVP Features *(Phase 8–9 Verified)*
- Collections (`collections`, `collection_documents`) for organizing completed PDFs with Ask AI and Research Report handoffs.
- Structured Research Report generation (`research_reports`, `report_documents`, `report_citations`) with deterministic citation verification, deleted-source privacy scrubbing, and formatted PDF export.
- Basic automated RAG evaluation suite (`run_rag_eval.py`, Phase 8 M3 / canonical Phase 6 harness).

### Remaining Advanced & Intelligent Release
- Hybrid search (semantic + BM25).
- Cross-encoder reranking and claim-level verification.
- Document summarization, key-point extraction, structured extraction, and side-by-side comparison.
- OCR for scanned documents (Tesseract).
- Multimodal processing (table, chart, and diagram understanding; visual question answering).

### Production Release
- Comprehensive regression evaluation, security hardening, and performance optimization.
- Monitoring and structured logging.
- Deployment and documentation.

## 10. Expected User Workflow

1. User registers or signs in.
2. User uploads one or more text-based PDF documents.
3. System validates and queues the documents for sequential local processing.
4. System extracts text, metadata and page references.
5. System generates embeddings and indexes the content.
6. User selects one or more processed documents in the AI Workspace (or organizes them into collections once the Advanced Release is available).
7. User asks a question.
8. Retrieval engine searches relevant passages (and reranks them in Advanced Release).
9. AI generates a context-aware, evidence-grounded response.
10. Citation system verifies references and displays supporting documents, pages, and PDF previews.
11. User can ask follow-up questions or request later-phase document analysis.

## 11. Success Criteria

The project will be successful when:

- Multiple PDFs can be uploaded and processed.
- Document content is indexed successfully.
- Relevant passages can be retrieved using hybrid search.
- Reranking improves retrieval quality on a test dataset.
- AI answers are supported by source evidence.
- Citations correctly identify supporting document pages.
- Unsupported questions are handled appropriately.
- Document comparison and summarization work correctly.
- Agentic research workflows produce traceable results.
- Evaluation metrics can be measured.
- Security and access control tests pass.
- The application works reliably through its main workflows.

## 12. Project Constraints

- Prioritize free and open-source technologies.
- Use local AI models wherever practical.
- Avoid mandatory paid API dependencies.
- Account for local hardware limitations (Windows 11 baseline with **8 GB DDR4 RAM**, CPU-first execution without assuming a dedicated GPU; ~19–23s/turn CPU latency observed with `qwen2.5:1.5b`).
- Develop features incrementally.
- Test AI-generated code before accepting it.
- Maintain documentation throughout development.
- Avoid unnecessary complexity and dependencies.

## 13. Future Enhancements

- Support additional file formats.
- Team sharing, document-level access permissions, and role-based access control (RBAC).
- Interactive RAG evaluation dashboard UI.
- Email-based password reset workflow (once email delivery is designed).
- Automated question generation from documents.
- Advanced knowledge graphs.
- Graph-based retrieval.
- Collaborative research workspaces.
- Advanced agent coordination.
- More sophisticated document analytics.
- External knowledge source integrations.
- Enterprise deployment options.

## 14. Open Technical Decisions

The following will be finalized in subsequent documentation:

- Frontend and backend architecture.
- Database schema (using SQLite as the permanent primary relational database).
- Vector database selection.
- Embedding model.
- LLM and local inference approach.
- Retrieval and reranking configuration.
- Agent framework and execution strategy.
- Authentication mechanism.
- Deployment infrastructure.

---

## 15. Change Log

| Version | Date | Summary of Changes |
|---|---|---|
| 2.4 | 2026-12-23 | Synchronized implemented Collections (M1/M2/M4) and Structured Research Reports + PDF export (M1/M3/M5) into Core Modules & Scope while preserving pending Hybrid Retrieval, Reranking, Document Summarization/Comparison, OCR, and Multimodal VQA milestones. |
| 2.3 | 2026-12-22 | Updated verified hardware baseline to **8 GB DDR4 RAM** (CPU-first Windows 11, ~19–23s/turn observed latency with `qwen2.5:1.5b`) and aligned MVP citation verification notes with `REVIEW_REQUIRED` conservative fallback behavior. |
| 2.2 | 2026-12-17 | Established SQLite as the permanent primary relational database (replacing PostgreSQL with no planned PostgreSQL migration or cloud DB dependency). |
| 2.1 | 2026-12-17 | Moved user authentication, original PDF preview/download, and basic citation verification into MVP; updated workflow to remove mandatory collection creation before upload; deferred collections, OCR, multimodal/VQA, RBAC/team sharing, email password reset, and interactive evaluation dashboard; aligned basic automated RAG evaluation with Phase 6; updated hardware baseline to 16 GB RAM. |
| 2.0 | Initial | Updated Draft PRD for DocuMind AI. |

---

**End of Document — DocuMind AI PRD v2.4**