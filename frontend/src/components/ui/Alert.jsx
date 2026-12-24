import { AlertCircle, CheckCircle2, Info } from 'lucide-react'

export function Alert({ variant = 'error', title = '', children, className = '' }) {
  const styles = {
    error: {
      container: 'border-rose-500/35 bg-rose-950/55 text-rose-200 backdrop-blur-sm',
      icon: <AlertCircle className="h-5 w-5 shrink-0 text-rose-400" aria-hidden="true" />,
    },
    success: {
      container: 'border-emerald-500/35 bg-emerald-950/50 text-emerald-200 backdrop-blur-sm',
      icon: <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-400" aria-hidden="true" />,
    },
    info: {
      container: 'border-cyan-500/35 bg-indigo-950/55 text-cyan-100 backdrop-blur-sm',
      icon: <Info className="h-5 w-5 shrink-0 text-cyan-400" aria-hidden="true" />,
    },
  }

  const active = styles[variant] || styles.info

  return (
    <div
      role={variant === 'error' ? 'alert' : 'status'}
      className={`flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${active.container} ${className}`}
    >
      {active.icon}
      <div className="min-w-0 flex-1 space-y-0.5">
        {title && <p className="font-semibold text-white">{title}</p>}
        <div>{children}</div>
      </div>
    </div>
  )
}
