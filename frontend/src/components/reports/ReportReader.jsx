import {
  AlertTriangle,
  ArrowLeft,
  BookOpenCheck,
  CheckCircle2,
  Download,
  ExternalLink,
  FileBarChart2,
  FileText,
  FileWarning,
  MessageSquareText,
  Pencil,
  RefreshCw,
  ShieldAlert,
  ShieldQuestion,
  Trash2,
  XCircle,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { ReportStatusBadge } from './ReportStatusBadge'

function formatDateTime(isoString) {
  if (!isoString) return '—'
  return new Date(isoString).toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function CitationStatusPill({ status }) {
  if (status === 'VERIFIED') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/35 bg-emerald-500/12 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        <span>VERIFIED</span>
      </span>
    )
  }
  if (status === 'REVIEW_REQUIRED') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-400/35 bg-amber-500/12 px-2 py-0.5 text-[11px] font-medium text-amber-300">
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
        <span>REVIEW_REQUIRED</span>
      </span>
    )
  }
  if (status === 'FAILED') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/35 bg-rose-500/12 px-2 py-0.5 text-[11px] font-medium text-rose-300">
        <XCircle className="h-3 w-3" aria-hidden="true" />
        <span>FAILED</span>
      </span>
    )
  }
  if (status === 'SOURCE_DELETED') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-slate-600/70 bg-slate-800/80 px-2 py-0.5 text-[11px] font-medium text-slate-300">
        <FileWarning className="h-3 w-3" aria-hidden="true" />
        <span>SOURCE_DELETED</span>
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] font-medium text-slate-300">
      <ShieldQuestion className="h-3 w-3" aria-hidden="true" />
      <span>{status}</span>
    </span>
  )
}

export function ReportReader({
  report,
  isLoading,
  error,
  isExporting,
  exportError,
  onRetryLoad,
  onBackToList,
  onOpenRename,
  onOpenDelete,
  onExportPdf,
  onOpenCitationPdf,
  onRetryGenerate,
}) {
  if (!report && !isLoading && !error) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-6 py-16 text-center">
        <FileBarChart2 className="h-9 w-9 text-slate-600" aria-hidden="true" />
        <h3 className="mt-3 text-base font-semibold text-white">Select or Generate a Report</h3>
        <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-400">
          Research reports synthesize multi-page evidence into structured sections with verified
          page citations and downloadable PDF output.
        </p>
      </div>
    )
  }

  if (isLoading && !report) {
    return (
      <div className="space-y-4 p-6">
        <div className="skeleton-shimmer h-7 w-72 rounded-lg" />
        <div className="skeleton-shimmer h-4 w-full max-w-lg rounded" />
        <div className="skeleton-shimmer h-28 w-full rounded-2xl" />
        <div className="skeleton-shimmer h-40 w-full rounded-2xl" />
      </div>
    )
  }

  if (error && !report) {
    return (
      <div className="p-6">
        <Alert variant="error" title="Could not load research report">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>{error}</span>
            <Button size="sm" variant="secondary" onClick={onRetryLoad}>
              Retry
            </Button>
          </div>
        </Alert>
      </div>
    )
  }

  const isInProgress = report.status === 'QUEUED' || report.status === 'GENERATING'
  const firstAvailableDoc = (report.source_documents || []).find(
    (doc) => doc.source_available && doc.document_id,
  )

  return (
    <div className="flex flex-1 flex-col overflow-hidden">
      {/* Sticky Report Toolbar */}
      <div className="border-b border-slate-800/80 bg-slate-950/45 p-5">
        <div className="mb-3 lg:hidden">
          <Button size="sm" variant="ghost" onClick={onBackToList} className="px-2">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>All Reports</span>
          </Button>
        </div>

        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <h3 className="text-xl font-semibold tracking-tight text-white">{report.title}</h3>
              <ReportStatusBadge status={report.status} />
            </div>

            <p className="text-sm text-slate-300">{report.research_question}</p>

            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
              <span>{report.source_document_count} source document(s)</span>
              {report.model_name && (
                <>
                  <span>&middot;</span>
                  <span>Model: {report.model_name}</span>
                </>
              )}
              <span>&middot;</span>
              <span>Created {formatDateTime(report.created_at)}</span>
              {report.completed_at && (
                <>
                  <span>&middot;</span>
                  <span>Completed {formatDateTime(report.completed_at)}</span>
                </>
              )}
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {report.status === 'COMPLETED' && (
              <Button size="sm" isLoading={isExporting} onClick={() => onExportPdf(report)}>
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{isExporting ? 'Exporting PDF...' : 'Export PDF'}</span>
              </Button>
            )}

            {firstAvailableDoc && (
              <Link to={`/workspace?documentId=${firstAvailableDoc.document_id}`}>
                <Button size="sm" variant="secondary">
                  <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Ask AI</span>
                </Button>
              </Link>
            )}

            <Button size="sm" variant="secondary" onClick={() => onOpenRename(report)}>
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Rename</span>
            </Button>

            <Button
              size="sm"
              variant="ghost"
              onClick={() => onOpenDelete(report)}
              className="text-rose-400 hover:bg-rose-950/50 hover:text-rose-300"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Delete</span>
            </Button>
          </div>
        </div>
      </div>

      {/* Scrollable Report Body */}
      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto p-5 sm:p-6">
        {exportError && <Alert variant="error">{exportError}</Alert>}

        {isInProgress && (
          <div
            role="status"
            aria-live="polite"
            className="rounded-2xl border border-cyan-400/30 bg-gradient-to-r from-indigo-950/70 to-cyan-950/45 p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1">
                <p className="text-sm font-semibold text-cyan-200">
                  {report.status === 'QUEUED'
                    ? 'Queued in Sequential Background Worker'
                    : 'Generating Structured Report Sections & Verifying Citations'}
                </p>
                <p className="text-xs text-slate-300">
                  Local Ollama inference (<code className="text-cyan-200">qwen2.5:1.5b</code>) and
                  deterministic citation verification run sequentially to protect your 8 GB RAM
                  budget. Status updates automatically.
                </p>
              </div>
              <Button size="sm" variant="secondary" onClick={onRetryLoad}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Check Status</span>
              </Button>
            </div>
          </div>
        )}

        {report.status === 'FAILED' && (
          <Alert variant="error" title="Report Generation Failed">
            <div className="space-y-3">
              <p>
                {report.error_message ||
                  'An unexpected processing error occurred while generating this report.'}
              </p>
              <Button size="sm" variant="secondary" onClick={() => onRetryGenerate(report)}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Try New Report</span>
              </Button>
            </div>
          </Alert>
        )}

        {report.has_deleted_sources && (
          <div
            role="alert"
            className="rounded-2xl border border-amber-400/35 bg-amber-950/35 p-4 text-xs text-amber-100"
          >
            <div className="flex items-start gap-2.5">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
              <div className="space-y-1">
                <p className="font-semibold text-amber-200">Deleted-Source Privacy Notice</p>
                <p className="leading-relaxed text-amber-100/90">
                  {report.deleted_source_warning ||
                    'One or more source documents were deleted after generation. Affected quotations have been cleared and deleted citations cannot be verified.'}
                </p>
              </div>
            </div>
          </div>
        )}

        {report.insufficient_evidence && (
          <div className="rounded-2xl border border-amber-400/30 bg-amber-500/10 p-4 text-xs text-amber-100">
            <p className="font-semibold text-amber-200">Limited or Insufficient Evidence</p>
            <p className="mt-1 leading-relaxed text-amber-100/85">
              Available document passages did not fully cover every part of the research question.
              Review section notes and evidence gaps below.
            </p>
          </div>
        )}

        {/* Executive Summary */}
        {report.executive_summary && (
          <section className="glass-panel rounded-2xl p-5">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
              <BookOpenCheck className="h-4 w-4" aria-hidden="true" />
              <span>Executive Summary</span>
            </div>
            <p className="mt-3 text-sm leading-7 text-slate-100 whitespace-pre-line">
              {report.executive_summary}
            </p>
          </section>
        )}

        {/* Source Documents */}
        {(report.source_documents || []).length > 0 && (
          <section className="glass-panel rounded-2xl p-5">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Source Scope
            </h4>
            <div className="mt-3 flex flex-wrap gap-2">
              {report.source_documents.map((src, idx) => (
                <span
                  key={`${src.document_id || 'deleted'}-${idx}`}
                  className={`inline-flex max-w-full items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs ${
                    src.source_available
                      ? 'border-indigo-400/30 bg-indigo-500/10 text-indigo-100'
                      : 'border-slate-700 bg-slate-900/80 text-slate-400 line-through'
                  }`}
                >
                  <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span className="truncate">{src.document_name}</span>
                  {!src.source_available && (
                    <span className="no-underline text-[10px] font-medium text-amber-300">
                      (Deleted)
                    </span>
                  )}
                </span>
              ))}
            </div>
          </section>
        )}

        {/* Evidence Gaps */}
        {(report.evidence_gaps || []).length > 0 && (
          <section className="rounded-2xl border border-amber-400/25 bg-slate-950/60 p-5">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
              Identified Evidence Gaps
            </h4>
            <ul className="mt-2.5 list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-slate-300">
              {report.evidence_gaps.map((gap, index) => (
                <li key={index}>{gap}</li>
              ))}
            </ul>
          </section>
        )}

        {/* Report Sections */}
        {(report.sections || []).length > 0 && (
          <div className="space-y-4">
            {report.sections.map((section, idx) => (
              <section
                key={section.section_id || idx}
                className="glass-panel rounded-2xl p-5 space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
                  <h4 className="text-base font-semibold text-white">
                    <span className="mr-2 text-cyan-300">{idx + 1}.</span>
                    {section.title}
                  </h4>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {section.insufficient_evidence && (
                      <span className="rounded-full border border-amber-400/35 bg-amber-500/12 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
                        Insufficient Evidence
                      </span>
                    )}
                    {section.has_deleted_sources && (
                      <span className="rounded-full border border-slate-600 bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium text-slate-300">
                        Contains Deleted Source
                      </span>
                    )}
                  </div>
                </div>

                <p className="text-sm leading-7 text-slate-200 whitespace-pre-line">
                  {section.summary}
                </p>

                {/* Citations */}
                <div className="space-y-2.5 pt-1">
                  <h5 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Supporting Citations ({(section.citations || []).length})
                  </h5>

                  {(section.citations || []).length === 0 ? (
                    <p className="rounded-xl border border-dashed border-slate-800 bg-slate-950/45 px-3.5 py-2.5 text-xs text-slate-400">
                      No verified citations attached to this section.
                    </p>
                  ) : (
                    <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      {section.citations.map((cit) => {
                        const isDeleted =
                          cit.verification_status === 'SOURCE_DELETED' || !cit.source_available
                        const isFailed = cit.verification_status === 'FAILED'

                        return (
                          <li
                            key={cit.citation_id}
                            className={`rounded-xl border p-3.5 ${
                              isDeleted
                                ? 'border-slate-800 bg-slate-950/75'
                                : isFailed
                                  ? 'border-rose-500/30 bg-rose-950/20'
                                  : 'border-slate-800/90 bg-slate-950/55'
                            }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="truncate text-xs font-semibold text-white">
                                {cit.document_name}
                              </span>
                              <CitationStatusPill status={cit.verification_status} />
                            </div>
                            <p className="mt-1 text-[11px] text-slate-400">
                              Page {cit.page_number}
                            </p>

                            {isDeleted ? (
                              <p className="mt-2 rounded-lg border border-slate-800 bg-slate-950/90 px-3 py-2 text-[11px] text-slate-400">
                                Source document deleted. Quotation removed and source link disabled
                                for privacy.
                              </p>
                            ) : (
                              <>
                                {cit.quoted_text && (
                                  <blockquote className="mt-2 rounded-lg border-l-2 border-cyan-400/70 bg-slate-950/80 px-3 py-2 text-xs leading-relaxed text-slate-200">
                                    &ldquo;{cit.quoted_text}&rdquo;
                                  </blockquote>
                                )}
                                {cit.document_id && !isFailed && (
                                  <div className="mt-2.5">
                                    <Button
                                      size="sm"
                                      variant="secondary"
                                      onClick={() => onOpenCitationPdf(cit)}
                                      className="w-full"
                                    >
                                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                                      <span>Open PDF Page {cit.page_number}</span>
                                    </Button>
                                  </div>
                                )}
                              </>
                            )}
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
