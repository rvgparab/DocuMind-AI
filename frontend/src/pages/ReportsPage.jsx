import {
  ChevronLeft,
  ChevronRight,
  FileBarChart2,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { DocumentPreviewModal } from '../components/documents/DocumentPreviewModal'
import { CreateReportModal } from '../components/reports/CreateReportModal'
import { RenameReportModal } from '../components/reports/RenameReportModal'
import { ReportReader } from '../components/reports/ReportReader'
import { ReportStatusBadge } from '../components/reports/ReportStatusBadge'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { ConfirmModal } from '../components/ui/ConfirmModal'
import { useRateLimitCooldown } from '../hooks/useRateLimitCooldown'
import { AppLayout } from '../layouts/AppLayout'
import { documentService } from '../services/documentService'
import { reportService } from '../services/reportService'

const REPORTS_PAGE_SIZE = 15
const ACTIVE_REPORT_STATUSES = new Set(['QUEUED', 'GENERATING'])

function formatDateTime(isoString) {
  if (!isoString) return '—'
  return new Date(isoString).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function ReportsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedCollectionId = searchParams.get('collectionId') || ''
  const requestedDocumentId = searchParams.get('documentId') || ''
  const requestedReportId = searchParams.get('reportId') || ''

  const [reports, setReports] = useState([])
  const [totalCount, setTotalCount] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(0)
  const [isLoadingList, setIsLoadingList] = useState(true)
  const [listError, setListError] = useState('')

  const [searchInput, setSearchInput] = useState('')
  const [appliedSearch, setAppliedSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')

  const [selectedReportId, setSelectedReportId] = useState(requestedReportId || null)
  const [reportDetail, setReportDetail] = useState(null)
  const [isLoadingDetail, setIsLoadingDetail] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [mobileView, setMobileView] = useState(requestedReportId ? 'detail' : 'list')

  const [createModalOpen, setCreateModalOpen] = useState(
    Boolean((requestedCollectionId || requestedDocumentId) && !requestedReportId),
  )
  const [createDefaults, setCreateDefaults] = useState({
    collectionId: requestedCollectionId,
    documentId: requestedDocumentId,
  })
  const [isCreating, setIsCreating] = useState(false)
  const [createError, setCreateError] = useState('')
  const { secondsRemaining: createCooldownSeconds, triggerCooldown: triggerCreateCooldown } =
    useRateLimitCooldown()

  const [renameTarget, setRenameTarget] = useState(null)
  const [isRenaming, setIsRenaming] = useState(false)
  const [renameError, setRenameError] = useState('')

  const [deleteTarget, setDeleteTarget] = useState(null)
  const [isDeleting, setIsDeleting] = useState(false)

  const [isExporting, setIsExporting] = useState(false)
  const [exportError, setExportError] = useState('')
  const [actionSuccess, setActionSuccess] = useState('')
  const [actionError, setActionError] = useState('')
  const [previewState, setPreviewState] = useState({ document: null, initialPage: null })

  const listReqIdRef = useRef(0)
  const detailReqIdRef = useRef(0)

  useEffect(() => {
    if (!requestedCollectionId && !requestedDocumentId) {
      return undefined
    }
    const timer = setTimeout(() => {
      setCreateDefaults({
        collectionId: requestedCollectionId,
        documentId: requestedDocumentId,
      })
      if (!requestedReportId) {
        setCreateModalOpen(true)
      }
      setSearchParams({}, { replace: true })
    }, 0)
    return () => clearTimeout(timer)
  }, [requestedCollectionId, requestedDocumentId, requestedReportId, setSearchParams])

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

  const loadReports = useCallback(
    async ({ signal, targetPage = page } = {}) => {
      const reqId = ++listReqIdRef.current
      try {
        const result = await reportService.listReports({
          page: targetPage,
          pageSize: REPORTS_PAGE_SIZE,
          status: statusFilter,
          search: appliedSearch,
          signal,
        })
        if (reqId !== listReqIdRef.current) {
          return
        }
        const items = result?.items || []
        const serverTotalPages = result?.total_pages ?? 0
        if (items.length === 0 && serverTotalPages > 0 && targetPage > serverTotalPages) {
          setPage(serverTotalPages)
          return
        }

        setReports(items)
        setTotalCount(result?.total ?? 0)
        setTotalPages(serverTotalPages)
        setListError('')

        setSelectedReportId((prevId) => {
          if (prevId && items.some((item) => item.id === prevId)) {
            return prevId
          }
          return items[0]?.id || null
        })
      } catch (err) {
        if (err?.name === 'AbortError' || reqId !== listReqIdRef.current) {
          return
        }
        setListError(err.message || 'Unable to load research reports.')
      } finally {
        if (reqId === listReqIdRef.current) {
          setIsLoadingList(false)
        }
      }
    },
    [page, statusFilter, appliedSearch],
  )

  const loadReportDetail = useCallback(async (reportId, { signal, silent = false } = {}) => {
    if (!reportId) {
      setReportDetail(null)
      setDetailError('')
      setIsLoadingDetail(false)
      return
    }
    const reqId = ++detailReqIdRef.current
    if (!silent) {
      setIsLoadingDetail(true)
    }
    try {
      const detail = await reportService.getReportDetail(reportId, { signal })
      if (reqId !== detailReqIdRef.current) {
        return
      }
      setReportDetail(detail)
      setDetailError('')
    } catch (err) {
      if (err?.name === 'AbortError' || reqId !== detailReqIdRef.current) {
        return
      }
      if (!silent) {
        setReportDetail(null)
        setDetailError(err.message || 'Unable to load research report.')
      }
    } finally {
      if (reqId === detailReqIdRef.current) {
        setIsLoadingDetail(false)
      }
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.resolve().then(() => {
      if (active) {
        loadReports({ signal: controller.signal, targetPage: page })
      }
    })
    return () => {
      active = false
      controller.abort()
    }
  }, [page, loadReports])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.resolve().then(() => {
      if (active) {
        loadReportDetail(selectedReportId, { signal: controller.signal })
      }
    })
    return () => {
      active = false
      controller.abort()
    }
  }, [selectedReportId, loadReportDetail])

  const hasActiveReports = useMemo(
    () =>
      reports.some((item) => ACTIVE_REPORT_STATUSES.has(item.status)) ||
      (reportDetail && ACTIVE_REPORT_STATUSES.has(reportDetail.status)),
    [reports, reportDetail],
  )

  useEffect(() => {
    if (!hasActiveReports) {
      return undefined
    }
    const interval = setInterval(() => {
      loadReports({ targetPage: page })
      if (selectedReportId) {
        loadReportDetail(selectedReportId, { silent: true })
      }
    }, 2500)
    return () => clearInterval(interval)
  }, [hasActiveReports, page, selectedReportId, loadReports, loadReportDetail])

  async function handleCreateReport({ title, researchQuestion, collectionId, documentIds }) {
    setIsCreating(true)
    setCreateError('')
    setActionError('')
    setActionSuccess('')
    try {
      const created = await reportService.createReport({
        title,
        researchQuestion,
        collectionId,
        documentIds,
      })
      setCreateModalOpen(false)
      setPage(1)
      await loadReports({ targetPage: 1 })
      setSelectedReportId(created.id)
      setMobileView('detail')
      setActionSuccess(
        `Report "${created.title}" queued. Progress updates automatically while generating.`,
      )
    } catch (err) {
      if (err?.status === 429 && err.retryAfterSeconds) {
        triggerCreateCooldown(err.retryAfterSeconds)
      }
      setCreateError(err.message || 'Unable to queue research report.')
    } finally {
      setIsCreating(false)
    }
  }

  async function handleRenameReport(newTitle) {
    if (!renameTarget) return
    setIsRenaming(true)
    setRenameError('')
    setActionError('')
    try {
      const updated = await reportService.renameReport(renameTarget.id, newTitle)
      setReports((prev) =>
        prev.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)),
      )
      if (reportDetail?.id === updated.id) {
        setReportDetail((prev) => (prev ? { ...prev, ...updated } : prev))
      }
      setRenameTarget(null)
      setActionSuccess(`Report renamed to "${updated.title}".`)
    } catch (err) {
      setRenameError(err.message || 'Unable to rename report.')
    } finally {
      setIsRenaming(false)
    }
  }

  async function handleDeleteReport() {
    if (!deleteTarget) return
    setIsDeleting(true)
    setActionError('')
    setActionSuccess('')
    try {
      const deletedTitle = deleteTarget.title
      await reportService.deleteReport(deleteTarget.id)
      setDeleteTarget(null)
      setMobileView('list')
      await loadReports({ targetPage: page })
      setActionSuccess(`Report "${deletedTitle}" deleted.`)
    } catch (err) {
      setActionError(err.message || 'Unable to delete report.')
    } finally {
      setIsDeleting(false)
    }
  }

  async function handleExportPdf(report) {
    setIsExporting(true)
    setExportError('')
    try {
      const { blob, filename } = await reportService.exportReportPdf(report.id)
      const blobUrl = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = blobUrl
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(() => window.URL.revokeObjectURL(blobUrl), 1000)
    } catch (err) {
      setExportError(err.message || 'Unable to export PDF report.')
    } finally {
      setIsExporting(false)
    }
  }

  async function handleOpenCitationPdf(citation) {
    if (
      !citation ||
      citation.verification_status === 'SOURCE_DELETED' ||
      !citation.source_available ||
      !citation.document_id
    ) {
      return
    }
    try {
      const doc = await documentService.getDocument(citation.document_id)
      setPreviewState({ document: doc, initialPage: citation.page_number })
    } catch (err) {
      setActionError(err.message || 'Unable to open cited PDF page.')
    }
  }

  return (
    <AppLayout>
      <div className="mx-auto max-w-7xl space-y-6">
        {/* Header */}
        <div className="glass-panel-elevated flex flex-col gap-4 rounded-2xl p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-gradient-electric text-2xl font-semibold tracking-tight">
              Research Reports
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Generate structured multi-section syntheses grounded in your PDFs with verifiable
              page citations and PDF export.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setIsLoadingList(true)
                loadReports({ targetPage: page })
                if (selectedReportId) {
                  loadReportDetail(selectedReportId)
                }
              }}
              disabled={isLoadingList}
            >
              <RefreshCw
                className={`h-4 w-4 ${isLoadingList ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              <span>Refresh</span>
            </Button>
            <Button
              size="sm"
              onClick={() => {
                setCreateError('')
                setCreateDefaults({ collectionId: '', documentId: '' })
                setCreateModalOpen(true)
              }}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>New Report</span>
            </Button>
          </div>
        </div>

        {actionSuccess && <Alert variant="success">{actionSuccess}</Alert>}
        {actionError && <Alert variant="error">{actionError}</Alert>}

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Reports List Panel */}
          <section
            aria-label="Research reports directory"
            className={`glass-panel flex flex-col overflow-hidden rounded-2xl lg:col-span-4 ${
              mobileView === 'list' ? 'flex' : 'hidden lg:flex'
            }`}
          >
            <div className="space-y-3 border-b border-slate-800/80 bg-slate-950/45 p-4">
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search reports..."
                  aria-label="Search research reports"
                  className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/75 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                />
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1 text-xs font-medium text-slate-400">
                  {totalCount} {totalCount === 1 ? 'report' : 'reports'}
                </span>

                <select
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value)
                    setPage(1)
                  }}
                  aria-label="Filter reports by status"
                  className="rounded-xl border border-slate-700/80 bg-slate-950/80 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-400/75 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  <option value="">All statuses</option>
                  <option value="COMPLETED">Completed</option>
                  <option value="GENERATING">Generating</option>
                  <option value="QUEUED">Queued</option>
                  <option value="FAILED">Failed</option>
                </select>
              </div>
            </div>

            <div className="flex-1 p-3">
              {isLoadingList ? (
                <div className="space-y-2.5">
                  {[1, 2, 3].map((idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-slate-800/80 bg-slate-950/45 p-4 space-y-2"
                    >
                      <div className="skeleton-shimmer h-4 w-48 rounded" />
                      <div className="skeleton-shimmer h-3 w-36 rounded" />
                    </div>
                  ))}
                </div>
              ) : listError ? (
                <Alert variant="error" title="Could not load reports">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>{listError}</span>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => loadReports({ targetPage: page })}
                    >
                      Retry
                    </Button>
                  </div>
                </Alert>
              ) : reports.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/45 px-5 py-12 text-center">
                  <FileBarChart2 className="mx-auto h-7 w-7 text-slate-500" aria-hidden="true" />
                  <h3 className="mt-3 text-sm font-semibold text-white">
                    {appliedSearch || statusFilter
                      ? 'No matching research reports'
                      : 'No research reports yet'}
                  </h3>
                  <p className="mt-1 text-xs text-slate-400">
                    {appliedSearch || statusFilter
                      ? 'Try clearing your search or status filter.'
                      : 'Create your first report from completed PDFs or a collection.'}
                  </p>
                  {!appliedSearch && !statusFilter && (
                    <Button
                      size="sm"
                      className="mt-4"
                      onClick={() => {
                        setCreateError('')
                        setCreateDefaults({ collectionId: '', documentId: '' })
                        setCreateModalOpen(true)
                      }}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>New Report</span>
                    </Button>
                  )}
                </div>
              ) : (
                <ul className="space-y-2.5">
                  {reports.map((rep) => {
                    const isSelected = rep.id === selectedReportId
                    return (
                      <li key={rep.id}>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedReportId(rep.id)
                            setExportError('')
                            setMobileView('detail')
                          }}
                          className={`w-full rounded-xl border p-3.5 text-left transition-all cursor-pointer ${
                            isSelected
                              ? 'border-cyan-400/45 bg-gradient-to-r from-indigo-500/18 to-cyan-500/10 shadow-[0_0_24px_-12px_rgba(34,211,238,0.6)]'
                              : 'border-slate-800/85 bg-slate-950/50 hover:border-slate-700 hover:bg-slate-900/60'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="line-clamp-2 text-sm font-semibold text-white">
                              {rep.title}
                            </p>
                            <ReportStatusBadge status={rep.status} />
                          </div>

                          <p className="mt-1.5 line-clamp-2 text-xs text-slate-400">
                            {rep.research_question}
                          </p>

                          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                            <span>{formatDateTime(rep.created_at)}</span>
                            <div className="flex items-center gap-2">
                              {rep.has_deleted_sources && (
                                <span
                                  className="inline-flex items-center gap-1 text-amber-300"
                                  title="One or more source documents were deleted"
                                >
                                  <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                                  <span>Source deleted</span>
                                </span>
                              )}
                              <span>{rep.source_document_count} PDF(s)</span>
                            </div>
                          </div>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>

            {totalPages > 1 && !isLoadingList && !listError && (
              <nav
                aria-label="Research reports pagination"
                className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 bg-slate-950/45 px-4 py-3 text-xs text-slate-300"
              >
                <span>
                  Page <strong className="text-white">{page}</strong> of{' '}
                  <strong className="text-white">{totalPages}</strong>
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

          {/* Reader Panel */}
          <section
            aria-label="Research report reader"
            className={`glass-panel flex min-h-[28rem] flex-col overflow-hidden rounded-2xl lg:col-span-8 ${
              mobileView === 'detail' ? 'flex' : 'hidden lg:flex'
            }`}
          >
            <ReportReader
              report={reportDetail}
              isLoading={isLoadingDetail}
              error={detailError}
              isExporting={isExporting}
              exportError={exportError}
              onRetryLoad={() => loadReportDetail(selectedReportId)}
              onBackToList={() => setMobileView('list')}
              onOpenRename={(rep) => {
                setRenameError('')
                setRenameTarget(rep)
              }}
              onOpenDelete={(rep) => setDeleteTarget(rep)}
              onExportPdf={handleExportPdf}
              onOpenCitationPdf={handleOpenCitationPdf}
              onRetryGenerate={() => {
                setCreateError('')
                setCreateDefaults({ collectionId: '', documentId: '' })
                setCreateModalOpen(true)
              }}
            />
          </section>
        </div>
      </div>

      <CreateReportModal
        isOpen={createModalOpen}
        initialCollectionId={createDefaults.collectionId}
        initialDocumentId={createDefaults.documentId}
        cooldownSeconds={createCooldownSeconds}
        isSubmitting={isCreating}
        error={createError}
        onClose={() => !isCreating && setCreateModalOpen(false)}
        onSubmit={handleCreateReport}
      />

      <RenameReportModal
        report={renameTarget}
        isSaving={isRenaming}
        error={renameError}
        onClose={() => !isRenaming && setRenameTarget(null)}
        onSubmit={handleRenameReport}
      />

      <ConfirmModal
        isOpen={Boolean(deleteTarget)}
        title="Delete research report?"
        description={
          deleteTarget ? (
            <>
              Are you sure you want to permanently delete{' '}
              <span className="font-medium text-white">{deleteTarget.title}</span>? Your source
              PDF documents will remain untouched.
            </>
          ) : null
        }
        confirmLabel="Delete Report"
        confirmingLabel="Deleting..."
        isProcessing={isDeleting}
        onCancel={() => !isDeleting && setDeleteTarget(null)}
        onConfirm={handleDeleteReport}
      />

      <DocumentPreviewModal
        key={previewState.document?.id || 'closed'}
        document={previewState.document}
        initialPage={previewState.initialPage}
        onClose={() => setPreviewState({ document: null, initialPage: null })}
      />
    </AppLayout>
  )
}
