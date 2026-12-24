import { Download, ExternalLink, FileText, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useDialogA11y } from '../../hooks/useDialogA11y'
import { documentService } from '../../services/documentService'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { Spinner } from '../ui/Spinner'
import { DocumentStatusBadge } from './DocumentStatusBadge'

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function DocumentPreviewModal({ document, initialPage = null, onClose }) {
  const [activeTab, setActiveTab] = useState('pdf')
  const [pagesState, setPagesState] = useState({
    docId: null,
    items: [],
    error: '',
  })
  const dialogRef = useRef(null)

  useDialogA11y({
    isOpen: Boolean(document),
    containerRef: dialogRef,
    onClose,
  })

  useEffect(() => {
    if (!document) {
      return undefined
    }

    let active = true
    documentService
      .getDocumentPages(document.id)
      .then((result) => {
        if (active) {
          setPagesState({ docId: document.id, items: result || [], error: '' })
        }
      })
      .catch((err) => {
        if (active) {
          setPagesState({
            docId: document.id,
            items: [],
            error: err.message || 'Unable to load extracted pages.',
          })
        }
      })

    return () => {
      active = false
    }
  }, [document])

  if (!document) {
    return null
  }

  const isLoadingPages = pagesState.docId !== document.id
  const pages = pagesState.docId === document.id ? pagesState.items : []
  const pagesError = pagesState.docId === document.id ? pagesState.error : ''

  const inlineBaseUrl = documentService.getDocumentFileUrl(document.id, { download: false })
  const inlineUrl = initialPage ? `${inlineBaseUrl}#page=${initialPage}` : inlineBaseUrl
  const downloadUrl = documentService.getDocumentFileUrl(document.id, { download: true })

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-3 backdrop-blur-xs sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="preview-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose()
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="glass-panel-elevated animate-fade-up flex h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl focus:outline-none"
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h3
                id="preview-modal-title"
                className="truncate text-base font-semibold text-white"
              >
                {document.original_name}
              </h3>
              <DocumentStatusBadge status={document.processing_status} />
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {formatBytes(document.file_size)}
              {document.page_count != null ? ` · ${document.page_count} page(s)` : ''}
              {initialPage ? ` · Jumping to page ${initialPage}` : ''}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <a href={inlineUrl} target="_blank" rel="noreferrer">
              <Button variant="secondary" size="sm">
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Open tab</span>
              </Button>
            </a>
            <a href={downloadUrl}>
              <Button variant="secondary" size="sm">
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Download</span>
              </Button>
            </a>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close document preview"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Tabs */}
        <div
          role="tablist"
          aria-label="Document preview view"
          className="flex items-center gap-2 border-b border-slate-800 bg-slate-950/60 px-5 py-2.5"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'pdf'}
            onClick={() => setActiveTab('pdf')}
            className={`min-h-[36px] sm:min-h-0 rounded-lg px-3 py-2 sm:py-1.5 text-xs font-medium transition-colors cursor-pointer ${
              activeTab === 'pdf'
                ? 'border border-cyan-400/30 bg-cyan-500/15 text-cyan-200'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Original PDF Preview
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'text'}
            onClick={() => setActiveTab('text')}
            className={`min-h-[36px] sm:min-h-0 rounded-lg px-3 py-2 sm:py-1.5 text-xs font-medium transition-colors cursor-pointer ${
              activeTab === 'text'
                ? 'border border-cyan-400/30 bg-cyan-500/15 text-cyan-200'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Extracted Pages ({pages.length})
          </button>
        </div>

        {/* Body */}
        <div className="min-h-0 flex-1 overflow-auto bg-slate-950/70">
          {document.processing_error && (
            <div className="p-4 pb-0">
              <Alert variant={document.processing_status === 'FAILED' ? 'error' : 'info'}>
                {document.processing_error}
              </Alert>
            </div>
          )}

          {activeTab === 'pdf' ? (
            <div className="h-full min-h-[300px] p-4 sm:min-h-[420px]">
              <iframe
                title={`PDF preview for ${document.original_name}`}
                src={inlineUrl}
                className="h-full w-full rounded-xl border border-slate-800 bg-slate-900"
              />
            </div>
          ) : (
            <div className="space-y-4 p-5">
              {isLoadingPages ? (
                <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-400">
                  <Spinner size="md" />
                  <span>Loading extracted pages...</span>
                </div>
              ) : pagesError ? (
                <Alert variant="error">{pagesError}</Alert>
              ) : pages.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center">
                  <FileText className="mx-auto h-8 w-8 text-slate-600" aria-hidden="true" />
                  <p className="mt-2 text-sm font-medium text-slate-200">
                    No extracted pages available yet
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    Pages appear once sequential text extraction finishes.
                  </p>
                </div>
              ) : (
                pages.map((page) => (
                  <article
                    key={page.id}
                    className={`rounded-xl border bg-slate-900/75 p-4 ${
                      initialPage && page.page_number === initialPage
                        ? 'border-cyan-400/60 ring-2 ring-cyan-400/20'
                        : 'border-slate-800'
                    }`}
                  >
                    <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                      <span className="text-xs font-semibold text-cyan-300">
                        Page {page.page_number}
                      </span>
                      <span className="rounded-md border border-slate-700 bg-slate-950/70 px-2 py-0.5 text-[11px] font-medium text-slate-400">
                        {page.extraction_method} · {page.extraction_status}
                      </span>
                    </div>
                    <pre className="mt-3 whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-200">
                      {page.extracted_text || '[No extractable text on this page]'}
                    </pre>
                  </article>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
