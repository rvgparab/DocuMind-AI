import { Spinner } from './Spinner'

export function Button({
  children,
  type = 'button',
  variant = 'primary',
  size = 'md',
  isLoading = false,
  disabled = false,
  className = '',
  ...props
}) {
  const baseStyles =
    'inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400 disabled:cursor-not-allowed disabled:opacity-55 cursor-pointer'

  const variantStyles = {
    primary: 'btn-glow text-white',
    secondary:
      'border border-slate-700/80 bg-slate-900/75 text-slate-100 shadow-xs backdrop-blur hover:border-cyan-400/50 hover:bg-slate-800/90 hover:text-white active:scale-[0.985]',
    ghost:
      'text-slate-300 hover:bg-slate-800/75 hover:text-white active:scale-[0.985]',
    danger:
      'border border-rose-500/40 bg-rose-600/90 text-white shadow-xs hover:bg-rose-500 active:scale-[0.985]',
  }

  const sizeStyles = {
    sm: 'min-h-[36px] sm:min-h-0 px-3 py-2 sm:py-1.5 text-sm',
    md: 'px-4 py-2.5 text-sm',
    lg: 'px-5 py-3 text-base',
  }

  return (
    <button
      type={type}
      disabled={disabled || isLoading}
      className={`${baseStyles} ${variantStyles[variant] || variantStyles.primary} ${sizeStyles[size] || sizeStyles.md} ${className}`}
      {...props}
    >
      {isLoading && <Spinner size="sm" className="text-current" />}
      {children}
    </button>
  )
}
