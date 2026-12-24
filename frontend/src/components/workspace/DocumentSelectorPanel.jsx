import { CheckSquare, Eye, FolderOpen, Square } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from '../ui/Button'
import { Spinner } from '../ui/Spinner'

export function DocumentSelectorPanel({
  completedDocuments,
  attachedDocumentIds,
  hasActiveConversation,
  isLoadingDocs,
  isLoadingMoreDocs = false,
  hasMoreDocs = false,
  isUpdatingScope,
  onToggleDocument,
  onDetachAll,
  onLoadMoreDocs,
  onPreviewDocument,
}) {
  const attachedSet = new Set(attachedDocumentIds)

  return (
    <div className="flex flex-col border-t border-slate-800/80 bg-slate-950/60">
      <div className="flex items-center justify-between border-b border-slate-800/80 bg-slate-950/75 px-4 py-2.5">
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
            Selected Documents ({attachedDocumentIds.length})
          </h3>
          <p className="text-[11px] text-slate-400">Completed PDFs available for retrieval</p>
        </div>
        {hasActiveConversation && attachedDocumentIds.length > 0 && (
          <button
            type="button"
            disabled={isUpdatingScope}
            onClick={onDetachAll}
            className="text-[11px] font-medium text-slate-400 hover:text-rose-400 disabled:opacity-50 cursor-pointer"
          >
            Clear all
          </button>
        )}
      </div>

      <div className="max-h-60 overflow-y-auto p-2">
        {!hasActiveConversation ? (
          <p className="px-2 py-4 text-center text-xs text-slate-400">
            Select or create a conversation to attach PDFs.
          </p>
        ) : isLoadingDocs ? (
          <div className="space-y-1.5 p-1">
            {[1, 2].map((idx) => (
              <div key={idx} className="skeleton-shimmer h-10 rounded-lg" />
            ))}
          </div>
        ) : completedDocuments.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/50 p-3 text-center">
            <FolderOpen className="mx-auto h-5 w-5 text-slate-600" aria-hidden="true" />
            <p className="mt-1.5 text-xs font-medium text-slate-200">No completed PDFs yet</p>
            <Link
              to="/documents"
              className="mt-1 inline-block text-[11px] font-medium text-cyan-300 hover:underline"
            >
              Upload PDFs in My Documents
            </Link>
          </div>
        ) : (
          <ul className="space-y-1">
            {completedDocuments.map((doc) => {
              const isAttached = attachedSet.has(doc.id)
              return (
                <li
                  key={doc.id}
                  className={`flex items-center justify-between gap-2 rounded-xl border px-2.5 py-2 transition-colors ${
                    isAttached
                      ? 'border-cyan-400/35 bg-indigo-500/12'
                      : 'border-transparent hover:border-slate-800 hover:bg-slate-900/60'
                  }`}
                >
                  <button
                    type="button"
                    disabled={isUpdatingScope}
                    onClick={() => onToggleDocument(doc.id, !isAttached)}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left disabled:opacity-60 cursor-pointer"
                  >
                    {isAttached ? (
                      <CheckSquare className="h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
                    ) : (
                      <Square className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-medium text-slate-100">
                        {doc.original_name}
                      </p>
                      <p className="text-[10px] text-slate-400">
                        {doc.page_count != null ? `${doc.page_count} page(s)` : 'Ready'}
                      </p>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => onPreviewDocument(doc)}
                    aria-label={`Preview ${doc.original_name}`}
                    className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-cyan-300 cursor-pointer"
                  >
                    <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </li>
              )
            })}
          </ul>
        )}
        {hasMoreDocs && hasActiveConversation && !isLoadingDocs && (
          <div className="mt-2 px-1">
            <Button
              size="sm"
              variant="secondary"
              className="w-full"
              isLoading={isLoadingMoreDocs}
              onClick={onLoadMoreDocs}
            >
              {isLoadingMoreDocs ? 'Loading PDFs...' : 'Load more PDFs'}
            </Button>
          </div>
        )}
      </div>

      {isUpdatingScope && (
        <div className="flex items-center gap-1.5 border-t border-slate-800/80 bg-slate-950/80 px-4 py-1.5 text-[11px] text-cyan-300">
          <Spinner size="sm" />
          <span>Updating document scope...</span>
        </div>
      )}
    </div>
  )
}
