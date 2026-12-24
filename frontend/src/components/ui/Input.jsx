import { Eye, EyeOff } from 'lucide-react'
import { useState } from 'react'

export function Input({
  id,
  label,
  type = 'text',
  error = '',
  hint = '',
  className = '',
  ...props
}) {
  const [showPassword, setShowPassword] = useState(false)
  const isPasswordField = type === 'password'
  const inputType = isPasswordField && showPassword ? 'text' : type

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-sm font-medium text-slate-200">
          {label}
        </label>
      )}
      <div className="relative">
        <input
          id={id}
          type={inputType}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
          className={`block w-full rounded-xl border bg-slate-950/75 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 shadow-inner transition-all duration-200 focus:bg-slate-950/90 focus:outline-none focus:ring-2 ${
            error
              ? 'border-rose-500/70 focus:border-rose-400 focus:ring-rose-500/25'
              : 'border-slate-700/80 hover:border-slate-600 focus:border-cyan-400/85 focus:ring-cyan-400/25 focus:shadow-[0_0_20px_-8px_rgba(34,211,238,0.5)]'
          } ${isPasswordField ? 'pr-10' : ''} ${className}`}
          {...props}
        />
        {isPasswordField && (
          <button
            type="button"
            onClick={() => setShowPassword((prev) => !prev)}
            aria-label={showPassword ? 'Hide password' : 'Show password'}
            className="absolute inset-y-0 right-0 flex min-w-[40px] items-center justify-center px-2.5 text-slate-400 hover:text-cyan-300 focus:outline-none focus-visible:text-cyan-300 cursor-pointer"
          >
            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        )}
      </div>
      {error ? (
        <p id={`${id}-error`} className="text-xs font-medium text-rose-400" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-xs text-slate-400">
          {hint}
        </p>
      ) : null}
    </div>
  )
}
