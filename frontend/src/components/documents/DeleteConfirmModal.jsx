import { ConfirmModal } from '../ui/ConfirmModal'

export function DeleteConfirmModal({ document, isDeleting, onCancel, onConfirm }) {
  return (
    <ConfirmModal
      isOpen={Boolean(document)}
      title="Delete document?"
      description={
        document ? (
          <>
            Are you sure you want to permanently delete{' '}
            <span className="font-medium text-white">{document.original_name}</span>? Its stored PDF
            file, extracted pages, chunks, vector embeddings, and processing records will be removed.
          </>
        ) : null
      }
      confirmLabel="Delete Document"
      confirmingLabel="Deleting..."
      isProcessing={isDeleting}
      onCancel={onCancel}
      onConfirm={onConfirm}
    />
  )
}
