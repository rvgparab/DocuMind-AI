import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ExternalLink,
  FileWarning,
  ShieldQuestion,
} from 'lucide-react'
import { Button } from '../ui/Button'

function CitationStatusBadge({ status }) {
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

export function CitationsPanel({ selectedMessage, onOpenCitationPdf }) {
  const citations = selectedMessage?.citations || []

  return (
    <div className="flex h-full flex-col bg-slate-950/45">
      <div className="border-b border-slate-800/80 px-4 py-3">
        <h2 className="text-sm font-semibold text-white">Citations &amp; Evidence</h2>
        <p className="text-[11px] text-slate-400">
          {selectedMessage
            ? `${citations.length} verified source reference(s) for selected answer`
            : 'Select an AI response to inspect its source evidence'}
        </p>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {!selectedMessage ? (
          <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/50 p-6 text-center">
            <BookOpen className="mx-auto h-6 w-6 text-slate-600" aria-hidden="true" />
            <p className="mt-2 text-xs font-semibold text-slate-200">No answer selected</p>
            <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
              Ask a question or click any assistant message to inspect its document citations and
              open the referenced PDF page.
            </p>
          </div>
        ) : selectedMessage.insufficient_evidence ? (
          <div className="rounded-xl border border-amber-400/35 bg-amber-500/10 p-4 text-xs text-amber-200">
            <p className="font-semibold text-amber-100">No verified citations</p>
            <p className="mt-1 leading-relaxed text-amber-200/85">
              This response was flagged as insufficient evidence, so no citations were attached.
            </p>
          </div>
        ) : citations.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/50 p-5 text-center text-xs text-slate-400">
            No citations recorded for this message.
          </div>
        ) : (
          <ul className="space-y-3">
            {citations.map((citation, index) => {
              const isDeleted =
                citation.verification_status === 'SOURCE_DELETED' || !citation.source_available

              return (
                <li
                  key={citation.citation_id}
                  className={`rounded-xl border p-3.5 transition-colors ${
                    isDeleted
                      ? 'border-slate-800 bg-slate-950/60'
                      : 'glass-panel hover:border-cyan-400/35'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-cyan-300">
                      Source [{index + 1}]
                    </span>
                    <CitationStatusBadge status={citation.verification_status} />
                  </div>

                  <p className="mt-2 truncate text-xs font-semibold text-white">
                    {citation.document_name}
                  </p>
                  <p className="text-[11px] text-slate-400">Page {citation.page_number}</p>

                  {isDeleted ? (
                    <div className="mt-2.5 rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2 text-[11px] text-slate-400">
                      Source document deleted. Original passage and PDF preview are no longer
                      available.
                    </div>
                  ) : (
                    <>
                      {citation.quoted_text && (
                        <blockquote className="mt-2.5 rounded-lg border-l-2 border-cyan-400 bg-slate-950/75 px-3 py-2 text-xs leading-relaxed text-slate-200">
                          &ldquo;{citation.quoted_text}&rdquo;
                        </blockquote>
                      )}

                      <div className="mt-3">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => onOpenCitationPdf(citation)}
                          className="w-full"
                        >
                          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Open PDF Page {citation.page_number}</span>
                        </Button>
                      </div>
                    </>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </div>
  )
}
