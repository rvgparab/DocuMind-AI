import { FileUp, UploadCloud } from 'lucide-react'
import { useRef, useState } from 'react'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'

const MAX_CLIENT_FILE_SIZE_MB = 25

export function DocumentUploadCard({
  onUpload,
  isUploading,
  uploadProgress,
  uploadError,
  uploadSuccess,
  cooldownSeconds = 0,
}) {
  const fileInputRef = useRef(null)
  const [isDragActive, setIsDragActive] = useState(false)
  const [localValidationError, setLocalValidationError] = useState('')
  const isDisabled = isUploading || cooldownSeconds > 0

  function validateAndSubmit(file) {
    if (!file) {
      return
    }
    setLocalValidationError('')

    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setLocalValidationError('Only PDF files (.pdf) are supported.')
      return
    }

    if (file.size === 0) {
      setLocalValidationError('The selected PDF file is empty.')
      return
    }

    if (file.size > MAX_CLIENT_FILE_SIZE_MB * 1024 * 1024) {
      setLocalValidationError(`File exceeds the ${MAX_CLIENT_FILE_SIZE_MB} MB upload limit.`)
      return
    }

    onUpload(file)
  }

  function handleFileChange(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    validateAndSubmit(file)
  }

  function handleDrop(event) {
    event.preventDefault()
    setIsDragActive(false)
    if (isUploading) {
      return
    }
    const file = event.dataTransfer.files?.[0]
    validateAndSubmit(file)
  }

  const displayedError = localValidationError || uploadError

  return (
    <section className="glass-panel-elevated rounded-2xl p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-white">Upload PDF Document</h2>
          <p className="text-sm text-slate-400">
            Upload text-based PDFs up to {MAX_CLIENT_FILE_SIZE_MB} MB. Documents are extracted and
            indexed sequentially.
          </p>
        </div>

        <Button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          isLoading={isUploading}
          disabled={isDisabled}
          size="md"
        >
          <FileUp className="h-4 w-4" aria-hidden="true" />
          <span>
            {isUploading
              ? `Uploading (${uploadProgress}%)`
              : cooldownSeconds > 0
                ? `Wait ${cooldownSeconds}s...`
                : 'Upload PDF'}
          </span>
        </Button>
      </div>

      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,application/pdf"
        onChange={handleFileChange}
        className="hidden"
        aria-label="Choose PDF file to upload"
      />

      <div
        role="button"
        tabIndex={isDisabled ? -1 : 0}
        aria-disabled={isDisabled}
        aria-label="Upload PDF file by dropping here or browsing"
        onClick={() => !isDisabled && fileInputRef.current?.click()}
        onKeyDown={(e) => {
          if ((e.key === 'Enter' || e.key === ' ') && !isDisabled) {
            e.preventDefault()
            fileInputRef.current?.click()
          }
        }}
        onDragOver={(e) => {
          e.preventDefault()
          if (!isDisabled) {
            setIsDragActive(true)
          }
        }}
        onDragLeave={() => setIsDragActive(false)}
        onDrop={(e) => {
          if (isDisabled) {
            e.preventDefault()
            setIsDragActive(false)
            return
          }
          handleDrop(e)
        }}
        className={`mt-5 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-9 text-center transition-all duration-200 focus-visible:outline-2 focus-visible:outline-cyan-400 ${
          isDragActive
            ? 'border-cyan-400 bg-cyan-500/10 shadow-[0_0_32px_-10px_rgba(34,211,238,0.55)]'
            : 'border-slate-700/90 bg-slate-950/50 hover:border-indigo-400/70 hover:bg-slate-900/60'
        } ${isDisabled ? 'pointer-events-none opacity-75' : ''}`}
      >
        <div className="rounded-2xl border border-cyan-400/25 bg-gradient-to-br from-indigo-500/20 to-cyan-500/15 p-3.5 text-cyan-300 shadow-[0_0_24px_-8px_rgba(34,211,238,0.55)]">
          <UploadCloud className="h-6 w-6" aria-hidden="true" />
        </div>
        <p className="mt-3.5 text-sm font-medium text-slate-100">
          Drag and drop a PDF file here, or{' '}
          <span className="text-cyan-300 underline decoration-cyan-400/40 underline-offset-4">
            browse files
          </span>
        </p>
        <p className="mt-1.5 text-xs text-slate-400">
          Supported format: text-based <code className="text-slate-300">.pdf</code> (max{' '}
          {MAX_CLIENT_FILE_SIZE_MB} MB). Scanned PDFs require Phase 7 OCR.
        </p>

        {isUploading && (
          <div role="status" aria-live="polite" className="mt-5 w-full max-w-sm space-y-2">
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-gradient-to-r from-indigo-500 via-violet-500 to-cyan-400 transition-all duration-150"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
            <p className="text-xs font-medium text-cyan-300">
              Uploading PDF... {uploadProgress}%
            </p>
          </div>
        )}
      </div>

      {displayedError && (
        <Alert variant="error" className="mt-4">
          {displayedError}
        </Alert>
      )}

      {uploadSuccess && !displayedError && (
        <Alert variant="success" className="mt-4">
          {uploadSuccess}
        </Alert>
      )}
    </section>
  )
}
