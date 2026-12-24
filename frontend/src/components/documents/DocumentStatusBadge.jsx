import { AlertCircle, CheckCircle2, Clock, FileUp, Loader2 } from 'lucide-react'

const STATUS_META = {
  UPLOADED: {
    label: 'Uploaded',
    classes: 'border-slate-600/60 bg-slate-800/80 text-slate-300',
    icon: FileUp,
  },
  QUEUED: {
    label: 'Queued',
    classes: 'border-amber-400/35 bg-amber-500/12 text-amber-300',
    icon: Clock,
  },
  PROCESSING: {
    label: 'Processing',
    classes: 'border-cyan-400/40 bg-cyan-500/12 text-cyan-300 shadow-[0_0_16px_-6px_rgba(34,211,238,0.65)]',
    icon: Loader2,
    spin: true,
  },
  COMPLETED: {
    label: 'Completed',
    classes: 'border-emerald-400/35 bg-emerald-500/12 text-emerald-300',
    icon: CheckCircle2,
  },
  FAILED: {
    label: 'Failed',
    classes: 'border-rose-400/35 bg-rose-500/12 text-rose-300',
    icon: AlertCircle,
  },
}

export function DocumentStatusBadge({ status }) {
  const normalized = (status || 'UPLOADED').toUpperCase()
  const config = STATUS_META[normalized] || STATUS_META.UPLOADED
  const Icon = config.icon

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${config.classes}`}
    >
      <Icon
        className={`h-3.5 w-3.5 ${config.spin ? 'animate-spin' : ''}`}
        aria-hidden="true"
      />
      {config.label}
    </span>
  )
}
