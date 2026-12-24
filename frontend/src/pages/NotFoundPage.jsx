import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router-dom'
import { AmbientBackdrop } from '../components/ui/AmbientBackdrop'
import { Button } from '../components/ui/Button'

export function NotFoundPage() {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#050816] px-4 text-center text-slate-100">
      <AmbientBackdrop />
      <div className="glass-panel-elevated animate-fade-up relative z-10 max-w-md rounded-2xl p-8">
        <p className="text-sm font-semibold tracking-widest text-cyan-400">404</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
          Page not found
        </h1>
        <p className="mt-2 text-sm text-slate-400">
          The page you requested does not exist or has not been introduced in this phase yet.
        </p>
        <Link to="/" className="mt-6 inline-block">
          <Button variant="secondary">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Return Home</span>
          </Button>
        </Link>
      </div>
    </div>
  )
}
