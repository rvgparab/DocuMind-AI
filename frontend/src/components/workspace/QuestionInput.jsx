import { SendHorizontal } from 'lucide-react'
import { Button } from '../ui/Button'

const MAX_QUESTION_CHARS = 4000

export function QuestionInput({
  value,
  onChange,
  onSubmit,
  disabled,
  isSubmitting,
  hasAttachedDocs,
  cooldownSeconds = 0,
}) {
  const isBlocked = disabled || isSubmitting || cooldownSeconds > 0

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      if (!isBlocked && value.trim()) {
        onSubmit(event)
      }
    }
  }

  return (
    <form
      onSubmit={onSubmit}
      className="border-t border-slate-800/80 bg-slate-950/65 px-4 py-3 backdrop-blur-sm sm:px-6"
    >
      <div className="mx-auto max-w-3xl space-y-2">
        <div className="flex items-end gap-2 rounded-2xl border border-slate-700/80 bg-slate-950/80 p-2 shadow-inner transition focus-within:border-cyan-400/70 focus-within:ring-2 focus-within:ring-cyan-400/20">
          <label htmlFor="workspace-question-input" className="sr-only">
            Ask a question about selected documents
          </label>
          <textarea
            id="workspace-question-input"
            rows={2}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={disabled || isSubmitting}
            maxLength={MAX_QUESTION_CHARS}
            placeholder={
              disabled
                ? 'Select or create a conversation to ask a question...'
                : hasAttachedDocs
                  ? 'Ask a question about your selected PDFs...'
                  : 'Attach a completed PDF or ask to check document scope...'
            }
            className="max-h-40 min-h-[56px] flex-1 resize-none bg-transparent px-2 py-1.5 text-sm leading-5 text-slate-100 placeholder:text-slate-500 focus:outline-none disabled:cursor-not-allowed"
          />
          <Button
            type="submit"
            size="sm"
            isLoading={isSubmitting}
            disabled={isBlocked || !value.trim()}
            aria-label="Send question"
          >
            <SendHorizontal className="h-4 w-4" aria-hidden="true" />
            <span className="hidden sm:inline">
              {cooldownSeconds > 0 ? `Wait ${cooldownSeconds}s` : 'Ask'}
            </span>
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
          <span>
            Enter to send · Shift+Enter for new line · Citations link to source pages.
          </span>
          <span>
            {value.length}/{MAX_QUESTION_CHARS}
          </span>
        </div>
      </div>
    </form>
  )
}
