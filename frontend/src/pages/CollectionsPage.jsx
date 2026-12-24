import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Eye,
  FileBarChart2,
  FilePlus2,
  FileText,
  FolderKanban,
  FolderPlus,
  MessageSquareText,
  Pencil,
  RefreshCw,
  Search,
  Trash2,
  Unlink,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CollectionDocumentPickerModal } from '../components/collections/CollectionDocumentPickerModal'
import { CollectionFormModal } from '../components/collections/CollectionFormModal'
import { DocumentPreviewModal } from '../components/documents/DocumentPreviewModal'
import { DocumentStatusBadge } from '../components/documents/DocumentStatusBadge'
import { Alert } from '../components/ui/Alert'
import { Button } from '../components/ui/Button'
import { ConfirmModal } from '../components/ui/ConfirmModal'
import { AppLayout } from '../layouts/AppLayout'
import { collectionService } from '../services/collectionService'

const COLLECTIONS_PAGE_SIZE = 12

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatDate(isoString) {
  if (!isoString) return '—'
  return new Date(isoString).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

export function CollectionsPage() {
  const navigate = useNavigate()

  const [collections, setCollections] = useState([])
  const [totalCount, setTotalCount] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(0)
  const [isLoadingList, setIsLoadingList] = useState(true)
  const [listError, setListError] = useState('')

  const [searchInput, setSearchInput] = useState('')
  const [appliedSearch, setAppliedSearch] = useState('')
  const [sortBy, setSortBy] = useState('recent')

  const [selectedCollectionId, setSelectedCollectionId] = useState(null)
  const [detail, setDetail] = useState(null)
  const [detailSearchInput, setDetailSearchInput] = useState('')
  const [appliedDetailSearch, setAppliedDetailSearch] = useState('')
  const [isLoadingDetail, setIsLoadingDetail] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [mobileView, setMobileView] = useState('list')

  const [formState, setFormState] = useState({ open: false, collection: null })
  const [isSavingForm, setIsSavingForm] = useState(false)
  const [formError, setFormError] = useState('')

  const [deleteTarget, setDeleteTarget] = useState(null)
  const [isDeletingCollection, setIsDeletingCollection] = useState(false)

  const [pickerOpen, setPickerOpen] = useState(false)
  const [addingDocumentId, setAddingDocumentId] = useState(null)
  const [removingDocumentId, setRemovingDocumentId] = useState(null)
  const [pickerError, setPickerError] = useState('')

  const [actionSuccess, setActionSuccess] = useState('')
  const [actionError, setActionError] = useState('')
  const [previewDocument, setPreviewDocument] = useState(null)

  const listReqIdRef = useRef(0)
  const detailReqIdRef = useRef(0)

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

  useEffect(() => {
    const timer = setTimeout(() => {
      setAppliedDetailSearch(detailSearchInput)
    }, 250)
    return () => clearTimeout(timer)
  }, [detailSearchInput])

  const loadCollections = useCallback(
    async ({ signal, targetPage = page } = {}) => {
      const reqId = ++listReqIdRef.current
      setIsLoadingList(true)
      try {
        const result = await collectionService.listCollections({
          page: targetPage,
          pageSize: COLLECTIONS_PAGE_SIZE,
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

        setCollections(items)
        setTotalCount(result?.total ?? 0)
        setTotalPages(serverTotalPages)
        setListError('')

        setSelectedCollectionId((prevId) => {
          if (prevId && items.some((item) => item.id === prevId)) {
            return prevId
          }
          return items[0]?.id || null
        })
      } catch (err) {
        if (err?.name === 'AbortError' || reqId !== listReqIdRef.current) {
          return
        }
        setListError(err.message || 'Unable to load collections.')
      } finally {
        if (reqId === listReqIdRef.current) {
          setIsLoadingList(false)
        }
      }
    },
    [page, appliedSearch],
  )

  const loadCollectionDetail = useCallback(
    async (collectionId, { signal, docSearch = appliedDetailSearch } = {}) => {
      if (!collectionId) {
        setDetail(null)
        setDetailError('')
        setIsLoadingDetail(false)
        return
      }
      const reqId = ++detailReqIdRef.current
      setIsLoadingDetail(true)
      try {
        const data = await collectionService.getCollection(collectionId, {
          search: docSearch,
          signal,
        })
        if (reqId !== detailReqIdRef.current) {
          return
        }
        setDetail(data)
        setDetailError('')
      } catch (err) {
        if (err?.name === 'AbortError' || reqId !== detailReqIdRef.current) {
          return
        }
        setDetail(null)
        setDetailError(err.message || 'Unable to load collection details.')
      } finally {
        if (reqId === detailReqIdRef.current) {
          setIsLoadingDetail(false)
        }
      }
    },
    [appliedDetailSearch],
  )

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.resolve().then(() => {
      if (active) {
        loadCollections({ signal: controller.signal, targetPage: page })
      }
    })
    return () => {
      active = false
      controller.abort()
    }
  }, [page, loadCollections])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.resolve().then(() => {
      if (active) {
        loadCollectionDetail(selectedCollectionId, { signal: controller.signal })
      }
    })
    return () => {
      active = false
      controller.abort()
    }
  }, [selectedCollectionId, loadCollectionDetail])

  const sortedCollections = useMemo(() => {
    const copy = [...collections]
    if (sortBy === 'name') {
      copy.sort((a, b) => a.name.localeCompare(b.name))
    } else if (sortBy === 'count') {
      copy.sort((a, b) => (b.document_count ?? 0) - (a.document_count ?? 0))
    } else {
      copy.sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at))
    }
    return copy
  }, [collections, sortBy])

  const completedDetailDocs = useMemo(
    () => (detail?.documents || []).filter((doc) => doc.processing_status === 'COMPLETED'),
    [detail],
  )

  function handleSelectCollection(collectionId) {
    setSelectedCollectionId(collectionId)
    setDetailSearchInput('')
    setAppliedDetailSearch('')
    setActionError('')
    setActionSuccess('')
    setMobileView('detail')
  }

  async function handleSaveCollectionForm({ name, description, documentIds }) {
    setIsSavingForm(true)
    setFormError('')
    setActionError('')
    setActionSuccess('')
    try {
      if (formState.collection) {
        const updated = await collectionService.updateCollection(formState.collection.id, {
          name,
          description,
        })
        setCollections((prev) =>
          prev.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)),
        )
        if (detail?.id === updated.id) {
          setDetail((prev) => (prev ? { ...prev, ...updated } : prev))
        }
        setActionSuccess(`Collection "${updated.name}" updated.`)
      } else {
        const created = await collectionService.createCollection({
          name,
          description,
          documentIds,
        })
        setPage(1)
        await loadCollections({ targetPage: 1 })
        setSelectedCollectionId(created.id)
        setDetail(created)
        setMobileView('detail')
        setActionSuccess(`Collection "${created.name}" created.`)
      }
      setFormState({ open: false, collection: null })
    } catch (err) {
      setFormError(err.message || 'Unable to save collection.')
    } finally {
      setIsSavingForm(false)
    }
  }

  async function handleConfirmDeleteCollection() {
    if (!deleteTarget) return
    setIsDeletingCollection(true)
    setActionError('')
    setActionSuccess('')
    try {
      const removedName = deleteTarget.name
      await collectionService.deleteCollection(deleteTarget.id)
      setDeleteTarget(null)
      setMobileView('list')
      await loadCollections({ targetPage: page })
      setActionSuccess(
        `Collection "${removedName}" deleted. Underlying PDF documents were preserved.`,
      )
    } catch (err) {
      setActionError(err.message || 'Unable to delete collection.')
    } finally {
      setIsDeletingCollection(false)
    }
  }

  async function handleAddDocument(documentId) {
    if (!detail) return
    setAddingDocumentId(documentId)
    setPickerError('')
    setActionError('')
    setActionSuccess('')
    try {
      const updated = await collectionService.addDocument(detail.id, documentId)
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              documents: updated.documents || [],
              document_count: updated.document_count ?? 0,
            }
          : prev,
      )
      setCollections((prev) =>
        prev.map((item) =>
          item.id === detail.id
            ? { ...item, document_count: updated.document_count ?? item.document_count }
            : item,
        ),
      )
      setActionSuccess('Document added to collection.')
    } catch (err) {
      setPickerError(err.message || 'Unable to add document to collection.')
    } finally {
      setAddingDocumentId(null)
    }
  }

  async function handleRemoveDocument(document) {
    if (!detail) return
    setRemovingDocumentId(document.id)
    setActionError('')
    setActionSuccess('')
    try {
      const updated = await collectionService.removeDocument(detail.id, document.id)
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              documents: updated.documents || [],
              document_count: updated.document_count ?? 0,
            }
          : prev,
      )
      setCollections((prev) =>
        prev.map((item) =>
          item.id === detail.id
            ? { ...item, document_count: updated.document_count ?? item.document_count }
            : item,
        ),
      )
      setActionSuccess(`Removed "${document.original_name}" from collection.`)
    } catch (err) {
      setActionError(err.message || 'Unable to remove document from collection.')
    } finally {
      setRemovingDocumentId(null)
    }
  }

  return (
    <AppLayout>
      <div className="mx-auto max-w-7xl space-y-6">
        {/* Page header */}
        <div className="glass-panel-elevated flex flex-col gap-4 rounded-2xl p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-gradient-electric text-2xl font-semibold tracking-tight">
              Collections
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Curate topic-focused sets of completed PDFs for scoped AI chat and structured research
              reports.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                loadCollections({ targetPage: page })
                if (selectedCollectionId) {
                  loadCollectionDetail(selectedCollectionId)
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
                setFormError('')
                setFormState({ open: true, collection: null })
              }}
            >
              <FolderPlus className="h-4 w-4" aria-hidden="true" />
              <span>New Collection</span>
            </Button>
          </div>
        </div>

        {actionSuccess && <Alert variant="success">{actionSuccess}</Alert>}
        {actionError && <Alert variant="error">{actionError}</Alert>}

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Collection List Panel */}
          <section
            aria-label="Collections directory"
            className={`glass-panel flex flex-col overflow-hidden rounded-2xl lg:col-span-5 ${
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
                  placeholder="Search collections..."
                  aria-label="Search collections"
                  className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/75 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                />
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1 text-xs font-medium text-slate-400">
                  {totalCount} {totalCount === 1 ? 'collection' : 'collections'}
                </span>

                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  aria-label="Sort collections"
                  className="rounded-xl border border-slate-700/80 bg-slate-950/80 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-400/75 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  <option value="recent">Recently updated</option>
                  <option value="name">Name (A–Z)</option>
                  <option value="count">Most documents</option>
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
                      <div className="skeleton-shimmer h-4 w-44 rounded" />
                      <div className="skeleton-shimmer h-3 w-56 rounded" />
                    </div>
                  ))}
                </div>
              ) : listError ? (
                <Alert variant="error" title="Could not load collections">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>{listError}</span>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => loadCollections({ targetPage: page })}
                    >
                      Retry
                    </Button>
                  </div>
                </Alert>
              ) : sortedCollections.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/45 px-5 py-12 text-center">
                  <FolderKanban className="mx-auto h-7 w-7 text-slate-500" aria-hidden="true" />
                  <h3 className="mt-3 text-sm font-semibold text-white">
                    {appliedSearch ? 'No matching collections' : 'No collections yet'}
                  </h3>
                  <p className="mt-1 text-xs text-slate-400">
                    {appliedSearch
                      ? 'Try a different search term or clear your filter.'
                      : 'Create your first collection to group related PDFs together.'}
                  </p>
                  {!appliedSearch && (
                    <Button
                      size="sm"
                      className="mt-4"
                      onClick={() => {
                        setFormError('')
                        setFormState({ open: true, collection: null })
                      }}
                    >
                      <FolderPlus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Create Collection</span>
                    </Button>
                  )}
                </div>
              ) : (
                <ul className="space-y-2.5">
                  {sortedCollections.map((col) => {
                    const isSelected = col.id === selectedCollectionId
                    return (
                      <li key={col.id}>
                        <div
                          className={`group rounded-xl border p-3.5 transition-all ${
                            isSelected
                              ? 'border-cyan-400/45 bg-gradient-to-r from-indigo-500/18 to-cyan-500/10 shadow-[0_0_24px_-12px_rgba(34,211,238,0.6)]'
                              : 'border-slate-800/85 bg-slate-950/50 hover:border-slate-700 hover:bg-slate-900/60'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <button
                              type="button"
                              onClick={() => handleSelectCollection(col.id)}
                              className="min-w-0 flex-1 text-left cursor-pointer"
                            >
                              <p className="truncate text-sm font-semibold text-white group-hover:text-cyan-200">
                                {col.name}
                              </p>
                              {col.description && (
                                <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                                  {col.description}
                                </p>
                              )}
                            </button>

                            <span className="shrink-0 rounded-full border border-indigo-400/30 bg-indigo-500/15 px-2 py-0.5 text-[11px] font-medium text-indigo-200">
                              {col.document_count} PDF{col.document_count === 1 ? '' : 's'}
                            </span>
                          </div>

                          <div className="mt-3 flex items-center justify-between gap-2 text-[11px] text-slate-400">
                            <span>Updated {formatDate(col.updated_at)}</span>
                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                aria-label={`Edit ${col.name}`}
                                onClick={() => {
                                  setFormError('')
                                  setFormState({ open: true, collection: col })
                                }}
                                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-cyan-300 cursor-pointer"
                              >
                                <Pencil className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                aria-label={`Delete ${col.name}`}
                                onClick={() => setDeleteTarget(col)}
                                className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-950/60 hover:text-rose-300 cursor-pointer"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </div>
                        </div>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>

            {totalPages > 1 && !isLoadingList && !listError && (
              <nav
                aria-label="Collections pagination"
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

          {/* Collection Detail Panel */}
          <section
            aria-label="Collection details"
            className={`glass-panel flex flex-col overflow-hidden rounded-2xl lg:col-span-7 ${
              mobileView === 'detail' ? 'flex' : 'hidden lg:flex'
            }`}
          >
            {!selectedCollectionId ? (
              <div className="flex flex-1 flex-col items-center justify-center px-6 py-16 text-center">
                <FolderKanban className="h-9 w-9 text-slate-600" aria-hidden="true" />
                <h3 className="mt-3 text-base font-semibold text-white">Select a Collection</h3>
                <p className="mt-1 max-w-sm text-xs leading-relaxed text-slate-400">
                  Choose a collection from the list or create a new one to organize completed PDFs,
                  ask scoped AI questions, and generate cited research reports.
                </p>
              </div>
            ) : isLoadingDetail && !detail ? (
              <div className="space-y-4 p-6">
                <div className="skeleton-shimmer h-7 w-64 rounded-lg" />
                <div className="skeleton-shimmer h-4 w-full max-w-md rounded" />
                <div className="space-y-2.5 pt-4">
                  <div className="skeleton-shimmer h-16 w-full rounded-xl" />
                  <div className="skeleton-shimmer h-16 w-full rounded-xl" />
                </div>
              </div>
            ) : detailError ? (
              <div className="p-6">
                <Alert variant="error" title="Unable to load collection">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>{detailError}</span>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => loadCollectionDetail(selectedCollectionId)}
                    >
                      Retry
                    </Button>
                  </div>
                </Alert>
              </div>
            ) : detail ? (
              <>
                <div className="border-b border-slate-800/80 bg-slate-950/45 p-5">
                  <div className="mb-3 lg:hidden">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setMobileView('list')}
                      className="px-2"
                    >
                      <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                      <span>All Collections</span>
                    </Button>
                  </div>

                  <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2.5">
                        <h3 className="truncate text-lg font-semibold text-white">{detail.name}</h3>
                        <span className="rounded-full border border-cyan-400/30 bg-cyan-500/12 px-2.5 py-0.5 text-xs font-medium text-cyan-200">
                          {detail.document_count} PDF{detail.document_count === 1 ? '' : 's'}
                        </span>
                      </div>
                      <p className="mt-1.5 text-sm text-slate-300">
                        {detail.description || 'No description added for this collection.'}
                      </p>
                      <p className="mt-1.5 text-xs text-slate-400">
                        Created {formatDate(detail.created_at)} · Updated{' '}
                        {formatDate(detail.updated_at)}
                      </p>
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setPickerError('')
                          setPickerOpen(true)
                        }}
                      >
                        <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Add PDF</span>
                      </Button>

                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={completedDetailDocs.length === 0}
                        aria-label="Ask AI about this collection"
                        onClick={() => navigate(`/workspace?collectionId=${detail.id}`)}
                      >
                        <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Ask AI</span>
                      </Button>

                      <Button
                        size="sm"
                        disabled={completedDetailDocs.length === 0}
                        onClick={() => navigate(`/reports?collectionId=${detail.id}`)}
                      >
                        <FileBarChart2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Generate Report</span>
                      </Button>
                    </div>
                  </div>
                </div>

                {/* Member documents toolbar */}
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 px-5 py-3">
                  <div className="relative flex-1 min-w-full sm:min-w-[200px] sm:max-w-sm">
                    <Search
                      className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                      aria-hidden="true"
                    />
                    <input
                      type="search"
                      value={detailSearchInput}
                      onChange={(e) => setDetailSearchInput(e.target.value)}
                      placeholder="Filter PDFs in this collection..."
                      aria-label="Filter PDFs in this collection"
                      className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 py-1.5 pl-9 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/75 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                    />
                  </div>

                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setFormError('')
                        setFormState({ open: true, collection: detail })
                      }}
                    >
                      <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Rename</span>
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setDeleteTarget(detail)}
                      className="text-rose-400 hover:bg-rose-950/50 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Delete</span>
                    </Button>
                  </div>
                </div>

                {/* Member document cards */}
                <div className="flex-1 p-5">
                  {detail.documents.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/45 px-5 py-12 text-center">
                      <FileText className="mx-auto h-7 w-7 text-slate-500" aria-hidden="true" />
                      <h4 className="mt-3 text-sm font-semibold text-white">
                        {appliedDetailSearch
                          ? 'No matching documents in collection'
                          : 'This collection has no PDFs yet'}
                      </h4>
                      <p className="mt-1 text-xs text-slate-400">
                        {appliedDetailSearch
                          ? 'Clear your collection document search to see all member PDFs.'
                          : 'Add completed PDF documents to unlock scoped Ask AI threads and Research Reports.'}
                      </p>
                      {!appliedDetailSearch && (
                        <Button
                          size="sm"
                          variant="secondary"
                          className="mt-4"
                          onClick={() => {
                            setPickerError('')
                            setPickerOpen(true)
                          }}
                        >
                          <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Add Completed PDF</span>
                        </Button>
                      )}
                    </div>
                  ) : (
                    <ul className="space-y-3">
                      {detail.documents.map((doc) => (
                        <li
                          key={doc.id}
                          className="flex flex-col gap-3 rounded-xl border border-slate-800/85 bg-slate-950/55 p-4 transition-colors hover:border-cyan-400/30 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <FileText
                                className="h-4 w-4 shrink-0 text-indigo-300"
                                aria-hidden="true"
                              />
                              <button
                                type="button"
                                onClick={() => setPreviewDocument(doc)}
                                className="truncate text-left text-sm font-semibold text-white hover:text-cyan-300 cursor-pointer"
                              >
                                {doc.original_name}
                              </button>
                              <DocumentStatusBadge status={doc.processing_status} />
                            </div>
                            <p className="text-xs text-slate-400">
                              {formatBytes(doc.file_size)}
                              {doc.page_count != null ? ` · ${doc.page_count} page(s)` : ''}
                            </p>
                          </div>

                          <div className="flex shrink-0 flex-wrap items-center gap-2">
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => setPreviewDocument(doc)}
                            >
                              <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Preview</span>
                            </Button>

                            {doc.processing_status === 'COMPLETED' && (
                              <Link to={`/workspace?documentId=${doc.id}`}>
                                <Button size="sm" variant="secondary">
                                  <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Ask AI</span>
                                </Button>
                              </Link>
                            )}

                            <Button
                              size="sm"
                              variant="ghost"
                              isLoading={removingDocumentId === doc.id}
                              disabled={Boolean(removingDocumentId)}
                              onClick={() => handleRemoveDocument(doc)}
                              className="text-rose-400 hover:bg-rose-950/50 hover:text-rose-300"
                              aria-label={`Remove ${doc.original_name} from collection`}
                            >
                              <Unlink className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Remove</span>
                            </Button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            ) : null}
          </section>
        </div>
      </div>

      <CollectionFormModal
        isOpen={formState.open}
        initialCollection={formState.collection}
        isSubmitting={isSavingForm}
        error={formError}
        onClose={() => !isSavingForm && setFormState({ open: false, collection: null })}
        onSubmit={handleSaveCollectionForm}
      />

      <CollectionDocumentPickerModal
        isOpen={pickerOpen}
        collectionName={detail?.name || ''}
        existingDocumentIds={(detail?.documents || []).map((d) => d.id)}
        addingDocumentId={addingDocumentId}
        error={pickerError}
        onClose={() => !addingDocumentId && setPickerOpen(false)}
        onAddDocument={handleAddDocument}
      />

      <DocumentPreviewModal
        key={previewDocument?.id || 'closed'}
        document={previewDocument}
        onClose={() => setPreviewDocument(null)}
      />

      <ConfirmModal
        isOpen={Boolean(deleteTarget)}
        title="Delete collection?"
        description={
          deleteTarget ? (
            <>
              Are you sure you want to delete{' '}
              <span className="font-medium text-white">{deleteTarget.name}</span>? Only the
              collection grouping is deleted—your underlying PDF documents remain safely in My
              Documents.
            </>
          ) : null
        }
        confirmLabel="Delete Collection"
        confirmingLabel="Deleting..."
        isProcessing={isDeletingCollection}
        onCancel={() => !isDeletingCollection && setDeleteTarget(null)}
        onConfirm={handleConfirmDeleteCollection}
      />
    </AppLayout>
  )
}
