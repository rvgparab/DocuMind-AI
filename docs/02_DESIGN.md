# DocuMind AI — UI/UX Design Document

**Version:** 1.6

**Status:** Implemented Dark Glassmorphism + Cinematic Motion + Collections & Research Reports UI

**Project:** DocuMind AI

---

## 1. Design Vision

DocuMind AI should feel like a modern, intelligent document research workspace.

The interface should make it easy for users to upload documents, organize research material, ask questions, explore evidence, and understand AI-generated results.

The design should prioritize:

- Simplicity and clarity
- Professional appearance
- Easy navigation
- Readable document content
- Visible and trustworthy citations
- Responsive layouts
- Consistent interactions

The product should look like a polished SaaS application rather than a basic college project.

## 2. Target Users

### 2.1 Students and Researchers
They use DocuMind AI to:
- Understand lengthy academic PDFs.
- Summarize research papers.
- Compare multiple documents.
- Find important information quickly.
- Generate answers with page references.

### 2.2 Businesses and Professionals
They use DocuMind AI to:
- Analyze reports and business documents.
- Extract important information.
- Compare policies and reports.
- Prepare research summaries.
- Find evidence across multiple documents.

## 3. Design Principles

1. **Evidence first:** Citations and supporting passages should be easy to locate.
2. **Clarity over complexity:** Advanced features should not make the interface confusing.
3. **User control:** Users should be able to manage their documents and conversations.
4. **Consistency:** Buttons, cards, forms, navigation, and layouts should follow common design patterns.
5. **Progressive disclosure:** Advanced options should appear only when needed.
6. **Responsive design:** The application should work on desktop, tablet, and mobile screens.

## 4. Visual Design Direction

### 4.1 Overall Style

- Modern AI SaaS dashboard.
- Minimal and clean interface.
- Professional typography.
- Subtle borders and shadows.
- Consistent spacing.
- Carefully selected accent colors.
- Clear visual hierarchy.

### 4.2 Theme

Current visual direction (aligned with implemented frontend foundation):
- Deep obsidian-navy dark glassmorphism (`#050816` base canvas) with translucent glass surfaces and controlled backdrop blur (`12px–16px`).
- Electric indigo (`#6366f1`), violet (`#8b5cf6`), and cyan (`#22d3ee`) primary/interactive accents, paired with high-contrast semantic colors for `COMPLETED`/`VERIFIED` (emerald), `QUEUED`/`REVIEW_REQUIRED` (amber), `FAILED` (rose), and `SOURCE_DELETED` (muted slate).
- Theme colors and motion variables are maintained through centralized CSS design tokens in `frontend/src/index.css`.

### 4.3 Typography

Use a clean sans-serif font such as Inter.

Typography hierarchy:
- Page headings: prominent and clear.
- Section headings: medium emphasis.
- Body text: comfortable to read.
- Metadata: smaller, muted text.
- Citations: visually distinct but unobtrusive.

### 4.4 UI Components

Reusable components should include:

- Primary and secondary buttons.
- Input fields and search bars.
- Document cards.
- Navigation sidebar.
- Header and profile menu.
- Status badges.
- Upload dropzone.
- Loading indicators.
- Empty states.
- Error messages.
- Confirmation dialogs.
- Citation cards.
- Chat message bubbles.
- Toast notifications.

## 5. Application Navigation

The main application should use a sidebar-based layout.

### Primary Navigation

1. Dashboard (`/dashboard`) — Implemented
2. My Documents (`/documents`) — Implemented
3. Collections (`/collections`) — Implemented (Phase 9 M4)
4. AI Workspace (`/workspace`) — Implemented
5. Research Reports (`/reports`) — Implemented (Phase 9 M5)
6. Settings — Planned (deferred until persisted settings APIs exist)

### Sidebar Behaviour

- Remains visible on desktop.
- Can collapse to icons.
- Uses a drawer or menu on smaller screens.
- Clearly highlights the active page.
- Provides access to account settings.

## 6. Main Application Screens

### 6.1 Landing Page

Purpose: Introduce DocuMind AI to visitors.

Sections:
- Navigation bar with logo and links.
- Hero section explaining the product.
- Primary call-to-action: Get Started.
- Key features overview.
- How It Works section.
- Use cases for students, researchers, and professionals.
- Footer.

### 6.2 Authentication

Screens:
- Sign Up (MVP)
- Login (MVP)
- Forgot Password (Deferred until an email delivery mechanism is designed)

Requirements:
- Email and password fields.
- Form validation.
- Clear error messages.
- Password visibility toggle.
- Loading state during authentication.
- Redirect users to the dashboard after successful login.

MVP authentication (Sign Up and Login) will be backed by the Phase 2 backend authentication APIs before protected screens are wired.

### 6.3 Dashboard

Purpose: Give users an overview of their workspace.

Main elements:
- Welcome message.
- Quick upload button.
- Total document count.
- Recent documents.
- Recent conversations.
- Quick actions.
- Processing status.

The dashboard should not overwhelm first-time users.

### 6.4 My Documents

Purpose: Manage uploaded documents.

Main elements:
- Page title and description.
- Upload document button.
- Search documents.
- Filter by file type or processing status.
- Grid/list view.
- Document cards or table.

Each document should display:
- File name.
- File type.
- Upload date.
- File size.
- Processing status.
- Available actions.

Available actions:
- Open / preview original PDF document.
- Download original PDF document.
- Ask questions.
- View details and processing status.
- Delete document.

### 6.5 Document Upload

The upload interface should provide:

- Drag-and-drop upload area.
- Browse files option.
- Supported file type information.
- File size restrictions.
- Upload progress.
- Processing status.
- Success and failure messages.

Initial supported format: text-based PDF.

In MVP, uploaded PDFs without extractable text (such as scanned or image-only PDFs) should report a clear processing status/message explaining that OCR is not yet enabled. Scanned PDF OCR and additional document formats will be introduced in later releases.

### 6.6 Collections *(Implemented — Phase 9 M4)*

Purpose: Organize completed PDFs into topic collections and launch scoped AI Workspace threads or Research Reports.

Implemented elements:
- Collection directory with search, client-side sorting (`Recently updated`, `Name (A–Z)`, `Most documents`), pagination, loading skeletons, empty state, and error/retry recovery.
- Create and edit/rename modal (`name`, optional `description`, optional initial completed PDFs).
- Collection detail view with document cards, status badges, in-collection search, PDF preview, **Add PDF** picker modal, **Remove** membership, **Ask AI** (`/workspace?collectionId=...`), and **Generate Report** (`/reports?collectionId=...`).
- Safe confirmation modal clarifying that deleting a collection preserves all underlying PDFs.

### 6.7 AI Workspace

This is the central document interaction screen.

Layout:

**Left Panel**
- Selected documents (MVP primary scope selector).
- Add documents option (MVP or via conversation update once supported).
- Collection selector (introduced in the later Collections release).

**Center Panel**
- Conversation history.
- User messages.
- AI responses.
- Question input area.
- Suggested prompts.

**Right Panel**
- Sources used in the answer.
- Document names.
- Page numbers.
- Supporting passages.
- Evidence details.

The layout should adapt to smaller screens by allowing panels to collapse or open separately.

### 6.8 AI Response Design

AI responses should be structured and readable.

Possible response elements:
- Direct answer.
- Explanation.
- Key points.
- Numbered steps or bullet points.
- Source citations.
- Supporting evidence.
- Insufficient information notice when the documents do not support an answer.

Citations should be clickable and open the relevant original PDF page preview or supporting evidence view.

When a previously cited document has been deleted by the user, historical conversation messages should clearly display a `"Source document deleted"` notice with a disabled preview link rather than showing broken or misleading references.

The interface must not present unsupported AI-generated claims as verified facts.

### 6.9 Document Comparison

Purpose: Compare information across two or more documents.

Planned interface:
- Document selection area.
- Comparison criteria or user question.
- Side-by-side or structured comparison results.
- Similarities.
- Differences.
- Supporting citations.

This feature belongs to a later implementation phase.

### 6.10 Research Reports *(Implemented — Phase 9 M5)*

Purpose: Present structured research generated asynchronously from selected completed PDFs or a collection.

Implemented elements:
- Reports directory with search, status filter (`COMPLETED`, `GENERATING`, `QUEUED`, `FAILED`), pagination, deleted-source indicators, and automatic background polling for in-progress reports.
- Report creation modal supporting **Selected PDFs** (`<= 10`) or **Collection** source scope, validation, and `429` cooldown display.
- Structured Report Reader displaying title, status badge, research question, source scope chips, executive summary, evidence gaps, numbered finding sections, `VERIFIED` / `REVIEW_REQUIRED` / `FAILED` / `SOURCE_DELETED` citation cards, `"Open PDF Page N"` preview jumping, deleted-source privacy warning banners (hiding scrubbed quotations and source links), rename modal, delete confirmation, and real PDF export (`GET /api/v1/reports/{id}/export?format=pdf`).

### 6.11 Settings

Possible sections:
- Profile settings.
- Account settings.
- Theme preferences.
- Data and privacy settings.
- Account deletion.

Only settings supported by implemented backend functionality should be enabled. Account deletion and persisted profile/theme settings will be enabled only after their corresponding backend endpoints are implemented.

Note: An interactive RAG Evaluation Dashboard is deferred to a future post-MVP release; automated RAG evaluation runs via CLI/testing tools rather than a dedicated UI screen.

## 7. Important User Flows

### Flow A: First-Time User

1. User opens DocuMind AI.
2. User selects Get Started.
3. User creates an account.
4. User enters the dashboard.
5. User uploads a PDF.
6. System processes the document.
7. User opens the AI Workspace.
8. User asks a question.
9. System returns an answer with citations.

### Flow B: Returning User

1. User logs in.
2. User enters the dashboard.
3. User opens an existing document (or collection in later releases).
4. User continues a previous conversation or starts a new one.
5. User reviews the answer and supporting evidence.

### Flow C: Multi-Document Research

1. User selects multiple documents.
2. User opens the AI Workspace.
3. User asks a question involving the selected documents.
4. System retrieves relevant evidence.
5. AI generates a structured response.
6. User reviews citations from different documents.

This flow will be implemented after the initial document Q&A workflow is stable.

## 8. UI States

Every major screen should account for the following states:

### Loading State
Show progress indicators while data is loading or documents are processing.

### Empty State
Explain what the user can do next when no documents, collections, or conversations exist.

### Error State
Display understandable error messages and an appropriate recovery action.

### Success State
Confirm successful actions such as uploading a document or creating a collection.

### Processing State
Clearly distinguish between backend processing statuses: `UPLOADED`, `QUEUED`, `PROCESSING`, `COMPLETED`, and `FAILED` (presented with user-friendly labels and clear error details when failed).

## 9. Responsive Design

Desktop:
- Full sidebar.
- Multi-panel AI Workspace.
- Grid or table document view.

Tablet:
- Collapsible sidebar.
- Flexible content layout.
- Adaptable workspace panels.

Mobile:
- Compact navigation.
- Single-column layouts.
- Panels accessible through drawers or separate views.
- Touch-friendly controls.

Desktop will be the primary development target initially, followed by responsive refinement.

## 10. Accessibility and Usability

- Maintain readable text contrast.
- Use clear labels for form fields.
- Provide visible keyboard focus.
- Use meaningful button labels.
- Do not rely on color alone to communicate status.
- Ensure interactive elements are keyboard accessible.
- Display useful validation and error messages.

## 11. MVP Screen Priority

The first working version should focus on:

1. Login and Sign Up.
2. Dashboard.
3. My Documents (including original PDF preview/download).
4. PDF Upload.
5. Document Processing Status.
6. AI Workspace (document-based selection).
7. Chat with Uploaded PDFs.
8. Evidence, Page-Level Citations, and Basic Verification Indicators.

Later releases can introduce:
- Forgot Password (once email delivery is designed).
- Collections.
- Multi-document research and comparison.
- Research reports.
- Scanned PDF OCR and multimodal document analysis.
- Advanced agent workflows.
- Interactive RAG evaluation dashboard.

## 12. Design Implementation Guidelines

- Build reusable React components.
- Use Tailwind CSS for styling.
- Keep page layouts separate from reusable UI components.
- Maintain consistent spacing and typography.
- Use Lucide icons where appropriate.
- Follow the purposeful **Animation Design System** (Section 13) and avoid decorative animations that interfere with reading, typing, or citation verification.
- Provide meaningful feedback for user actions.
- Keep frontend components ready for backend API integration.
- Do not use mock data as a substitute for real backend functionality in the completed application.

## 13. Animation Design System & Motion Graphics Architecture

### 13.1 Layered Motion Technology Stack
DocuMind AI separates **cinematic 3D/shader motion graphics** from **UI interaction animations** and **backend-dependent progress states**:
- **3D Environments & Procedural Visuals (`three` direct, lazy-loaded):** Used strictly for the Landing Page particle/neural environment and Authentication holographic 3D intelligence orb via a single active `WebGLRenderer` wrapper with full resource disposal and graceful CSS/SVG fallback when WebGL is unavailable or disabled. (`@react-three/fiber` is avoided to prevent React 19 reconciler overhead and extra dependency weight.)
- **Timeline, Text & Scroll Choreography (`gsap` + `ScrollTrigger`):** Drives coordinated Landing hero reveals, scroll-triggered section choreography, and Dashboard staggered KPI entrances via `gsap.context()` and `gsap.matchMedia()` for deterministic cleanup and reduced-motion compliance.
- **GLSL Shaders & Film Grain:** A single lightweight custom `ShaderMaterial` renders procedural fluid gradients/aurora depth (no heavy `EffectComposer` bloom or multi-pass FBO postprocessing). Subtle cinematic film grain is applied via a low-cost SVG turbulence/CSS grain overlay (`opacity: 0.03–0.05`, paused on reduced motion) decoupled from WebGL so tactile texture works everywhere.
- **CSS Transitions, SVG & Native APIs (Core UI Layer):** Handles glass hover/focus luminescence, button micro-feedback, upload Progress Rings, Striped Bars, coarse Progress Steps, Wave Dots, Search Lens, Marker Highlight, and fallback animations with zero WebGL dependency.

### 13.2 Global Motion Tokens
All UI durations, curves, and stagger rules are maintained in `frontend/src/index.css` and mirrored in GSAP motion defaults:

| Token | Value | Purpose |
|---|---|---|
| `--motion-instant` | `120ms` | Press micro-feedback, button active state, icon toggles |
| `--motion-fast` | `180ms` | Hover border glow, focus ring, input transitions, citation pill hover |
| `--motion-base` | `260ms` | Panel/modal entrance (`fadeUpIn`), drawer slide-in, 3D card tilt |
| `--motion-slow` | `420ms` | Scroll reveals, mask rise text reveals, count-up transitions |
| `--motion-ambient` | `16s–24s` | Background gradient shift, CSS fallback orb/ring drift |
| `--ease-standard` | `cubic-bezier(0.22, 1, 0.36, 1)` | Default UI entrances, drawers, card tilt, modals (GSAP `power3.out`) |
| `--ease-exit` | `cubic-bezier(0.4, 0, 1, 1)` | Closing tooltips/drawers quickly |
| `--ease-spring-soft` | `cubic-bezier(0.34, 1.56, 0.64, 1)` | Subtle Spring Pop badges and interactive confirmations |
| `--stagger-step` | `45ms` | Card/word/list item stagger step (capped at 6 items / `270ms` max total delay) |

### 13.3 Screen-Specific Motion & Graphics Specifications

**A. Landing Page (Full Cinematic Showcase)**
- **3D WebGL Environment:** Lazy-loaded Three.js particle + neural-lattice scene (capped at `<= 800` particles / `<= 120` connecting line segments on desktop; `<= 250` particles on mobile; `<= 2` pixel ratio `1.5` cap) over a subtle fluid GLSL gradient backdrop.
- **Film Grain & Lighting:** Non-interactive atmospheric SVG/CSS grain overlay (`pointer-events-none`) plus soft indigo/violet/cyan ambient washes.
- **GSAP Choreography:** Hero Masked Word Stagger headline entrance, `ScrollTrigger` section reveals (`once: true`), optional lightweight horizontal capability marquee, and fine-pointer 3D hover tilt (`.glass-card-3d`).
- **Fallback:** Renders existing CSS `AmbientBackdrop` + static gradient hero seamlessly if WebGL is unsupported or fails context creation.

**B. Authentication (`/login`, `/register`)**
- **Holographic 3D Intelligence Core:** Subtle WebGL 3D glowing intelligence orb with soft translucent orbital rings and ambient particles (falling back cleanly to the CSS 3D `IntelligenceOrb` when WebGL is disabled or reduced motion is requested).
- **Legibility First:** Auth glass card (`.glass-card-auth`) maintains high contrast, crisp inner specular highlights, focus glow, and unobstructed form interaction (`z-10` above decorative backdrop).

**C. Dashboard (`/dashboard`)**
- **Subdued Atmospheric Identity:** Low-intensity ambient backdrop (CSS `AmbientBackdrop` or low-particle idle drift — never competing with KPI readability).
- **GSAP Staggered Entrances:** Staggered entrance on KPI stat cards and architecture pillar cards, real integer count-up on `totalDocuments` from `/api/v1/documents`, Spring Pop badge polish, and Skeleton Shimmer while loading.

**D. AI Workspace (`/workspace`), Collections (`/collections`) & Research Reports (`/reports`)**
- **Low-Motion Reading & Synthesis Environments:** Heavy WebGL scenes are **disabled** on `/workspace`, `/collections`, and `/reports` to preserve 8 GB DDR4 RAM and CPU headroom for PDF rendering, FastEmbed, and local Ollama inference, while keeping clean dark obsidian/navy glass surfaces (`#050816`), indigo/violet/cyan gradients, `AmbientBackdrop`, accessible mobile/desktop panels, and reduced-motion compliance.
- **Reactive Retrieval & Citation Feedback:** Pre-response **Wave Dots** + **Search Lens** + optional lightweight reactive intelligence pulse while synchronous `POST /api/v1/conversations/{conversation_id}/messages` runs; smooth message entrances; **Marker Highlight** emphasis when selecting citations; crisp source panel transitions.
- **Honest Streaming Boundary:** With the current synchronous `POST /api/v1/conversations/{id}/messages` endpoint, true token-by-token **AI streaming text** **requires a future backend SSE/WebSocket streaming endpoint** (and must never emit unverified citations before `CitationVerifier` finishes).

**E. Document Management (`/documents`)**
- **Upload Transfer Progress:** Genuine byte-level `0–100%` progress from `XMLHttpRequest.upload.onprogress` rendered via an SVG **Progress Ring** and animated **Striped Bar**.
- **Processing Milestones (Honest Backend Boundary):** With `GET /api/v1/documents/{document_id}/status` exposing `UPLOADED`, `QUEUED`, `PROCESSING`, `COMPLETED`, and `FAILED`, the UI renders a **Dual Ring** + **4 coarse milestone Progress Steps** (`Uploaded -> Queued -> Processing -> Completed/Failed`). Granular sub-stage progress (`Extracting -> Chunking -> Embedding -> Indexing`) **must never be simulated or faked** and requires future backend `processing_stage`/`progress_percent` API exposure.
- **State Transitions:** Smooth entrance/dismissal transitions for upload success, extraction failure notices, and delete confirmation modals.

### 13.4 Performance Budgets, WebGL Fallbacks & Accessibility
- **8 GB DDR4 RAM CPU-First Constraints:** Use **at most 1 active `WebGLRenderer`** at any time; lazy-load Three.js + GSAP only where needed via `React.lazy()`; cap pixel ratio at `Math.min(window.devicePixelRatio, 1.5)`; avoid `EffectComposer`, multi-pass bloom, and shadow maps; pause `requestAnimationFrame` automatically on `document.hidden` or off-screen visibility (`IntersectionObserver`).
- **WebGL Context Loss & No-WebGL Fallback:** Listen for `webglcontextlost` / `webglcontextrestored`, dispose all geometries/materials/buffers/renderers cleanly on unmount, and render the CSS/SVG dark-glass fallback automatically whenever WebGL is unavailable.
- **`prefers-reduced-motion`:** Honor `@media (prefers-reduced-motion: reduce)` and `gsap.matchMedia()` — halt continuous particle/shader/grain/orb loops, skip 3D tilt/parallax, render immediate reveals, and jump numeric count-ups directly to final values.
- **Non-Interference Rule:** Decorative canvases and grain overlays must always use `pointer-events: none` and `aria-hidden="true"`, and never obscure focus outlines, form inputs, typing, or citation inspection.

## 14. Open Design Decisions

The following decisions can be refined during continued UI prototyping:

- Final logo and branding polish.
- Final dashboard KPI density and analytics widgets.
- Grid versus list default for documents.
- Detailed mobile workspace interaction refinements.
- Final shader/particle density tuning across CPU-only Windows 11 **8 GB DDR4 RAM** hardware.

---

## 15. Change Log

| Version | Date | Summary of Changes |
|---|---|---|
| 1.6 | 2026-12-23 | Synchronized implemented navigation, Collections UI (M4), Research Reports & PDF Export UI (M5), and implemented lazy-loaded WebGL/GSAP motion architecture (`LandingNeuralCanvas`, `AuthOrbCanvas`) while keeping WebGL disabled on Collections, Workspace, and Reports. |
| 1.5 | 2026-12-22 | Updated hardware performance budget references from 16 GB RAM to verified **8 GB DDR4 RAM** CPU-first baseline. |
| 1.4 | 2026-12-18 | Upgraded Section 13 to the Cinematic Motion Graphics Architecture integrating lazy-loaded `three` (direct, non-R3F), `gsap` + `ScrollTrigger`, lightweight GLSL fluid shader + decoupled SVG/CSS film grain, single-renderer/DPR-capped 16 GB CPU-first performance budgets, automatic non-WebGL CSS fallback, and strict separation from backend-dependent streaming/stage-progress APIs. |
| 1.3 | 2026-12-18 | Added Section 13 (Animation Design System & Motion Engineering) covering zero-dependency CSS/SVG/native motion architecture, global duration/easing/stagger tokens, screen-level animation specs, honest synchronous-chat/coarse-processing backend boundaries, and 16 GB CPU-first reduced-motion rules; aligned Section 4.2 with the implemented dark glassmorphism theme. |
| 1.2 | 2026-12-17 | Reviewed for permanent SQLite relational database decision; confirmed no UI/UX changes are required. |
| 1.1 | 2026-12-17 | Added original PDF preview/download and basic citation verification to MVP screens; deferred Forgot Password until email delivery exists; aligned processing status states (`UPLOADED`, `QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`); added deleted-source citation handling in chat history; clarified Collection selector as later-release and interactive evaluation dashboard as deferred. |
| 1.0 | Initial | Initial UI/UX Design Specification. |

---

**End of Document — DocuMind AI UI/UX Design Specification v1.6**