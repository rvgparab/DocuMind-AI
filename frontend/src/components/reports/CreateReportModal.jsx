import { FileBarChart2, FileText, FolderKanban, Search, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useDialogA11y } from '../../hooks/useDialogA11y'
import { collectionService } from '../../services/collectionService'
import { documentService } from '../../services/documentService'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { Input } from '../ui/Input'

const MAX_REPORT_DOCUMENTS = 10

function CreateReportDialog({
  initialCollectionId,
  initialDocumentId,
  cooldownSeconds,
  isSubmitting,
  error,
  onClose,
  onSubmit,
}) {
  const [sourceMode, setSourceMode] = useState(
    initialCollectionId ? 'collection' : 'documents',
  )
  const [title, setTitle] = useState('')
  const [researchQuestion, setResearchQuestion] = useState('')
  const [selectedCollectionId, setSelectedCollectionId] = useState(initialCollectionId || '')
  const [selectedDocIds, setSelectedDocIds] = useState(
    initialDocumentId ? [initialDocumentId] : [],
  )
  const [docSearch, setDocSearch] = useState('')

  const [completedDocs, setCompletedDocs] = useState([])
  const [collections, setCollections] = useState([])
  const [isLoadingSources, setIsLoadingSources] = useState(true)
  const [validationError, setValidationError] = useState('')
  const dialogRef = useRef(null)

  useDialogA11y({
    isOpen: true,
    containerRef: dialogRef,
    onClose,
    disabled: isSubmitting,
  })

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.all([
      documentService.listDocuments({
        page: 1,
        pageSize: 100,
        status: 'COMPLETED',
        signal: controller.signal,
      }),
      collectionService.listCollections({
        page: 1,
        pageSize: 100,
        signal: controller.signal,
      }),
    ])
      .then(([docsResult, collectionsResult]) => {
        if (!active) return
        setCompletedDocs(docsResult?.items || [])
        setCollections(collectionsResult?.items || [])
      })
      .catch((err) => {
        if (!active || err?.name === 'AbortError') return
        setCompletedDocs([])
        setCollections([])
      })
      .finally(() => {
        if (active) {
          setIsLoadingSources(false)
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [])

  const filteredDocs = useMemo(() => {
    const q = docSearch.trim().toLowerCase()
    if (!q) return completedDocs
    return completedDocs.filter((doc) => doc.original_name.toLowerCase().includes(q))
  }, [completedDocs, docSearch])

  function toggleDocument(docId) {
    setSelectedDocIds((prev) => {
      if (prev.includes(docId)) {
        return prev.filter((id) => id !== docId)
      }
      if (prev.length >= MAX_REPORT_DOCUMENTS) {
        return prev
      }
      return [...prev, docId]
    })
  }

  function handleSubmit(event) {
    event.preventDefault()
    if (cooldownSeconds > 0) {
      return
    }
    const cleanTitle = title.trim()
    const cleanQuestion = researchQuestion.trim()

    if (!cleanTitle) {
      setValidationError('Report title is required.')
      return
    }
    if (cleanTitle.length > 255) {
      setValidationError('Report title must not exceed 255 characters.')
      return
    }
    if (!cleanQuestion) {
      setValidationError('Research question or brief is required.')
      return
    }
    if (cleanQuestion.length > 2000) {
      setValidationError('Research question must not exceed 2000 characters.')
      return
    }

    if (sourceMode === 'collection') {
      if (!selectedCollectionId) {
        setValidationError('Select a collection to generate this report.')
        return
      }
      setValidationError('')
      onSubmit({
        title: cleanTitle,
        researchQuestion: cleanQuestion,
        collectionId: selectedCollectionId,
        documentIds: [],
      })
      return
    }

    if (selectedDocIds.length === 0) {
      setValidationError('Select at least one completed PDF document.')
      return
    }
    setValidationError('')
    onSubmit({
      title: cleanTitle,
      researchQuestion: cleanQuestion,
      collectionId: null,
      documentIds: selectedDocIds,
    })
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-report-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSubmitting) {
          onClose()
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="glass-panel-elevated animate-fade-up flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl focus:outline-none"
      >
        <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl border border-cyan-400/30 bg-cyan-500/15 p-2 text-cyan-300">
              <FileBarChart2 className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h3 id="create-report-modal-title" className="text-base font-semibold text-white">
                Generate Research Report
              </h3>
              <p className="text-xs text-slate-400">
                Runs sequentially on your local RAG engine with verified page-level citations.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Close report generator"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5">
          {(validationError || error) && <Alert variant="error">{validationError || error}</Alert>}

          {cooldownSeconds > 0 && (
            <Alert variant="info">
              Report creation rate limit reached. Try again in {cooldownSeconds} second(s).
            </Alert>
          )}

          <Input
            id="report-title-input"
            label="Report Title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., Q4 Cloud Infrastructure & Security Brief"
            maxLength={255}
            required
          />

          <div className="space-y-1.5">
            <label
              htmlFor="report-question-input"
              className="block text-sm font-medium text-slate-200"
            >
              Research Question / Scope
            </label>
            <textarea
              id="report-question-input"
              rows={3}
              value={researchQuestion}
              onChange={(e) => setResearchQuestion(e.target.value)}
              maxLength={2000}
              placeholder="Ask a multi-part synthesis question across your selected PDFs..."
              required
              className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 shadow-inner transition-colors focus:border-cyan-400/85 focus:outline-none focus:ring-2 focus:ring-cyan-400/25"
            />
          </div>

          <div className="space-y-2.5">
            <span className="block text-sm font-medium text-slate-200">Source Scope</span>
            <div
              role="tablist"
              aria-label="Report source type"
              className="grid grid-cols-2 gap-2 rounded-xl border border-slate-800 bg-slate-950/65 p-1"
            >
              <button
                type="button"
                role="tab"
                aria-selected={sourceMode === 'documents'}
                onClick={() => setSourceMode('documents')}
                className={`flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-medium transition-colors cursor-pointer ${
                  sourceMode === 'documents'
                    ? 'border border-cyan-400/35 bg-cyan-500/15 text-cyan-200'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Selected PDFs</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={sourceMode === 'collection'}
                onClick={() => setSourceMode('collection')}
                className={`flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-medium transition-colors cursor-pointer ${
                  sourceMode === 'collection'
                    ? 'border border-cyan-400/35 bg-cyan-500/15 text-cyan-200'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <FolderKanban className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Collection</span>
              </button>
            </div>
          </div>

          {isLoadingSources ? (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/45 p-4">
              <div className="skeleton-shimmer h-4 w-56 rounded" />
              <div className="skeleton-shimmer h-4 w-44 rounded" />
            </div>
          ) : sourceMode === 'collection' ? (
            <div className="space-y-2">
              <label
                htmlFor="report-collection-select"
                className="block text-xs font-medium text-slate-300"
              >
                Choose Collection
              </label>
              {collections.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-800 bg-slate-950/45 px-4 py-4 text-xs text-slate-400">
                  No collections found. Create a collection first or switch to Selected PDFs.
                </p>
              ) : (
                <select
                  id="report-collection-select"
                  value={selectedCollectionId}
                  onChange={(e) => setSelectedCollectionId(e.target.value)}
                  className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/85 px-3.5 py-2.5 text-sm text-slate-100 focus:border-cyan-400/85 focus:outline-none focus:ring-2 focus:ring-cyan-400/25"
                >
                  <option value="">Select a collection...</option>
                  {collections.map((col) => (
                    <option key={col.id} value={col.id}>
                      {col.name} ({col.document_count} PDF{col.document_count === 1 ? '' : 's'})
                    </option>
                  ))}
                </select>
              )}
            </div>
          ) : (
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-slate-300">
                  Completed PDFs (max {MAX_REPORT_DOCUMENTS})
                </span>
                <span className="text-xs text-cyan-300">
                  {selectedDocIds.length} / {MAX_REPORT_DOCUMENTS} selected
                </span>
              </div>

              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={docSearch}
                  onChange={(e) => setDocSearch(e.target.value)}
                  placeholder="Filter completed PDFs..."
                  aria-label="Filter completed PDFs"
                  className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/75 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                />
              </div>

              {filteredDocs.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-800 bg-slate-950/45 px-4 py-4 text-xs text-slate-400">
                  {completedDocs.length === 0
                    ? 'No completed PDFs available yet. Upload and process documents first.'
                    : 'No completed PDFs match your filter.'}
                </p>
              ) : (
                <div className="max-h-48 space-y-1.5 overflow-y-auto rounded-xl border border-slate-800/90 bg-slate-950/55 p-2.5">
                  {filteredDocs.map((doc) => {
                    const checked = selectedDocIds.includes(doc.id)
                    const maxReached = !checked && selectedDocIds.length >= MAX_REPORT_DOCUMENTS
                    return (
                      <label
                        key={doc.id}
                        className={`flex items-center gap-2.5 rounded-lg border px-3 py-2 text-xs transition-colors ${
                          checked
                            ? 'border-cyan-400/40 bg-cyan-500/10 text-white cursor-pointer'
                            : maxReached
                              ? 'border-transparent text-slate-500 opacity-60 cursor-not-allowed'
                              : 'border-transparent text-slate-300 hover:bg-slate-900/70 cursor-pointer'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={maxReached}
                          onChange={() => toggleDocument(doc.id)}
                          className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-cyan-400 focus:ring-cyan-400"
                        />
                        <span className="min-w-0 flex-1 truncate font-medium">
                          {doc.original_name}
                        </span>
                        {doc.page_count != null && (
                          <span className="shrink-0 text-[11px] text-slate-400">
                            {doc.page_count}p
                          </span>
                        )}
                      </label>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          <div className="flex justify-end gap-2.5 border-t border-slate-800/80 pt-4">
            <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
              Cancel
            </Button>
            <Button type="submit" isLoading={isSubmitting} disabled={cooldownSeconds > 0}>
              <FileBarChart2 className="h-4 w-4" aria-hidden="true" />
              <span>Queue Research Report</span>
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function CreateReportModal({
  isOpen,
  initialCollectionId = '',
  initialDocumentId = '',
  cooldownSeconds = 0,
  isSubmitting = false,
  error = '',
  onClose,
  onSubmit,
}) {
  if (!isOpen) {
    return null
  }
  return (
    <CreateReportDialog
      key={`${initialCollectionId || 'none'}-${initialDocumentId || 'none'}`}
      initialCollectionId={initialCollectionId}
      initialDocumentId={initialDocumentId}
      cooldownSeconds={cooldownSeconds}
      isSubmitting={isSubmitting}
      error={error}
      onClose={onClose}
      onSubmit={onSubmit}
    />
  )
}
