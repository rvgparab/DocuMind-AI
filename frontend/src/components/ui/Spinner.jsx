import { Loader2 } from 'lucide-react'

export function Spinner({ size = 'md', className = '' }) {
  const sizeClasses = {
    sm: 'h-4 w-4',
    md: 'h-5 w-5',
    lg: 'h-7 w-7',
  }

  return (
    <Loader2
      className={`animate-spin text-cyan-400 ${sizeClasses[size] || sizeClasses.md} ${className}`}
      aria-hidden="true"
    />
  )
}
