import { CheckCircle2, Clock3, Loader2, XCircle } from 'lucide-react'

const STATUS_CONFIG = {
  COMPLETED: {
    label: 'Completed',
    className: 'border-emerald-400/35 bg-emerald-500/12 text-emerald-300',
    icon: CheckCircle2,
    spin: false,
  },
  GENERATING: {
    label: 'Generating',
    className: 'border-cyan-400/35 bg-cyan-500/15 text-cyan-200',
    icon: Loader2,
    spin: true,
  },
  QUEUED: {
    label: 'Queued',
    className: 'border-indigo-400/35 bg-indigo-500/15 text-indigo-200',
    icon: Clock3,
    spin: false,
  },
  FAILED: {
    label: 'Failed',
    className: 'border-rose-500/35 bg-rose-500/15 text-rose-300',
    icon: XCircle,
    spin: false,
  },
}

export function ReportStatusBadge({ status }) {
  const cfg = STATUS_CONFIG[status] || {
    label: status || 'Unknown',
    className: 'border-slate-700 bg-slate-800/70 text-slate-300',
    icon: Clock3,
    spin: false,
  }
  const Icon = cfg.icon

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${cfg.className}`}
    >
      <Icon
        className={`h-3 w-3 shrink-0 ${cfg.spin ? 'motion-safe:animate-spin' : ''}`}
        aria-hidden="true"
      />
      <span>{cfg.label}</span>
    </span>
  )
}
