import { FolderPlus, Pencil, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useDialogA11y } from '../../hooks/useDialogA11y'
import { documentService } from '../../services/documentService'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { Input } from '../ui/Input'

function CollectionFormDialog({ initialCollection, isSubmitting, error, onClose, onSubmit }) {
  const isEditing = Boolean(initialCollection)
  const [name, setName] = useState(initialCollection?.name || '')
  const [description, setDescription] = useState(initialCollection?.description || '')
  const [selectedDocIds, setSelectedDocIds] = useState([])
  const [availableDocs, setAvailableDocs] = useState([])
  const [isLoadingDocs, setIsLoadingDocs] = useState(!isEditing)
  const [validationError, setValidationError] = useState('')
  const dialogRef = useRef(null)

  useDialogA11y({
    isOpen: true,
    containerRef: dialogRef,
    onClose,
    disabled: isSubmitting,
  })

  useEffect(() => {
    if (isEditing) {
      return undefined
    }

    const controller = new AbortController()
    let active = true
    documentService
      .listDocuments({
        page: 1,
        pageSize: 50,
        status: 'COMPLETED',
        signal: controller.signal,
      })
      .then((result) => {
        if (active) {
          setAvailableDocs(result?.items || [])
        }
      })
      .catch((err) => {
        if (active && err?.name !== 'AbortError') {
          setAvailableDocs([])
        }
      })
      .finally(() => {
        if (active) {
          setIsLoadingDocs(false)
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [isEditing])

  function toggleDocumentSelection(documentId) {
    setSelectedDocIds((prev) =>
      prev.includes(documentId) ? prev.filter((id) => id !== documentId) : [...prev, documentId],
    )
  }

  function handleSubmit(event) {
    event.preventDefault()
    const cleanedName = name.trim()
    if (!cleanedName) {
      setValidationError('Collection name is required.')
      return
    }
    if (cleanedName.length > 150) {
      setValidationError('Collection name must not exceed 150 characters.')
      return
    }
    if (description.trim().length > 2000) {
      setValidationError('Collection description must not exceed 2000 characters.')
      return
    }
    setValidationError('')
    onSubmit({
      name: cleanedName,
      description: description.trim() ? description.trim() : null,
      documentIds: selectedDocIds,
    })
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="collection-form-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSubmitting) {
          onClose()
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="glass-panel-elevated animate-fade-up flex max-h-[90vh] w-full max-w-lg flex-col overflow-hidden rounded-2xl focus:outline-none"
      >
        <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl border border-indigo-400/30 bg-indigo-500/15 p-2 text-indigo-300">
              {isEditing ? (
                <Pencil className="h-4 w-4" aria-hidden="true" />
              ) : (
                <FolderPlus className="h-4 w-4" aria-hidden="true" />
              )}
            </div>
            <div>
              <h3 id="collection-form-modal-title" className="text-base font-semibold text-white">
                {isEditing ? 'Edit Collection' : 'New Collection'}
              </h3>
              <p className="text-xs text-slate-400">
                {isEditing
                  ? 'Update the collection name or summary description.'
                  : 'Group completed PDFs for focused AI conversations and research reports.'}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Close collection dialog"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5">
          {(validationError || error) && <Alert variant="error">{validationError || error}</Alert>}

          <Input
            id="collection-name-input"
            label="Collection Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g., Q4 Engineering Architecture"
            maxLength={150}
            required
          />

          <div className="space-y-1.5">
            <label
              htmlFor="collection-description-input"
              className="block text-sm font-medium text-slate-200"
            >
              Description <span className="text-xs font-normal text-slate-400">(optional)</span>
            </label>
            <textarea
              id="collection-description-input"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              maxLength={2000}
              placeholder="Summarize what documents belong in this collection..."
              className="block w-full rounded-xl border border-slate-700/80 bg-slate-950/75 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 shadow-inner transition-colors focus:border-cyan-400/85 focus:outline-none focus:ring-2 focus:ring-cyan-400/25"
            />
          </div>

          {!isEditing && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-slate-200">
                  Initial Completed PDFs{' '}
                  <span className="text-xs font-normal text-slate-400">(optional)</span>
                </span>
                <span className="text-xs text-cyan-300">
                  {selectedDocIds.length} selected
                </span>
              </div>

              {isLoadingDocs ? (
                <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/45 p-3">
                  <div className="skeleton-shimmer h-4 w-48 rounded" />
                  <div className="skeleton-shimmer h-4 w-40 rounded" />
                </div>
              ) : availableDocs.length === 0 ? (
                <p className="rounded-xl border border-dashed border-slate-800 bg-slate-950/40 px-3 py-3 text-xs text-slate-400">
                  No completed PDFs available yet. You can still create an empty collection and add
                  documents later.
                </p>
              ) : (
                <div className="max-h-44 space-y-1.5 overflow-y-auto rounded-xl border border-slate-800/90 bg-slate-950/55 p-2.5">
                  {availableDocs.map((doc) => {
                    const checked = selectedDocIds.includes(doc.id)
                    return (
                      <label
                        key={doc.id}
                        className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-xs transition-colors ${
                          checked
                            ? 'border-cyan-400/40 bg-cyan-500/10 text-white'
                            : 'border-transparent text-slate-300 hover:bg-slate-900/70'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleDocumentSelection(doc.id)}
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
            <Button type="submit" isLoading={isSubmitting}>
              {isEditing ? 'Save Changes' : 'Create Collection'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function CollectionFormModal({
  isOpen,
  initialCollection = null,
  isSubmitting = false,
  error = '',
  onClose,
  onSubmit,
}) {
  if (!isOpen) {
    return null
  }
  return (
    <CollectionFormDialog
      key={initialCollection?.id || 'create'}
      initialCollection={initialCollection}
      isSubmitting={isSubmitting}
      error={error}
      onClose={onClose}
      onSubmit={onSubmit}
    />
  )
}
