import {
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileBarChart2,
  FileText,
  MessageSquareText,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { DeleteConfirmModal } from '../components/documents/DeleteConfirmModal'
import { DocumentPreviewModal } from '../components/documents/DocumentPreviewModal'
import { DocumentStatusBadge } from '../components/documents/DocumentStatusBadge'
import { DocumentUploadCard } from '../components/documents/DocumentUploadCard'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { useRateLimitCooldown } from '../hooks/useRateLimitCooldown'
import { AppLayout } from '../layouts/AppLayout'
import { documentService } from '../services/documentService'

const ACTIVE_STATUSES = new Set(['UPLOADED', 'QUEUED', 'PROCESSING'])
const DOCUMENTS_PAGE_SIZE = 20

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatDate(isoString) {
  if (!isoString) return '—'
  return new Date(isoString).toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function DocumentsPage() {
  const [documents, setDocuments] = useState([])
  const [totalCount, setTotalCount] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(0)
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState('')

  const [searchInput, setSearchInput] = useState('')
  const [appliedSearch, setAppliedSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')

  const [isUploading, setIsUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [uploadError, setUploadError] = useState('')
  const [uploadSuccess, setUploadSuccess] = useState('')
  const { secondsRemaining: uploadCooldownSeconds, triggerCooldown: triggerUploadCooldown } =
    useRateLimitCooldown()

  const [previewDocument, setPreviewDocument] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [isDeleting, setIsDeleting] = useState(false)
  const [actionError, setActionError] = useState('')
  const latestFetchIdRef = useRef(0)

  const refreshDocuments = useCallback(
    async ({ signal, targetPage = page } = {}) => {
      const fetchId = ++latestFetchIdRef.current
      try {
        const result = await documentService.listDocuments({
          page: targetPage,
          pageSize: DOCUMENTS_PAGE_SIZE,
          status: statusFilter,
          search: appliedSearch,
          signal,
        })
        if (fetchId !== latestFetchIdRef.current) {
          return
        }
        const items = result?.items || []
        const serverTotalPages = result?.total_pages ?? 0
        if (items.length === 0 && serverTotalPages > 0 && targetPage > serverTotalPages) {
          setPage(serverTotalPages)
          return
        }
        setDocuments(items)
        setTotalCount(result?.total ?? 0)
        setTotalPages(serverTotalPages)
        setLoadError('')
      } catch (err) {
        if (err?.name === 'AbortError' || fetchId !== latestFetchIdRef.current) {
          return
        }
        setLoadError(err.message || 'Failed to load your documents.')
      } finally {
        if (fetchId === latestFetchIdRef.current) {
          setIsLoading(false)
        }
      }
    },
    [page, statusFilter, appliedSearch],
  )

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.resolve().then(() => {
      if (active) {
        refreshDocuments({ signal: controller.signal, targetPage: page })
      }
    })
    return () => {
      active = false
      controller.abort()
    }
  }, [page, refreshDocuments])

  // Debounce search input slightly and reset back to page 1 when search text changes.
  useEffect(() => {
    const timer = setTimeout(() => {
      setAppliedSearch((prev) => {
        if (prev !== searchInput) {
          setPage(1)
        }
        return searchInput
      })
    }, 250)
    return () => clearTimeout(timer)
  }, [searchInput])

  const hasActiveJobs = useMemo(
    () => documents.some((doc) => ACTIVE_STATUSES.has(doc.processing_status)),
    [documents],
  )

  // Poll automatically while any document is still queued or processing.
  useEffect(() => {
    if (!hasActiveJobs) {
      return undefined
    }
    const interval = setInterval(() => {
      refreshDocuments()
    }, 1500)
    return () => clearInterval(interval)
  }, [hasActiveJobs, refreshDocuments])

  async function handleUpload(file) {
    setIsUploading(true)
    setUploadProgress(0)
    setUploadError('')
    setUploadSuccess('')
    setActionError('')

    try {
      await documentService.uploadDocument(file, (percent) => {
        setUploadProgress(percent)
      })
      setUploadSuccess(`"${file.name}" was uploaded and queued for sequential text extraction.`)
      setPage(1)
      await refreshDocuments({ targetPage: 1 })
    } catch (err) {
      if (err?.status === 429 && err.retryAfterSeconds) {
        triggerUploadCooldown(err.retryAfterSeconds)
      }
      setUploadError(err.message || 'Unable to upload the selected PDF.')
    } finally {
      setIsUploading(false)
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) {
      return
    }
    setIsDeleting(true)
    setActionError('')
    try {
      await documentService.deleteDocument(deleteTarget.id)
      if (previewDocument?.id === deleteTarget.id) {
        setPreviewDocument(null)
      }
      setDeleteTarget(null)
      setUploadSuccess('')
      await refreshDocuments()
    } catch (err) {
      setActionError(err.message || 'Unable to delete document.')
    } finally {
      setIsDeleting(false)
    }
  }

  function handleManualRefresh() {
    setIsLoading(true)
    refreshDocuments()
  }

  return (
    <AppLayout>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-gradient-electric text-2xl font-semibold tracking-tight">
              My Documents
            </h2>
            <p className="text-sm text-slate-400">
              Upload, inspect, preview, and manage your private PDF documents.
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={handleManualRefresh}
            disabled={isLoading}
          >
            <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span>Refresh</span>
          </Button>
        </div>

        <DocumentUploadCard
          onUpload={handleUpload}
          isUploading={isUploading}
          uploadProgress={uploadProgress}
          uploadError={uploadError}
          uploadSuccess={uploadSuccess}
          cooldownSeconds={uploadCooldownSeconds}
        />

        {actionError && <Alert variant="error">{actionError}</Alert>}

        <section className="glass-panel overflow-hidden rounded-2xl">
          {/* Search & Filter bar */}
          <div className="flex flex-col gap-3 border-b border-slate-800/80 bg-slate-950/45 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative flex-1 max-w-md">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search documents by filename..."
                aria-label="Search documents by filename"
                className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
              />
            </div>

            <div className="flex items-center gap-3">
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value)
                  setPage(1)
                }}
                aria-label="Filter by processing status"
                className="rounded-xl border border-slate-700/80 bg-slate-950/80 px-3 py-2 text-sm text-slate-200 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
              >
                <option value="">All statuses</option>
                <option value="COMPLETED">Completed</option>
                <option value="PROCESSING">Processing</option>
                <option value="QUEUED">Queued</option>
                <option value="FAILED">Failed</option>
              </select>

              <span className="rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1 text-xs font-medium text-slate-400">
                {totalCount} {totalCount === 1 ? 'document' : 'documents'}
              </span>
            </div>
          </div>

          {/* Content area */}
          {isLoading ? (
            <div className="space-y-3 p-5">
              {[1, 2, 3].map((idx) => (
                <div
                  key={idx}
                  className="flex flex-col gap-3 rounded-xl border border-slate-800/80 bg-slate-950/45 p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-2">
                    <div className="skeleton-shimmer h-4 w-56 rounded" />
                    <div className="skeleton-shimmer h-3 w-40 rounded" />
                  </div>
                  <div className="flex gap-2">
                    <div className="skeleton-shimmer h-8 w-20 rounded-lg" />
                    <div className="skeleton-shimmer h-8 w-24 rounded-lg" />
                  </div>
                </div>
              ))}
            </div>
          ) : loadError ? (
            <div className="p-6">
              <Alert variant="error" title="Could not load documents">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span>{loadError}</span>
                  <Button variant="secondary" size="sm" onClick={handleManualRefresh}>
                    Try Again
                  </Button>
                </div>
              </Alert>
            </div>
          ) : documents.length === 0 ? (
            <div className="px-6 py-14 text-center">
              <div className="mx-auto inline-flex rounded-2xl border border-slate-700/80 bg-slate-900/70 p-3 text-slate-400">
                <FileText className="h-6 w-6" aria-hidden="true" />
              </div>
              <h3 className="mt-3 text-sm font-semibold text-white">
                {appliedSearch || statusFilter ? 'No matching documents' : 'No documents uploaded yet'}
              </h3>
              <p className="mt-1 text-xs text-slate-400">
                {appliedSearch || statusFilter
                  ? 'Try clearing your search or status filter.'
                  : 'Upload your first text-based PDF above to begin building your library.'}
              </p>
            </div>
          ) : (
            <div className="divide-y divide-slate-800/80">
              {documents.map((doc) => {
                const downloadUrl = documentService.getDocumentFileUrl(doc.id, { download: true })
                return (
                  <div
                    key={doc.id}
                    className="flex flex-col gap-3 p-4 transition-colors hover:bg-slate-900/55 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2.5">
                        <div className="rounded-lg border border-indigo-400/25 bg-indigo-500/15 p-1.5 text-indigo-300">
                          <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
                        </div>
                        <button
                          type="button"
                          onClick={() => setPreviewDocument(doc)}
                          className="min-h-[36px] sm:min-h-0 truncate py-1.5 sm:py-0 text-left text-sm font-semibold text-white hover:text-cyan-300 cursor-pointer"
                        >
                          {doc.original_name}
                        </button>
                        <DocumentStatusBadge status={doc.processing_status} />
                      </div>

                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                        <span>PDF</span>
                        <span>&middot;</span>
                        <span>{formatBytes(doc.file_size)}</span>
                        {doc.page_count != null && (
                          <>
                            <span>&middot;</span>
                            <span>{doc.page_count} page(s)</span>
                          </>
                        )}
                        <span>&middot;</span>
                        <span>Uploaded {formatDate(doc.created_at)}</span>
                      </div>

                      {doc.processing_error && (
                        <p
                          className={`text-xs ${
                            doc.processing_status === 'FAILED' ? 'text-rose-400' : 'text-amber-300'
                          }`}
                        >
                          {doc.processing_error}
                        </p>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      {doc.processing_status === 'COMPLETED' && (
                        <>
                          <Link to={`/workspace?documentId=${doc.id}`}>
                            <Button variant="primary" size="sm">
                              <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Ask AI</span>
                            </Button>
                          </Link>
                          <Link to={`/reports?documentId=${doc.id}`}>
                            <Button variant="secondary" size="sm">
                              <FileBarChart2 className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Report</span>
                            </Button>
                          </Link>
                        </>
                      )}

                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setPreviewDocument(doc)}
                      >
                        <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Preview</span>
                      </Button>

                      <a href={downloadUrl}>
                        <Button variant="secondary" size="sm">
                          <Download className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Download</span>
                        </Button>
                      </a>

                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setDeleteTarget(doc)}
                        className="text-rose-400 hover:bg-rose-950/50 hover:text-rose-300"
                        aria-label={`Delete ${doc.original_name}`}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                        <span className="sr-only sm:not-sr-only">Delete</span>
                      </Button>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          {totalPages > 1 && !isLoading && !loadError && (
            <nav
              aria-label="Documents pagination"
              className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 bg-slate-950/45 px-4 py-3 text-xs text-slate-300"
            >
              <span>
                Page <strong className="text-white">{page}</strong> of{' '}
                <strong className="text-white">{totalPages}</strong> ({totalCount} total)
              </span>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Previous</span>
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  <span>Next</span>
                  <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </div>
            </nav>
          )}
        </section>
      </div>

      <DocumentPreviewModal
        key={previewDocument?.id || 'closed'}
        document={previewDocument}
        onClose={() => setPreviewDocument(null)}
      />

      <DeleteConfirmModal
        document={deleteTarget}
        isDeleting={isDeleting}
        onCancel={() => !isDeleting && setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />
    </AppLayout>
  )
}
