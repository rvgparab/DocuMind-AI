import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  FileBarChart2,
  FileText,
  FolderKanban,
  MessageSquareText,
  ShieldCheck,
  UserCheck,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { DocumentStatusBadge } from '../components/documents/DocumentStatusBadge'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { useAuth } from '../hooks/useAuth'
import { AppLayout } from '../layouts/AppLayout'
import { documentService } from '../services/documentService'

export function DashboardPage() {
  const { user } = useAuth()
  const [totalDocuments, setTotalDocuments] = useState(null)
  const [recentDocuments, setRecentDocuments] = useState([])
  const [isLoadingDocs, setIsLoadingDocs] = useState(true)
  const [docsError, setDocsError] = useState('')

  useEffect(() => {
    let active = true
    async function loadSummary() {
      setIsLoadingDocs(true)
      setDocsError('')
      try {
        const result = await documentService.listDocuments({ page: 1, pageSize: 5 })
        if (active) {
          setTotalDocuments(result?.total ?? 0)
          setRecentDocuments(result?.items || [])
        }
      } catch (err) {
        if (active) {
          setDocsError(err.message || 'Unable to load document summary.')
        }
      } finally {
        if (active) {
          setIsLoadingDocs(false)
        }
      }
    }
    loadSummary()
    return () => {
      active = false
    }
  }, [])

  const formattedCreatedDate = user?.created_at
    ? new Date(user.created_at).toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      })
    : '—'

  return (
    <AppLayout>
      <div className="mx-auto max-w-5xl space-y-6">
        {/* Welcome Header */}
        <section className="glass-panel-elevated rounded-2xl p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-0.5 text-xs font-medium text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Authenticated Session Active
              </span>
              <h2 className="text-gradient-electric mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">
                Welcome, {user?.full_name}
              </h2>
              <p className="mt-1.5 text-sm text-slate-400">
                Your DocuMind AI workspace is protected by HttpOnly session cookies and strict
                individual document ownership.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <Link to="/workspace">
                <Button size="md">
                  <MessageSquareText className="h-4 w-4" aria-hidden="true" />
                  <span>Open AI Workspace</span>
                </Button>
              </Link>
              <Link to="/collections">
                <Button variant="secondary" size="md">
                  <FolderKanban className="h-4 w-4" aria-hidden="true" />
                  <span>Collections</span>
                </Button>
              </Link>
              <Link to="/reports">
                <Button variant="secondary" size="md">
                  <FileBarChart2 className="h-4 w-4" aria-hidden="true" />
                  <span>Reports</span>
                </Button>
              </Link>
              <Link to="/documents">
                <Button variant="secondary" size="md">
                  <FileText className="h-4 w-4" aria-hidden="true" />
                  <span>Documents</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </Link>
            </div>
          </div>
        </section>

        {/* 3D KPI Stat Cards */}
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="glass-panel glass-card-3d rounded-2xl p-4">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Uploaded PDFs
              </span>
              <div className="rounded-lg border border-indigo-400/25 bg-indigo-500/15 p-1.5 text-indigo-300">
                <FileText className="h-4 w-4" aria-hidden="true" />
              </div>
            </div>
            <div className="mt-3">
              {isLoadingDocs ? (
                <div className="skeleton-shimmer h-7 w-16 rounded-md" />
              ) : (
                <p className="text-2xl font-semibold text-white">{totalDocuments ?? '—'}</p>
              )}
              <p className="mt-0.5 text-xs text-slate-400">Private library items</p>
            </div>
          </div>

          <div className="glass-panel glass-card-3d rounded-2xl p-4">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Access Scope
              </span>
              <div className="rounded-lg border border-cyan-400/25 bg-cyan-500/15 p-1.5 text-cyan-300">
                <UserCheck className="h-4 w-4" aria-hidden="true" />
              </div>
            </div>
            <p className="mt-3 text-lg font-semibold text-white">
              {user?.role} <span className="text-xs font-normal text-cyan-300">(Individual)</span>
            </p>
            <p className="mt-0.5 truncate text-xs text-slate-400">{user?.email}</p>
          </div>

          <div className="glass-panel glass-card-3d rounded-2xl p-4">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Session Security
              </span>
              <div className="rounded-lg border border-emerald-400/25 bg-emerald-500/15 p-1.5 text-emerald-300">
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              </div>
            </div>
            <p className="mt-3 text-lg font-semibold text-emerald-300">HttpOnly + CSRF</p>
            <p className="mt-0.5 text-xs text-slate-400">Strict per-user isolation</p>
          </div>

          <div className="glass-panel glass-card-3d rounded-2xl p-4">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Member Since
              </span>
              <div className="rounded-lg border border-violet-400/25 bg-violet-500/15 p-1.5 text-violet-300">
                <Calendar className="h-4 w-4" aria-hidden="true" />
              </div>
            </div>
            <p className="mt-3 text-lg font-semibold text-white">{formattedCreatedDate}</p>
            <p className="mt-0.5 text-xs text-slate-400">Verified local workspace</p>
          </div>
        </section>

        {/* Recent documents section */}
        <section className="glass-panel rounded-2xl p-6">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-semibold text-white">Recent Documents</h3>
              <p className="text-xs text-slate-400">Latest PDFs in your private storage</p>
            </div>
            <Link
              to="/documents"
              className="text-xs font-medium text-cyan-300 hover:text-cyan-200 hover:underline"
            >
              View all
            </Link>
          </div>

          {isLoadingDocs ? (
            <div className="mt-4 space-y-2.5">
              {[1, 2, 3].map((idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between rounded-xl border border-slate-800/80 bg-slate-950/40 px-4 py-3"
                >
                  <div className="skeleton-shimmer h-4 w-48 rounded" />
                  <div className="skeleton-shimmer h-5 w-20 rounded-full" />
                </div>
              ))}
            </div>
          ) : docsError ? (
            <Alert variant="error" className="mt-4">
              {docsError}
            </Alert>
          ) : recentDocuments.length === 0 ? (
            <div className="mt-4 rounded-xl border border-dashed border-slate-700/80 bg-slate-950/45 p-6 text-center">
              <p className="text-sm font-medium text-slate-200">No PDFs uploaded yet</p>
              <p className="mt-1 text-xs text-slate-400">
                Go to My Documents to upload your first text-based PDF.
              </p>
              <Link to="/documents" className="mt-3 inline-block">
                <Button variant="secondary" size="sm">
                  Upload PDF
                </Button>
              </Link>
            </div>
          ) : (
            <ul className="mt-4 divide-y divide-slate-800/80">
              {recentDocuments.map((doc) => (
                <li
                  key={doc.id}
                  className="flex items-center justify-between gap-3 py-3 transition-colors"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <div className="rounded-lg border border-indigo-400/20 bg-indigo-500/10 p-1.5 text-indigo-300">
                      <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
                    </div>
                    <span className="truncate text-sm font-medium text-slate-100">
                      {doc.original_name}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-2.5">
                    <DocumentStatusBadge status={doc.processing_status} />
                    {doc.processing_status === 'COMPLETED' && (
                      <Link
                        to={`/workspace?documentId=${doc.id}`}
                        className="text-xs font-medium text-cyan-300 hover:text-cyan-200 hover:underline"
                      >
                        Ask AI
                      </Link>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Architecture Pillar Cards */}
        <section className="grid gap-4 sm:grid-cols-3">
          <div className="glass-panel glass-card-3d rounded-2xl p-5">
            <div className="inline-flex rounded-xl border border-emerald-400/25 bg-emerald-500/15 p-2 text-emerald-300">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </div>
            <h3 className="mt-3 text-sm font-semibold text-white">
              Authentication &amp; Isolation
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              HttpOnly session cookies, CSRF protection, and strict individual ownership are active.
            </p>
          </div>

          <Link to="/documents" className="glass-panel glass-card-3d block rounded-2xl p-5">
            <div className="inline-flex rounded-xl border border-indigo-400/25 bg-indigo-500/15 p-2 text-indigo-300">
              <FileText className="h-4 w-4" aria-hidden="true" />
            </div>
            <h3 className="mt-3 text-sm font-semibold text-white">
              PDF Document Library
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Upload text-based PDFs, track sequential extraction, and preview original files.
            </p>
          </Link>

          <Link to="/workspace" className="glass-panel glass-card-3d block rounded-2xl p-5">
            <div className="inline-flex rounded-xl border border-cyan-400/25 bg-cyan-500/15 p-2 text-cyan-300">
              <MessageSquareText className="h-4 w-4" aria-hidden="true" />
            </div>
            <h3 className="mt-3 text-sm font-semibold text-white">
              AI Workspace &amp; Citations
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Ask grounded questions across completed PDFs with verified page-level citations.
            </p>
          </Link>
        </section>
      </div>
    </AppLayout>
  )
}
