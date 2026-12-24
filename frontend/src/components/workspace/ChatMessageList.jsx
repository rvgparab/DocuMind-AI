import {
  BookOpenCheck,
  Bot,
  FileWarning,
  ShieldAlert,
  Sparkles,
  User as UserIcon,
} from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { Spinner } from '../ui/Spinner'

const STARTER_PROMPTS = [
  'Summarize the key findings across my selected documents.',
  'What metrics, dates, or milestones are reported?',
  'List any risks or limitations explicitly stated in the text.',
]

function formatTime(isoString) {
  if (!isoString) return ''
  return new Date(isoString).toLocaleTimeString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function ChatMessageList({
  activeConversation,
  messages,
  selectedMessageId,
  attachedDocsCount,
  isLoadingMessages,
  isLoadingOlderMessages = false,
  hasOlderMessages = false,
  isAsking,
  messagesError,
  onRetryMessages,
  onLoadOlderMessages,
  onSelectMessageCitations,
  onSelectStarterPrompt,
  onOpenCitationPdf,
}) {
  const bottomRef = useRef(null)
  const scrollContainerRef = useRef(null)

  useEffect(() => {
    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    bottomRef.current?.scrollIntoView({
      behavior: prefersReducedMotion ? 'auto' : 'smooth',
      block: 'end',
    })
  }, [messages.length, isAsking])

  if (!activeConversation) {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="glass-panel-elevated glass-card-3d max-w-md rounded-2xl p-8 text-center">
          <div className="mx-auto inline-flex rounded-2xl border border-cyan-400/30 bg-gradient-to-br from-indigo-500/20 to-cyan-500/15 p-3.5 text-cyan-300 shadow-[0_0_24px_-8px_rgba(34,211,238,0.65)]">
            <BookOpenCheck className="h-6 w-6" aria-hidden="true" />
          </div>
          <h3 className="mt-4 text-base font-semibold text-white">
            Welcome to the DocuMind AI Workspace
          </h3>
          <p className="mt-2 text-xs leading-relaxed text-slate-400">
            Create or select a conversation on the left, attach one or more completed PDFs, and ask
            questions backed by verified page-level citations.
          </p>
        </div>
      </div>
    )
  }

  if (isLoadingMessages) {
    return (
      <div role="status" aria-live="polite" className="flex flex-1 flex-col gap-4 p-6">
        <div className="ml-auto w-2/3">
          <div className="skeleton-shimmer h-16 rounded-2xl" />
        </div>
        <div className="w-4/5 space-y-2">
          <div className="skeleton-shimmer h-28 rounded-2xl" />
        </div>
        <div className="flex items-center justify-center gap-2 pt-2 text-xs text-slate-400">
          <Spinner size="sm" />
          <span>Loading conversation messages...</span>
        </div>
      </div>
    )
  }

  if (messagesError) {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <Alert variant="error" className="max-w-lg">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>{messagesError}</span>
            <Button size="sm" variant="secondary" onClick={onRetryMessages}>
              Try Again
            </Button>
          </div>
        </Alert>
      </div>
    )
  }

  return (
    <div ref={scrollContainerRef} className="min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6">
      {hasOlderMessages && messages.length > 0 && (
        <div className="mb-4 flex justify-center">
          <Button
            size="sm"
            variant="secondary"
            isLoading={isLoadingOlderMessages}
            onClick={onLoadOlderMessages}
          >
            {isLoadingOlderMessages ? 'Loading earlier messages...' : 'Load earlier messages'}
          </Button>
        </div>
      )}
      {messages.length === 0 ? (
        <div className="mx-auto max-w-xl py-8 text-center">
          <div className="mx-auto inline-flex rounded-2xl border border-cyan-400/30 bg-indigo-500/15 p-3.5 text-cyan-300 shadow-[0_0_24px_-8px_rgba(99,102,241,0.65)]">
            <Sparkles className="h-6 w-6" aria-hidden="true" />
          </div>
          <h3 className="mt-3.5 text-base font-semibold text-white">
            Ask grounded questions about your PDFs
          </h3>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
            {attachedDocsCount > 0
              ? `${attachedDocsCount} document(s) attached. Every answer checks retrieved passages and verifies citations.`
              : 'Attach at least one completed PDF in the Selected Documents panel to begin.'}
          </p>

          {attachedDocsCount > 0 && (
            <div className="mt-5 grid gap-2.5 text-left">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSelectStarterPrompt(prompt)}
                  className="glass-panel rounded-xl px-4 py-3 text-xs font-medium text-slate-200 transition-all hover:border-cyan-400/45 hover:bg-indigo-500/15 hover:text-cyan-100 cursor-pointer"
                >
                  {prompt}
                </button>
              ))}
            </div>
          )}
        </div>
      ) : (
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.map((msg) => {
            const isUser = msg.role === 'USER'
            const isSelected = msg.message_id === selectedMessageId
            const citations = msg.citations || []

            if (isUser) {
              return (
                <div key={msg.message_id} className="animate-fade-up flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-tr-xs border border-indigo-400/35 bg-gradient-to-br from-indigo-600/90 to-violet-600/85 px-4 py-3 text-sm text-white shadow-[0_12px_28px_-14px_rgba(99,102,241,0.85)]">
                    <div className="mb-1 flex items-center justify-end gap-1.5 text-[11px] text-indigo-100/90">
                      <span>You</span>
                      <span>·</span>
                      <span>{formatTime(msg.created_at)}</span>
                      <UserIcon className="h-3 w-3" aria-hidden="true" />
                    </div>
                    <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                  </div>
                </div>
              )
            }

            return (
              <div key={msg.message_id} className="animate-fade-up flex justify-start">
                <article
                  className={`glass-panel w-full max-w-[92%] rounded-2xl rounded-tl-xs p-4 transition-all ${
                    isSelected
                      ? 'border-cyan-400/50 ring-2 ring-cyan-400/20'
                      : 'hover:border-slate-700'
                  }`}
                >
                  <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2 text-[11px] text-slate-400">
                    <span className="flex items-center gap-1.5 font-semibold text-white">
                      <Bot className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
                      <span>DocuMind AI</span>
                      {msg.model_name && (
                        <span className="rounded-md border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[10px] font-normal text-slate-300">
                          {msg.model_name}
                        </span>
                      )}
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() => onSelectMessageCitations(msg.message_id)}
                        className={`rounded-md border px-2 py-0.5 text-[10px] font-medium transition-colors cursor-pointer ${
                          isSelected
                            ? 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200'
                            : 'border-slate-700 bg-slate-900/70 text-slate-300 hover:border-cyan-400/40 hover:text-cyan-200'
                        }`}
                      >
                        {isSelected ? 'Viewing sources' : `Inspect sources (${citations.length})`}
                      </button>
                      <span>{formatTime(msg.created_at)}</span>
                    </div>
                  </div>

                  {msg.insufficient_evidence && (
                    <div className="mb-3 flex items-start gap-2 rounded-xl border border-amber-400/35 bg-amber-500/12 px-3 py-2.5 text-xs text-amber-200">
                      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
                      <div>
                        <p className="font-semibold text-amber-100">Insufficient supporting evidence</p>
                        <p className="mt-0.5 text-[11px] text-amber-200/85">
                          The selected documents did not contain enough verifiable evidence to
                          support a grounded claim.
                        </p>
                      </div>
                    </div>
                  )}

                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
                    {msg.content}
                  </p>

                  {citations.length > 0 && (
                    <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-800/80 pt-2.5">
                      <span className="text-[11px] font-medium text-slate-400">Sources:</span>
                      {citations.map((cit, index) => {
                        const isDeleted =
                          cit.verification_status === 'SOURCE_DELETED' || !cit.source_available
                        const isReview = cit.verification_status === 'REVIEW_REQUIRED'

                        if (isDeleted) {
                          return (
                            <span
                              key={cit.citation_id}
                              title="Source document deleted"
                              className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-900/80 px-2.5 py-0.5 text-[11px] text-slate-400"
                            >
                              <FileWarning className="h-3 w-3 text-slate-500" aria-hidden="true" />
                              <span>
                                [{index + 1}] {cit.document_name} · Source deleted
                              </span>
                            </span>
                          )
                        }

                        return (
                          <button
                            key={cit.citation_id}
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              onSelectMessageCitations(msg.message_id)
                              onOpenCitationPdf(cit)
                            }}
                            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors cursor-pointer ${
                              isReview
                                ? 'border-amber-400/35 bg-amber-500/12 text-amber-300 hover:bg-amber-500/20'
                                : 'border-emerald-400/35 bg-emerald-500/12 text-emerald-300 hover:bg-emerald-500/20'
                            }`}
                          >
                            <span>
                              [{index + 1}] {cit.document_name} · p.{cit.page_number}
                            </span>
                          </button>
                        )
                      })}
                    </div>
                  )}
                </article>
              </div>
            )
          })}

          {isAsking && (
            <div role="status" aria-live="polite" className="flex justify-start">
              <div className="glass-panel flex items-center gap-2.5 rounded-2xl rounded-tl-xs border-cyan-400/30 px-4 py-3 text-xs text-cyan-200">
                <Spinner size="sm" />
                <span>Retrieving passages, generating grounded answer, and verifying citations...</span>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      )}
    </div>
  )
}
