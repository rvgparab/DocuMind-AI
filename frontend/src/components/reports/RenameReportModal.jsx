import { Pencil, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { useDialogA11y } from '../../hooks/useDialogA11y'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { Input } from '../ui/Input'

function RenameReportDialog({ report, isSaving, error, onClose, onSubmit }) {
  const [title, setTitle] = useState(report.title || '')
  const [validationError, setValidationError] = useState('')
  const dialogRef = useRef(null)

  useDialogA11y({
    isOpen: true,
    containerRef: dialogRef,
    onClose,
    disabled: isSaving,
  })

  function handleSubmit(event) {
    event.preventDefault()
    const cleaned = title.trim()
    if (!cleaned) {
      setValidationError('Report title must not be empty.')
      return
    }
    if (cleaned.length > 255) {
      setValidationError('Report title must not exceed 255 characters.')
      return
    }
    setValidationError('')
    onSubmit(cleaned)
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="rename-report-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSaving) {
          onClose()
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="glass-panel-elevated animate-fade-up w-full max-w-md rounded-2xl p-6 focus:outline-none"
      >
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="rounded-xl border border-indigo-400/30 bg-indigo-500/15 p-2 text-indigo-300">
              <Pencil className="h-4 w-4" aria-hidden="true" />
            </div>
            <h3 id="rename-report-modal-title" className="text-base font-semibold text-white">
              Rename Report
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            aria-label="Close rename dialog"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          {(validationError || error) && <Alert variant="error">{validationError || error}</Alert>}

          <Input
            id="rename-report-title-input"
            label="Report Title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={255}
            required
          />

          <div className="flex justify-end gap-2.5">
            <Button variant="secondary" onClick={onClose} disabled={isSaving}>
              Cancel
            </Button>
            <Button type="submit" isLoading={isSaving}>
              Save Title
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function RenameReportModal({
  report,
  isSaving = false,
  error = '',
  onClose,
  onSubmit,
}) {
  if (!report) {
    return null
  }
  return (
    <RenameReportDialog
      key={report.id}
      report={report}
      isSaving={isSaving}
      error={error}
      onClose={onClose}
      onSubmit={onSubmit}
    />
  )
}
