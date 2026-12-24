import { AlertTriangle } from 'lucide-react'
import { useRef } from 'react'
import { useDialogA11y } from '../../hooks/useDialogA11y'
import { Button } from './Button'

export function ConfirmModal({
  isOpen,
  title,
  description,
  confirmLabel = 'Delete',
  confirmingLabel = 'Deleting...',
  cancelLabel = 'Cancel',
  variant = 'danger',
  isProcessing = false,
  onCancel,
  onConfirm,
}) {
  const dialogRef = useRef(null)

  useDialogA11y({
    isOpen,
    containerRef: dialogRef,
    onClose: onCancel,
    disabled: isProcessing,
  })

  if (!isOpen) {
    return null
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isProcessing) {
          onCancel()
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="glass-panel-elevated animate-fade-up w-full max-w-md rounded-2xl p-6 focus:outline-none"
      >
        <div className="flex items-start gap-3">
          <div className="rounded-xl border border-rose-500/35 bg-rose-500/15 p-2 text-rose-400">
            <AlertTriangle className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0 flex-1">
            <h3 id="confirm-modal-title" className="text-base font-semibold text-white">
              {title}
            </h3>
            <div className="mt-1.5 text-sm leading-relaxed text-slate-300">{description}</div>
          </div>
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <Button variant="secondary" onClick={onCancel} disabled={isProcessing}>
            {cancelLabel}
          </Button>
          <Button variant={variant} onClick={onConfirm} isLoading={isProcessing}>
            {isProcessing ? confirmingLabel : confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}
