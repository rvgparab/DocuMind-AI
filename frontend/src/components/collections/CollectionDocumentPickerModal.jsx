import { Check, FilePlus2, FileText, Search, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useDialogA11y } from '../../hooks/useDialogA11y'
import { documentService } from '../../services/documentService'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'

function CollectionDocumentPickerDialog({
  collectionName,
  existingDocumentIds,
  addingDocumentId,
  error,
  onClose,
  onAddDocument,
}) {
  const [docs, setDocs] = useState([])
  const [search, setSearch] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const dialogRef = useRef(null)

  useDialogA11y({
    isOpen: true,
    containerRef: dialogRef,
    onClose,
    disabled: Boolean(addingDocumentId),
  })

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    documentService
      .listDocuments({
        page: 1,
        pageSize: 100,
        status: 'COMPLETED',
        signal: controller.signal,
      })
      .then((result) => {
        if (active) {
          setDocs(result?.items || [])
          setLoadError('')
        }
      })
      .catch((err) => {
        if (active && err?.name !== 'AbortError') {
          setLoadError(err.message || 'Unable to load completed documents.')
        }
      })
      .finally(() => {
        if (active) {
          setIsLoading(false)
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [])

  const existingSet = useMemo(() => new Set(existingDocumentIds), [existingDocumentIds])

  const filteredDocs = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return docs
    return docs.filter((doc) => doc.original_name.toLowerCase().includes(q))
  }, [docs, search])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="picker-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !addingDocumentId) {
          onClose()
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="glass-panel-elevated animate-fade-up flex max-h-[85vh] w-full max-w-lg flex-col overflow-hidden rounded-2xl focus:outline-none"
      >
        <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
          <div className="min-w-0">
            <h3 id="picker-modal-title" className="truncate text-base font-semibold text-white">
              Add Completed PDFs
            </h3>
            <p className="truncate text-xs text-slate-400">
              Select completed documents to add to {collectionName || 'this collection'}.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close document picker"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="border-b border-slate-800/80 px-5 py-3">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search completed PDFs..."
              aria-label="Search completed PDFs"
              className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/75 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            />
          </div>
        </div>

        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-5">
          {(loadError || error) && <Alert variant="error">{loadError || error}</Alert>}

          {isLoading ? (
            <div className="space-y-2.5">
              {[1, 2, 3].map((idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/45 p-3"
                >
                  <div className="skeleton-shimmer h-4 w-48 rounded" />
                  <div className="skeleton-shimmer h-8 w-20 rounded-lg" />
                </div>
              ))}
            </div>
          ) : filteredDocs.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/45 p-6 text-center text-xs text-slate-400">
              {docs.length === 0
                ? 'No completed PDFs are available yet. Upload and process a PDF in My Documents first.'
                : 'No completed PDFs match your search.'}
            </div>
          ) : (
            <ul className="space-y-2">
              {filteredDocs.map((doc) => {
                const isMember = existingSet.has(doc.id)
                const isAddingThis = addingDocumentId === doc.id

                return (
                  <li
                    key={doc.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-slate-800/85 bg-slate-950/55 px-3.5 py-2.5"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <div className="rounded-lg border border-indigo-400/25 bg-indigo-500/15 p-1.5 text-indigo-300">
                        <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-white">
                          {doc.original_name}
                        </p>
                        <p className="text-[11px] text-slate-400">
                          {doc.page_count != null ? `${doc.page_count} page(s)` : 'Completed PDF'}
                        </p>
                      </div>
                    </div>

                    {isMember ? (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-300">
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Added</span>
                      </span>
                    ) : (
                      <Button
                        size="sm"
                        variant="secondary"
                        isLoading={isAddingThis}
                        disabled={Boolean(addingDocumentId)}
                        onClick={() => onAddDocument(doc.id)}
                      >
                        <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Add</span>
                      </Button>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
        </div>

        <div className="flex justify-end border-t border-slate-800/80 px-5 py-3">
          <Button variant="secondary" size="sm" onClick={onClose}>
            Done
          </Button>
        </div>
      </div>
    </div>
  )
}

export function CollectionDocumentPickerModal({
  isOpen,
  collectionName = '',
  existingDocumentIds = [],
  addingDocumentId = null,
  error = '',
  onClose,
  onAddDocument,
}) {
  if (!isOpen) {
    return null
  }
  return (
    <CollectionDocumentPickerDialog
      key={collectionName || 'picker'}
      collectionName={collectionName}
      existingDocumentIds={existingDocumentIds}
      addingDocumentId={addingDocumentId}
      error={error}
      onClose={onClose}
      onAddDocument={onAddDocument}
    />
  )
}
