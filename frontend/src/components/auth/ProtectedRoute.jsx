import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { Spinner } from '../ui/Spinner'

export function ProtectedRoute({ children }) {
  const { isAuthenticated, isInitializing, sessionExpiredMessage } = useAuth()
  const location = useLocation()

  if (isInitializing) {
    return (
      <div
        role="status"
        className="flex min-h-screen flex-col items-center justify-center gap-3 bg-[#050816] text-slate-300"
      >
        <Spinner size="lg" />
        <p className="text-sm font-medium">Checking your session...</p>
      </div>
    )
  }

  if (!isAuthenticated) {
    return (
      <Navigate
        to="/login"
        replace
        state={{
          from: location,
          ...(sessionExpiredMessage ? { sessionExpiredMessage } : {}),
        }}
      />
    )
  }

  return children
}
