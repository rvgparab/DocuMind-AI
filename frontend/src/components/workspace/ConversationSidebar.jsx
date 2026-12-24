import {
  AlertTriangle,
  Check,
  MessageSquarePlus,
  MessageSquareText,
  Pencil,
  Trash2,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { Button } from '../ui/Button'

function formatRelativeDate(isoString) {
  if (!isoString) return ''
  return new Date(isoString).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
  })
}

export function ConversationSidebar({
  conversations,
  activeConversationId,
  isLoading,
  isLoadingMore = false,
  hasMoreConversations = false,
  error,
  onSelectConversation,
  onCreateConversation,
  onRenameConversation,
  onDeleteConversation,
  onLoadMoreConversations,
  onRetry,
  isCreating,
  isMutating,
}) {
  const [showNewForm, setShowNewForm] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [editingId, setEditingId] = useState(null)
  const [editingTitle, setEditingTitle] = useState('')
  const [confirmDeleteId, setConfirmDeleteId] = useState(null)

  async function handleCreateSubmit(event) {
    event.preventDefault()
    const trimmed = newTitle.trim()
    if (!trimmed) return
    const created = await onCreateConversation(trimmed)
    if (created) {
      setNewTitle('')
      setShowNewForm(false)
    }
  }

  async function handleRenameSubmit(event, conversationId) {
    event.preventDefault()
    const trimmed = editingTitle.trim()
    if (!trimmed) return
    const updated = await onRenameConversation(conversationId, trimmed)
    if (updated) {
      setEditingId(null)
      setEditingTitle('')
    }
  }

  return (
    <div className="flex h-full flex-col bg-slate-950/45">
      <div className="flex items-center justify-between border-b border-slate-800/80 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-white">Conversations</h2>
          <p className="text-[11px] text-slate-400">Grounded research threads</p>
        </div>
        <Button
          size="sm"
          variant="primary"
          onClick={() => {
            setShowNewForm((prev) => !prev)
            setEditingId(null)
          }}
          disabled={isCreating}
          aria-label="New conversation"
        >
          <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
          <span>New</span>
        </Button>
      </div>

      {showNewForm && (
        <form
          onSubmit={handleCreateSubmit}
          className="space-y-2 border-b border-slate-800/80 bg-indigo-950/35 p-3"
        >
          <label htmlFor="new-conversation-title" className="block text-xs font-medium text-slate-200">
            Conversation title
          </label>
          <input
            id="new-conversation-title"
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            maxLength={255}
            placeholder="e.g., Q4 Revenue Review"
            autoFocus
            className="w-full rounded-xl border border-slate-700 bg-slate-950/85 px-2.5 py-1.5 text-sm text-white placeholder:text-slate-500 focus:border-cyan-400/80 focus:outline-none"
          />
          <div className="flex items-center justify-end gap-2">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setShowNewForm(false)
                setNewTitle('')
              }}
              disabled={isCreating}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              size="sm"
              isLoading={isCreating}
              disabled={!newTitle.trim() || isCreating}
            >
              Create
            </Button>
          </div>
        </form>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {isLoading ? (
          <div className="space-y-2 p-2">
            {[1, 2, 3].map((idx) => (
              <div key={idx} className="skeleton-shimmer h-12 rounded-xl" />
            ))}
          </div>
        ) : error ? (
          <div className="space-y-2 rounded-xl border border-rose-500/35 bg-rose-950/45 p-3 text-xs text-rose-200">
            <p className="flex items-center gap-1.5 font-medium">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-400" aria-hidden="true" />
              <span>{error}</span>
            </p>
            <Button size="sm" variant="secondary" onClick={onRetry}>
              Retry
            </Button>
          </div>
        ) : conversations.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/50 p-5 text-center">
            <MessageSquareText className="mx-auto h-6 w-6 text-slate-600" aria-hidden="true" />
            <p className="mt-2 text-xs font-semibold text-slate-200">No conversations yet</p>
            <p className="mt-1 text-[11px] text-slate-400">
              Start a new conversation and attach completed PDFs to ask cited questions.
            </p>
          </div>
        ) : (
          <ul className="space-y-1.5">
            {conversations.map((conv) => {
              const isActive = conv.id === activeConversationId
              const isEditing = editingId === conv.id
              const isConfirmingDelete = confirmDeleteId === conv.id

              return (
                <li
                  key={conv.id}
                  className={`group rounded-xl border transition-all duration-150 ${
                    isActive
                      ? 'border-cyan-400/35 bg-gradient-to-r from-indigo-500/20 to-cyan-500/10 shadow-[0_0_20px_-10px_rgba(34,211,238,0.65)]'
                      : 'border-transparent hover:border-slate-800 hover:bg-slate-900/60'
                  }`}
                >
                  {isEditing ? (
                    <form
                      onSubmit={(e) => handleRenameSubmit(e, conv.id)}
                      className="flex items-center gap-1 p-2"
                    >
                      <input
                        type="text"
                        value={editingTitle}
                        onChange={(e) => setEditingTitle(e.target.value)}
                        maxLength={255}
                        aria-label="Edit conversation title"
                        autoFocus
                        className="min-w-0 flex-1 rounded-lg border border-cyan-400/50 bg-slate-950 px-2 py-1 text-xs text-white focus:outline-none"
                      />
                      <button
                        type="submit"
                        disabled={!editingTitle.trim() || isMutating}
                        aria-label="Save conversation title"
                        className="rounded p-1 text-emerald-400 hover:bg-emerald-500/15 disabled:opacity-50 cursor-pointer"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        aria-label="Cancel rename"
                        className="rounded p-1 text-slate-400 hover:bg-slate-800 cursor-pointer"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </form>
                  ) : isConfirmingDelete ? (
                    <div className="space-y-2 p-2.5">
                      <p className="text-xs font-medium text-rose-300">
                        Delete &ldquo;{conv.title}&rdquo;?
                      </p>
                      <div className="flex items-center justify-end gap-1.5">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setConfirmDeleteId(null)}
                          disabled={isMutating}
                        >
                          Cancel
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          isLoading={isMutating}
                          onClick={async () => {
                            await onDeleteConversation(conv.id)
                            setConfirmDeleteId(null)
                          }}
                        >
                          Delete
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-start justify-between gap-2 p-2.5">
                      <button
                        type="button"
                        onClick={() => onSelectConversation(conv.id)}
                        className="min-w-0 flex-1 text-left cursor-pointer"
                      >
                        <p
                          className={`truncate text-xs font-semibold ${
                            isActive ? 'text-cyan-100' : 'text-slate-200'
                          }`}
                        >
                          {conv.title}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          {conv.document_ids?.length || 0} doc(s) ·{' '}
                          {formatRelativeDate(conv.updated_at)}
                        </p>
                      </button>

                      <div className="flex shrink-0 items-center gap-0.5 opacity-80 transition-opacity group-hover:opacity-100">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(conv.id)
                            setEditingTitle(conv.title)
                            setConfirmDeleteId(null)
                          }}
                          aria-label={`Rename ${conv.title}`}
                          className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-cyan-300 cursor-pointer"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setConfirmDeleteId(conv.id)
                            setEditingId(null)
                          }}
                          aria-label={`Delete ${conv.title}`}
                          className="rounded p-1 text-slate-400 hover:bg-rose-950/60 hover:text-rose-400 cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        )}
        {hasMoreConversations && !isLoading && !error && (
          <div className="mt-2 px-1">
            <Button
              size="sm"
              variant="secondary"
              className="w-full"
              isLoading={isLoadingMore}
              onClick={onLoadMoreConversations}
            >
              {isLoadingMore ? 'Loading more...' : 'Load more conversations'}
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
