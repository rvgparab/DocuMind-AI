import {
  ArrowDown,
  BookOpenCheck,
  CheckCircle2,
  Cpu,
  Download,
  FileBarChart2,
  FileSearch,
  FileUp,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  LogIn,
  MessageSquareText,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'

function FlowConnector({ label = '' }) {
  return (
    <div className="flex flex-col items-center py-1.5" aria-hidden="true">
      <div className="h-5 w-px bg-gradient-to-b from-indigo-400/70 to-cyan-400/70" />
      {label && (
        <span className="my-1 rounded-full border border-slate-700/80 bg-slate-900/90 px-2.5 py-0.5 text-[10px] font-medium tracking-wide text-slate-300">
          {label}
        </span>
      )}
      <ArrowDown className="h-4 w-4 text-cyan-400" />
    </div>
  )
}

function FlowStepNode({
  stepNumber,
  title,
  description,
  icon: Icon,
  accent = 'indigo',
  badge = '',
  to = '',
}) {
  const accentStyles = {
    indigo: 'border-indigo-400/35 bg-indigo-500/12 text-indigo-300',
    cyan: 'border-cyan-400/35 bg-cyan-500/12 text-cyan-300',
    violet: 'border-violet-400/35 bg-violet-500/12 text-violet-300',
    emerald: 'border-emerald-400/35 bg-emerald-500/12 text-emerald-300',
  }

  const content = (
    <div className="glass-panel glass-card-3d flex items-start gap-3.5 rounded-2xl p-4 text-left">
      <div className={`shrink-0 rounded-xl border p-2.5 ${accentStyles[accent] || accentStyles.indigo}`}>
        <Icon className="h-5 w-5" aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
            Step {stepNumber}
          </span>
          {badge && (
            <span className="rounded-full border border-slate-700 bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-300">
              {badge}
            </span>
          )}
        </div>
        <h4 className="mt-0.5 text-sm font-semibold text-white">{title}</h4>
        <p className="mt-1 text-xs leading-relaxed text-slate-300">{description}</p>
      </div>
    </div>
  )

  if (to) {
    return (
      <Link
        to={to}
        className="block w-full rounded-2xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400"
      >
        {content}
      </Link>
    )
  }

  return content
}

function SubStepCard({ label, detail, icon: Icon }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-slate-800/90 bg-slate-950/65 px-3 py-2.5">
      <Icon className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
      <div className="min-w-0">
        <p className="text-xs font-semibold text-white">{label}</p>
        <p className="text-[11px] leading-relaxed text-slate-400">{detail}</p>
      </div>
    </div>
  )
}

export function UserJourneyFlowchart() {
  return (
    <div className="space-y-6">
      {/* Core linear onboarding & ingestion trunk */}
      <div className="mx-auto flex max-w-2xl flex-col items-stretch">
        <FlowStepNode
          stepNumber="1"
          title="Register / Login"
          description="Authenticate using your personal account. HttpOnly session cookies and double-submit CSRF tokens protect your workspace."
          icon={LogIn}
          accent="indigo"
          badge="Cookie Session"
        />

        <FlowConnector />

        <FlowStepNode
          stepNumber="2"
          title="Dashboard"
          description="Check your private PDF count, inspect recent documents, verify active security status, and launch any core workflow."
          icon={LayoutDashboard}
          accent="cyan"
          badge="/dashboard"
          to="/dashboard"
        />

        <FlowConnector />

        <FlowStepNode
          stepNumber="3"
          title="Upload PDF in My Documents"
          description="Drag-and-drop or browse text-based PDF files up to 25 MB (max 500 pages). Real-time byte progress updates as the file uploads."
          icon={FileUp}
          accent="violet"
          badge="/documents"
          to="/documents"
        />

        <FlowConnector label="Queued automatically" />

        <FlowStepNode
          stepNumber="4"
          title="PDF Validation & Processing"
          description="Backend verifies file extension, MIME type, %PDF- magic bytes, and page/character limits, then tracks UPLOADED → QUEUED → PROCESSING."
          icon={Cpu}
          accent="indigo"
          badge="max_concurrency = 1"
        />

        <FlowConnector label="Sequential worker" />

        <FlowStepNode
          stepNumber="5"
          title="Text Extraction & Indexing"
          description="PyMuPDF extracts text page by page, builds 1,000-character chunks with overlap, and indexes 384-d BAAI/bge-small-en-v1.5 vectors into sqlite-vec."
          icon={CheckCircle2}
          accent="emerald"
          badge="Status: COMPLETED"
        />

        <FlowConnector label="Ready for research" />

        {/* Decision Diamond / Card */}
        <div className="rounded-2xl border border-violet-400/40 bg-gradient-to-br from-indigo-950/75 via-slate-950/85 to-violet-950/65 p-5 shadow-[0_0_32px_-14px_rgba(139,92,246,0.65)]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-400/40 bg-violet-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-violet-200">
              <GitBranch className="h-3.5 w-3.5" aria-hidden="true" />
              Decision Point (Optional)
            </span>
            <Link
              to="/collections"
              className="text-xs font-medium text-cyan-300 hover:text-cyan-200 hover:underline"
            >
              Open Collections &rarr;
            </Link>
          </div>
          <h4 className="mt-2.5 text-base font-semibold text-white">
            Organise documents into Collections? (Optional)
          </h4>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            Group completed PDFs by project, course, or topic in{' '}
            <strong className="text-white">Collections</strong> to launch scoped chats or reports
            in one click—or skip collections and pick individual PDFs directly in{' '}
            <strong className="text-white">AI Workspace</strong> or{' '}
            <strong className="text-white">Research Reports</strong>.
          </p>
        </div>
      </div>

      {/* Responsive Branch Connector (SVG on lg+, clean stacked divider on mobile) */}
      <div className="hidden lg:block" aria-hidden="true">
        <svg viewBox="0 0 800 56" className="mx-auto h-14 w-full max-w-4xl">
          <defs>
            <linearGradient id="flowSplitGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#22d3ee" stopOpacity="0.85" />
              <stop offset="50%" stopColor="#818cf8" stopOpacity="0.9" />
              <stop offset="100%" stopColor="#a78bfa" stopOpacity="0.85" />
            </linearGradient>
          </defs>
          <path
            d="M 400 0 L 400 22 M 200 22 L 600 22 M 200 22 L 200 52 M 600 22 L 600 52"
            fill="none"
            stroke="url(#flowSplitGrad)"
            strokeWidth="2"
            strokeLinecap="round"
          />
          <polygon points="194,46 206,46 200,55" fill="#22d3ee" />
          <polygon points="594,46 606,46 600,55" fill="#a78bfa" />
        </svg>
      </div>

      <div className="flex flex-col items-center py-1 lg:hidden" aria-hidden="true">
        <div className="h-5 w-px bg-gradient-to-b from-violet-400/70 to-cyan-400/70" />
        <span className="my-1 rounded-full border border-slate-700 bg-slate-900 px-2.5 py-0.5 text-[10px] font-medium text-slate-300">
          Choose Path A, Path B, or both independently
        </span>
        <ArrowDown className="h-4 w-4 text-cyan-400" />
      </div>

      {/* Two Independent Parallel Workflow Paths */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Path A: AI Workspace */}
        <article className="glass-panel-elevated flex flex-col rounded-2xl border border-cyan-400/30 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3.5">
            <div className="flex items-center gap-2.5">
              <div className="rounded-xl border border-cyan-400/35 bg-cyan-500/15 p-2 text-cyan-300">
                <MessageSquareText className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                  Path A · Interactive Q&amp;A
                </span>
                <h4 className="text-base font-semibold text-white">AI Workspace</h4>
              </div>
            </div>
            <Link
              to="/workspace"
              className="rounded-lg border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-1 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20"
            >
              Open Workspace
            </Link>
          </div>

          <div className="mt-4 space-y-2.5">
            <SubStepCard
              icon={FolderKanban}
              label="1. Scope PDFs or Collection"
              detail="Attach completed PDFs manually or start from a document or collection."
            />
            <SubStepCard
              icon={MessageSquareText}
              label="2. Ask Questions"
              detail="Submit specific natural-language questions and multi-turn follow-ups."
            />
            <SubStepCard
              icon={FileSearch}
              label="3. Retrieve Evidence"
              detail="Semantic search fetches top matching user-owned chunks from sqlite-vec."
            />
            <SubStepCard
              icon={Sparkles}
              label="4. Generate Grounded Answer"
              detail="Local Ollama (qwen2.5:1.5b) synthesizes an answer bounded by retrieved evidence."
            />
            <SubStepCard
              icon={BookOpenCheck}
              label="5. Inspect Citations"
              detail="Check VERIFIED / REVIEW_REQUIRED status badges and jump to exact PDF pages."
            />
          </div>
        </article>

        {/* Path B: Research Reports */}
        <article className="glass-panel-elevated flex flex-col rounded-2xl border border-indigo-400/30 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3.5">
            <div className="flex items-center gap-2.5">
              <div className="rounded-xl border border-indigo-400/35 bg-indigo-500/15 p-2 text-indigo-300">
                <FileBarChart2 className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <span className="text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
                  Path B · Structured Synthesis
                </span>
                <h4 className="text-base font-semibold text-white">Research Reports</h4>
              </div>
            </div>
            <Link
              to="/reports"
              className="rounded-lg border border-indigo-400/30 bg-indigo-500/10 px-2.5 py-1 text-xs font-medium text-indigo-200 hover:bg-indigo-500/20"
            >
              Open Reports
            </Link>
          </div>

          <div className="mt-4 space-y-2.5">
            <SubStepCard
              icon={FolderKanban}
              label="1. Select PDFs or Collection"
              detail="Pick up to 10 completed PDFs directly or choose an entire owned collection."
            />
            <SubStepCard
              icon={Cpu}
              label="2. Generate Report"
              detail="Queued fairly behind ingestion (2:1 sequential worker); live status polls automatically."
            />
            <SubStepCard
              icon={BookOpenCheck}
              label="3. Inspect Sections & Citations"
              detail="Read executive summary, evidence gaps, numbered findings, and source badges."
            />
            <SubStepCard
              icon={Download}
              label="4. Export PDF"
              detail="Download a formatted multi-page PDF complete with verified citations and notices."
            />
          </div>
        </article>
      </div>

      {/* Independence Callout */}
      <div className="rounded-xl border border-cyan-400/25 bg-slate-950/60 px-4 py-3 text-xs leading-relaxed text-slate-300">
        <strong className="text-cyan-200">Independent &amp; Connected:</strong> You can run{' '}
        <strong className="text-white">AI Workspace</strong> and{' '}
        <strong className="text-white">Research Reports</strong> completely independently once a PDF
        reaches <code className="text-emerald-300">COMPLETED</code> status—or connect them through{' '}
        <strong className="text-white">Collections</strong> and direct <strong className="text-white">Ask AI</strong>{' '}
        links inside any document or report view.
      </div>
    </div>
  )
}
