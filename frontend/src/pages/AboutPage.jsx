import {
  AlertTriangle,
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  Compass,
  Cookie,
  Cpu,
  FileBarChart2,
  FileText,
  FileUp,
  FileWarning,
  FolderKanban,
  Info,
  LayoutDashboard,
  Lightbulb,
  Lock,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
  Trash2,
  Users,
  XCircle,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { UserJourneyFlowchart } from '../components/about/UserJourneyFlowchart'
import { Button } from '../components/ui/Button'
import { useMotionPreference } from '../hooks/useMotionPreference'
import { AppLayout } from '../layouts/AppLayout'

const TOC_ITEMS = [
  { id: 'introduction', label: 'A. Introduction' },
  { id: 'explore-pages', label: 'B. Explore Every Page' },
  { id: 'user-journey', label: 'C. User Journey Flowchart' },
  { id: 'citation-guide', label: 'D. Citation Guide' },
  { id: 'practical-tips', label: 'E. Practical Tips' },
  { id: 'privacy-security', label: 'F. Privacy & Security' },
  { id: 'limitations', label: 'G. Current Limitations' },
]

const PAGE_GUIDES = [
  {
    name: 'Dashboard',
    route: '/dashboard',
    icon: LayoutDashboard,
    accent: 'text-cyan-300 border-cyan-400/30 bg-cyan-500/12',
    purpose: 'At-a-glance command center summarizing your private PDF library and security session.',
    sees: 'Total uploaded PDF count, recent documents list with processing badges, access scope, session security status, and quick-launch buttons.',
    actions: 'Inspect recent uploads, click Ask AI on completed documents, or jump directly to Documents, Collections, Workspace, or Reports.',
    steps: [
      'Review your active session badge and recent PDF processing status.',
      'Use quick-action buttons to upload PDFs or launch Collections, AI Workspace, or Reports.',
    ],
    connectsTo: 'My Documents, Collections, AI Workspace, and Research Reports.',
  },
  {
    name: 'My Documents',
    route: '/documents',
    icon: FileText,
    accent: 'text-indigo-300 border-indigo-400/30 bg-indigo-500/12',
    purpose: 'Upload, process, inspect, preview, download, and manage your private text-based PDFs.',
    sees: 'Drag-and-drop PDF upload card (25 MB limit), live upload progress, search bar, status filter, document rows with size/pages, and pagination.',
    actions: 'Upload PDFs, poll QUEUED → PROCESSING → COMPLETED progress, preview original PDFs or extracted text, download files, launch Ask AI or Report, and delete documents.',
    steps: [
      'Drop or choose a text-based .pdf file and monitor sequential extraction progress.',
      'Click any PDF title or Preview to verify extracted pages or original layout.',
      'Click Ask AI or Report on any COMPLETED document.',
    ],
    connectsTo: 'Dashboard, Collections (document picker), AI Workspace (?documentId=...), and Research Reports.',
  },
  {
    name: 'Collections',
    route: '/collections',
    icon: FolderKanban,
    accent: 'text-violet-300 border-violet-400/30 bg-violet-500/12',
    purpose: 'Organise related completed PDFs into topic groups without duplicating files.',
    sees: 'Searchable, sortable collection cards (Recently updated, Name A–Z, Most documents), member PDF list, PDF count badges, and pagination.',
    actions: 'Create collections, rename or edit descriptions, add/remove completed PDFs, filter member documents, Ask AI across the collection, generate a collection Report, or delete collections safely.',
    steps: [
      'Click New Collection, give it a clear topic name, and optionally select initial completed PDFs.',
      'Use Add PDF to attach more completed files anytime.',
      'Click Ask AI or Generate Report to analyze the entire collection together.',
    ],
    connectsTo: 'My Documents (source PDFs), AI Workspace (?collectionId=...), and Research Reports (?collectionId=...).',
  },
  {
    name: 'AI Workspace',
    route: '/workspace',
    icon: MessageSquareText,
    accent: 'text-cyan-300 border-cyan-400/30 bg-cyan-500/12',
    purpose: 'Interactive multi-document Q&A grounded strictly in retrieved evidence from your PDFs.',
    sees: 'Conversation sidebar, attached PDF selector panel, chronological chat thread with starter prompts, and the Citations & Evidence panel.',
    actions: 'Create, rename, or delete conversations; attach/detach completed PDFs; ask questions and follow-ups; inspect citations and jump directly to cited PDF pages.',
    steps: [
      'Create a thread (or click Start AI Conversation when arriving from a document or collection).',
      'Verify the attached PDFs in the left selector panel.',
      'Ask a specific question, then click any source citation to jump straight to that PDF page.',
    ],
    connectsTo: 'My Documents (PDF preview modal), Collections (?collectionId=...), and Research Reports.',
  },
  {
    name: 'Research Reports',
    route: '/reports',
    icon: FileBarChart2,
    accent: 'text-emerald-300 border-emerald-400/30 bg-emerald-500/12',
    purpose: 'Generate structured multi-section research briefs with verified citations and PDF export.',
    sees: 'Searchable report directory with status filters, automatic generation progress polling, executive summary, evidence gaps, numbered findings, citation cards, and deleted-source notices.',
    actions: 'Queue new reports from up to 10 completed PDFs or a collection, inspect citations and open PDF pages, rename or delete reports, and export formatted multi-page PDFs.',
    steps: [
      'Click New Report, enter a clear title and research question, and select PDFs or a collection.',
      'Wait while the sequential local worker updates status from QUEUED → GENERATING → COMPLETED.',
      'Review sections, verify citation badges, and click Export PDF to download.',
    ],
    connectsTo: 'Collections (?collectionId=...), My Documents (citation PDF preview), and AI Workspace (Ask AI link).',
  },
  {
    name: 'About & Guide',
    route: '/about',
    icon: Compass,
    accent: 'text-indigo-200 border-indigo-400/35 bg-indigo-500/15',
    purpose: 'Interactive product manual explaining every workflow, citation badge, privacy safeguard, and system boundary.',
    sees: 'Clickable table of contents, page breakdown cards, visual user journey flowchart, citation badge decoder, practical tips, privacy guarantees, and honest limitations.',
    actions: 'Jump cleanly between guide sections via the table of contents, follow direct links to any workspace screen, or start immediately by uploading a PDF.',
    steps: [
      'Skim the visual flowchart in Section C to see how PDF upload leads to AI Workspace and Research Reports.',
      'Bookmark Section D when interpreting VERIFIED, REVIEW_REQUIRED, FAILED, and SOURCE_DELETED citations.',
    ],
    connectsTo: 'Links directly to every authenticated route across DocuMind AI.',
  },
]

const CITATION_GUIDES = [
  {
    status: 'VERIFIED',
    icon: CheckCircle2,
    badgeClass: 'border-emerald-400/35 bg-emerald-500/12 text-emerald-300',
    borderClass: 'border-emerald-400/25',
    meaning:
      'Deterministic SQLite verification confirmed an exact or whitespace-normalized match between the cited quote, page number, and your owned retrieved document chunk.',
    guidance:
      'Highest confidence source reference. Click "Open PDF Page" to inspect the surrounding original page context directly.',
  },
  {
    status: 'REVIEW_REQUIRED',
    icon: AlertTriangle,
    badgeClass: 'border-amber-400/35 bg-amber-500/12 text-amber-300',
    borderClass: 'border-amber-400/25',
    meaning:
      'The passage is linked to a real retrieved user-owned chunk, either through an approximate lexical match or deterministic server-side fallback when the local LLM omitted explicit citation tags.',
    guidance:
      'Open the cited PDF page and double-check the exact wording before relying on specific figures or wording.',
  },
  {
    status: 'FAILED',
    icon: XCircle,
    badgeClass: 'border-rose-500/35 bg-rose-500/12 text-rose-300',
    borderClass: 'border-rose-500/25',
    meaning:
      'Citation verification rejected this reference because the chunk ID was fabricated, outside the retrieved context, or inconsistent with the source passage.',
    guidance:
      'Treat as unverified. PDF page jumping is disabled on FAILED citations, and answers without any valid citations trigger insufficient-evidence protection.',
  },
  {
    status: 'SOURCE_DELETED',
    icon: FileWarning,
    badgeClass: 'border-slate-600/70 bg-slate-800/80 text-slate-300',
    borderClass: 'border-slate-700/80',
    meaning:
      'The referenced PDF was permanently deleted after the message or report was generated. Its document_id, chunk_id, and quoted_text were cleared from active records.',
    guidance:
      'Only the snapshot filename and page number remain for audit context. Private quotations and PDF preview links are removed for privacy.',
  },
]

const PRACTICAL_TIPS = [
  {
    title: 'Upload clear, text-based PDFs',
    detail:
      'Selectable-text PDFs up to 25 MB and 500 pages extract cleanest. Scanned or image-only PDFs are flagged cleanly as needing later-phase OCR.',
    icon: FileUp,
  },
  {
    title: 'Wait until processing reaches COMPLETED',
    detail:
      'Only COMPLETED documents have indexed 384-d vectors in sqlite-vec and can be attached to Collections, AI Workspace threads, or Research Reports.',
    icon: Cpu,
  },
  {
    title: 'Ask specific, concrete questions',
    detail:
      'Naming exact topics, metrics, systems, or sections improves semantic retrieval and helps local qwen2.5:1.5b quote verbatim evidence cleanly.',
    icon: MessageSquareText,
  },
  {
    title: 'Always inspect page-level citations',
    detail:
      'Use "Open PDF Page N" inside AI Workspace and Research Reports to confirm context, especially on REVIEW_REQUIRED badges.',
    icon: BookOpenCheck,
  },
  {
    title: 'Use Collections for related PDFs',
    detail:
      'Group project specs, papers, or quarterly reports into a Collection so both Ask AI and Research Reports share one curated scope.',
    icon: FolderKanban,
  },
  {
    title: 'Export completed reports to PDF',
    detail:
      'Once a report completes, use Export PDF to download a clean multi-page snapshot complete with executive summary, findings, and source status badges.',
    icon: FileBarChart2,
  },
]

export function AboutPage() {
  const { prefersReducedMotion } = useMotionPreference()

  function handleScrollToSection(event, sectionId) {
    event.preventDefault()
    const target = document.getElementById(sectionId)
    if (!target) {
      return
    }
    target.scrollIntoView({
      behavior: prefersReducedMotion ? 'auto' : 'smooth',
      block: 'start',
    })
    if (typeof target.focus === 'function') {
      target.focus({ preventScroll: true })
    }
  }

  return (
    <AppLayout>
      <div className="mx-auto max-w-6xl space-y-8 pb-8">
        {/* Hero / Start Here Banner */}
        <section className="glass-panel-elevated relative overflow-hidden rounded-2xl p-6 sm:p-8">
          <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
            <div className="max-w-3xl space-y-3">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-300">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                Complete Visual Product Guide
              </span>
              <h2 className="text-gradient-electric text-2xl font-semibold tracking-tight sm:text-3xl">
                About DocuMind AI &amp; First-Time User Guide
              </h2>
              <p className="text-sm leading-relaxed text-slate-300">
                Learn how DocuMind AI turns your private PDFs into a verifiable research
                environment—from uploading documents and organising Collections to asking grounded
                AI questions and exporting cited Research Reports.
              </p>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-3">
              <Link to="/documents">
                <Button size="md">
                  <FileUp className="h-4 w-4" aria-hidden="true" />
                  <span>Start Here: Upload Your First PDF</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </Link>
              <Link to="/workspace">
                <Button variant="secondary" size="md">
                  <MessageSquareText className="h-4 w-4" aria-hidden="true" />
                  <span>Open AI Workspace</span>
                </Button>
              </Link>
            </div>
          </div>
        </section>

        {/* Clickable Table of Contents */}
        <nav
          aria-label="Guide table of contents"
          className="glass-panel rounded-2xl p-4 sm:p-5"
        >
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            On This Guide
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {TOC_ITEMS.map((item) => (
              <a
                key={item.id}
                href={`#${item.id}`}
                onClick={(e) => handleScrollToSection(e, item.id)}
                className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-cyan-400/50 hover:bg-cyan-500/10 hover:text-cyan-200"
              >
                {item.label}
              </a>
            ))}
          </div>
        </nav>

        {/* SECTION A — Introduction */}
        <section
          id="introduction"
          tabIndex={-1}
          aria-labelledby="heading-introduction"
          className="glass-panel scroll-mt-6 rounded-2xl p-6 focus:outline-none space-y-5"
        >
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl border border-indigo-400/30 bg-indigo-500/15 p-2 text-indigo-300">
              <Info className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                Section A
              </span>
              <h3 id="heading-introduction" className="text-lg font-semibold text-white">
                What is DocuMind AI?
              </h3>
            </div>
          </div>

          <p className="text-sm leading-relaxed text-slate-300">
            DocuMind AI is a <strong className="text-white">local-first, evidence-grounded document research workspace</strong>{' '}
            built to run smoothly on an 8 GB DDR4 RAM Windows CPU system using FastAPI, React,
            permanent SQLite + <code className="text-cyan-200">sqlite-vec</code>, local{' '}
            <code className="text-cyan-200">BAAI/bge-small-en-v1.5</code> embeddings, and local Ollama
            (<code className="text-cyan-200">qwen2.5:1.5b</code>).
          </p>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-1.5">
              <h4 className="text-sm font-semibold text-white">Problems It Solves</h4>
              <p className="text-xs leading-relaxed text-slate-300">
                Eliminates manual Ctrl+F hunting across long PDFs and prevents untraceable AI
                answers by verifying quotes against exact retrieved pages in SQLite.
              </p>
            </div>

            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-1.5">
              <div className="flex items-center gap-2">
                <Users className="h-4 w-4 text-cyan-300" aria-hidden="true" />
                <h4 className="text-sm font-semibold text-white">Who Can Use It</h4>
              </div>
              <p className="text-xs leading-relaxed text-slate-300">
                Students studying textbooks and lecture notes, researchers comparing technical
                papers, and analysts reviewing internal reports or architecture specs.
              </p>
            </div>

            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-1.5">
              <h4 className="text-sm font-semibold text-white">What You Can Accomplish</h4>
              <p className="text-xs leading-relaxed text-slate-300">
                Upload and preview PDFs, organise Collections, hold multi-turn cited AI chats, and
                generate structured Research Reports exported directly to PDF.
              </p>
            </div>
          </div>
        </section>

        {/* SECTION B — Explore Every Page */}
        <section
          id="explore-pages"
          tabIndex={-1}
          aria-labelledby="heading-explore-pages"
          className="scroll-mt-6 space-y-4 focus:outline-none"
        >
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
              Section B
            </span>
            <h3 id="heading-explore-pages" className="text-xl font-semibold text-white">
              Explore Every Page
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              What each screen shows, what actions you can perform, and how workflows connect.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {PAGE_GUIDES.map((page) => {
              const Icon = page.icon
              return (
                <article
                  key={page.route}
                  className="glass-panel glass-card-3d flex flex-col justify-between rounded-2xl p-5 space-y-4"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <div className={`rounded-xl border p-2.5 ${page.accent}`}>
                          <Icon className="h-5 w-5" aria-hidden="true" />
                        </div>
                        <div>
                          <h4 className="text-base font-semibold text-white">{page.name}</h4>
                          <span className="text-xs text-slate-400">{page.route}</span>
                        </div>
                      </div>
                      <Link
                        to={page.route}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700/80 bg-slate-900/80 px-2.5 py-1 text-xs font-medium text-cyan-300 hover:border-cyan-400/50 hover:text-cyan-200"
                      >
                        <span>Open</span>
                        <ArrowRight className="h-3 w-3" aria-hidden="true" />
                      </Link>
                    </div>

                    <p className="text-xs leading-relaxed text-slate-200">{page.purpose}</p>

                    <div className="space-y-2 rounded-xl border border-slate-800/85 bg-slate-950/55 p-3.5 text-xs">
                      <p className="text-slate-300">
                        <strong className="text-white">What you see:</strong> {page.sees}
                      </p>
                      <p className="text-slate-300">
                        <strong className="text-white">Actions available:</strong> {page.actions}
                      </p>
                    </div>

                    <div>
                      <p className="text-xs font-semibold text-white">Step by step:</p>
                      <ol className="mt-1.5 list-decimal space-y-1 pl-4 text-xs leading-relaxed text-slate-300">
                        {page.steps.map((step, idx) => (
                          <li key={idx}>{step}</li>
                        ))}
                      </ol>
                    </div>
                  </div>

                  <p className="border-t border-slate-800/80 pt-3 text-[11px] text-slate-400">
                    <strong className="text-cyan-300">Connects to:</strong> {page.connectsTo}
                  </p>
                </article>
              )
            })}
          </div>
        </section>

        {/* SECTION C — Complete User Journey Flowchart */}
        <section
          id="user-journey"
          tabIndex={-1}
          aria-labelledby="heading-user-journey"
          className="glass-panel scroll-mt-6 rounded-2xl p-6 focus:outline-none space-y-5"
        >
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
              Section C
            </span>
            <h3 id="heading-user-journey" className="text-xl font-semibold text-white">
              Complete User Journey Flowchart
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              Follow your PDF from upload and sequential indexing into either interactive AI chat or
              structured PDF report synthesis.
            </p>
          </div>

          <UserJourneyFlowchart />
        </section>

        {/* SECTION D — Citation Guide */}
        <section
          id="citation-guide"
          tabIndex={-1}
          aria-labelledby="heading-citation-guide"
          className="scroll-mt-6 space-y-4 focus:outline-none"
        >
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
              Section D
            </span>
            <h3 id="heading-citation-guide" className="text-xl font-semibold text-white">
              Citation Verification Guide
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              Every answer and report section runs through deterministic verification against your
              SQLite chunk records. Here is what each badge means:
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {CITATION_GUIDES.map((item) => {
              const Icon = item.icon
              return (
                <article
                  key={item.status}
                  className={`glass-panel rounded-2xl border p-5 space-y-3 ${item.borderClass}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${item.badgeClass}`}
                    >
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{item.status}</span>
                    </span>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-200">{item.meaning}</p>
                  <p className="rounded-xl border border-slate-800/80 bg-slate-950/60 px-3 py-2 text-xs text-slate-300">
                    <strong className="text-white">How to interpret:</strong> {item.guidance}
                  </p>
                </article>
              )
            })}
          </div>
        </section>

        {/* SECTION E — Practical Tips */}
        <section
          id="practical-tips"
          tabIndex={-1}
          aria-labelledby="heading-practical-tips"
          className="glass-panel scroll-mt-6 rounded-2xl p-6 focus:outline-none space-y-5"
        >
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl border border-amber-400/30 bg-amber-500/12 p-2 text-amber-300">
              <Lightbulb className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                Section E
              </span>
              <h3 id="heading-practical-tips" className="text-lg font-semibold text-white">
                Practical Tips for Best Results
              </h3>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {PRACTICAL_TIPS.map((tip) => {
              const Icon = tip.icon
              return (
                <div
                  key={tip.title}
                  className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-2"
                >
                  <div className="flex items-center gap-2">
                    <Icon className="h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
                    <h4 className="text-sm font-semibold text-white">{tip.title}</h4>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-300">{tip.detail}</p>
                </div>
              )
            })}
          </div>
        </section>

        {/* SECTION F — Privacy and Security */}
        <section
          id="privacy-security"
          tabIndex={-1}
          aria-labelledby="heading-privacy-security"
          className="glass-panel scroll-mt-6 rounded-2xl p-6 focus:outline-none space-y-5"
        >
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl border border-emerald-400/30 bg-emerald-500/12 p-2 text-emerald-300">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                Section F
              </span>
              <h3 id="heading-privacy-security" className="text-lg font-semibold text-white">
                Implemented Privacy &amp; Security Controls
              </h3>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-1.5">
              <div className="flex items-center gap-2">
                <Cookie className="h-4 w-4 text-emerald-300" aria-hidden="true" />
                <h4 className="text-sm font-semibold text-white">
                  Secure Cookie-Based Authentication
                </h4>
              </div>
              <p className="text-xs leading-relaxed text-slate-300">
                Passwords use salted <code className="text-cyan-200">scrypt</code> hashing. Login
                issues an <code className="text-cyan-200">HttpOnly</code>{' '}
                <code className="text-cyan-200">documind_session</code> cookie backed by SHA-256
                token hashes in SQLite <code className="text-cyan-200">auth_sessions</code>, never
                JWTs in <code className="text-cyan-200">localStorage</code>. Signing out revokes the
                session server-side.
              </p>
            </div>

            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-1.5">
              <div className="flex items-center gap-2">
                <Lock className="h-4 w-4 text-emerald-300" aria-hidden="true" />
                <h4 className="text-sm font-semibold text-white">
                  Strict User-Owned Document Isolation
                </h4>
              </div>
              <p className="text-xs leading-relaxed text-slate-300">
                Every document, collection, vector lookup (<code className="text-cyan-200">vec_chunks</code>),
                conversation, report, and PDF file preview verifies that the authenticated{' '}
                <code className="text-cyan-200">user_id</code> owns the resource. PDFs are stored with
                server-generated UUID filenames outside public web directories.
              </p>
            </div>

            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-1.5">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-cyan-300" aria-hidden="true" />
                <h4 className="text-sm font-semibold text-white">
                  CSRF &amp; Prompt-Injection Defenses
                </h4>
              </div>
              <p className="text-xs leading-relaxed text-slate-300">
                Authenticated <code className="text-cyan-200">POST</code>,{' '}
                <code className="text-cyan-200">PATCH</code>, and{' '}
                <code className="text-cyan-200">DELETE</code> requests validate a double-submit{' '}
                <code className="text-cyan-200">documind_csrf</code> cookie against the{' '}
                <code className="text-cyan-200">X-CSRF-Token</code> header. Retrieved PDF passages
                are wrapped in sanitized{' '}
                <code className="text-cyan-200">&lt;document_evidence&gt;</code> delimiters so
                document text cannot override system rules.
              </p>
            </div>

            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-1.5">
              <div className="flex items-center gap-2">
                <Trash2 className="h-4 w-4 text-amber-300" aria-hidden="true" />
                <h4 className="text-sm font-semibold text-white">
                  Source Deletion &amp; Citation Privacy
                </h4>
              </div>
              <p className="text-xs leading-relaxed text-slate-300">
                Deleting a PDF removes the disk file, extracted pages, chunks, and{' '}
                <code className="text-cyan-200">sqlite-vec</code> embeddings, transitions citations
                to <code className="text-cyan-200">SOURCE_DELETED</code>, and clears stored{' '}
                <code className="text-cyan-200">quoted_text</code> so deleted source passages are no
                longer exposed. (Files on disk and local SQLite rows are protected by OS file
                permissions rather than application-layer at-rest encryption.)
              </p>
            </div>
          </div>
        </section>

        {/* SECTION G — Limitations */}
        <section
          id="limitations"
          tabIndex={-1}
          aria-labelledby="heading-limitations"
          className="glass-panel scroll-mt-6 rounded-2xl p-6 focus:outline-none space-y-4"
        >
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/12 p-2 text-rose-300">
              <AlertTriangle className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                Section G
              </span>
              <h3 id="heading-limitations" className="text-lg font-semibold text-white">
                Current Limitations &amp; Planned Capabilities
              </h3>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-2 text-xs leading-relaxed text-slate-300">
              <p className="text-sm font-semibold text-white">Current Runtime Behavior</p>
              <ul className="list-disc space-y-1.5 pl-4">
                <li>
                  <strong className="text-white">Local CPU latency:</strong> Because inference runs
                  locally on CPU (<code className="text-cyan-200">qwen2.5:1.5b</code> within an 8 GB
                  DDR4 RAM budget) with sequential single-worker execution, chat replies typically
                  take ~20–25 seconds and multi-section research reports ~1–2.5 minutes.
                </li>
                <li>
                  <strong className="text-white">Strict quote verification:</strong> Small local
                  models occasionally paraphrase short text spans inside their JSON quotes. When a
                  quote cannot be verified deterministically, DocuMind marks it{' '}
                  <code className="text-rose-300">FAILED</code> or flags{' '}
                  <code className="text-amber-300">insufficient_evidence</code> rather than
                  fabricating proof.
                </li>
                <li>
                  <strong className="text-white">Individual ownership only:</strong> Team sharing
                  and role-based access control (RBAC) are not implemented yet.
                </li>
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 space-y-2 text-xs leading-relaxed text-slate-300">
              <p className="text-sm font-semibold text-white">Not Yet Implemented</p>
              <ul className="list-disc space-y-1.5 pl-4">
                <li>Tesseract OCR for scanned or image-only PDFs</li>
                <li>BM25 keyword search, hybrid retrieval, and cross-encoder reranking</li>
                <li>Multimodal table, chart, diagram, and visual question answering (VQA)</li>
                <li>Dedicated document summarization, key-point, and side-by-side comparison UI</li>
                <li>Token-by-token streaming chat responses (current Q&amp;A is synchronous)</li>
                <li>User settings/profile persistence page and interactive RAG evaluation dashboard</li>
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-400/25 bg-indigo-950/25 px-4 py-3">
            <p className="text-xs text-slate-300">
              Ready to try the complete workflow with your own PDF?
            </p>
            <Link to="/documents">
              <Button size="sm">
                <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Go to My Documents</span>
              </Button>
            </Link>
          </div>
        </section>
      </div>
    </AppLayout>
  )
}
