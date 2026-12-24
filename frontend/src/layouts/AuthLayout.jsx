import { BookOpenCheck, Lock, ShieldCheck, Sparkles } from 'lucide-react'
import { lazy, Suspense, useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import documindLogo from '../assets/documind-logo.svg'
import { GrainOverlay } from '../components/motion/GrainOverlay'
import { AmbientBackdrop } from '../components/ui/AmbientBackdrop'
import { IntelligenceOrb } from '../components/ui/IntelligenceOrb'
import { useMotionPreference } from '../hooks/useMotionPreference'

const LazyAuthOrbCanvas = lazy(() =>
  import('../components/motion/AuthOrbCanvas').then((module) => ({
    default: module.AuthOrbCanvas,
  })),
)

export function AuthLayout({ title, subtitle, children }) {
  const { canRenderWebGL } = useMotionPreference()
  const rightPaneRef = useRef(null)
  const rafRef = useRef(null)

  useEffect(() => {
    return () => {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current)
      }
    }
  }, [])

  function handlePointerMove(event) {
    if (
      typeof window === 'undefined' ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
      !window.matchMedia('(pointer: fine)').matches
    ) {
      return
    }
    const container = rightPaneRef.current
    if (!container) return

    const rect = container.getBoundingClientRect()
    const relX = (event.clientX - rect.left) / rect.width - 0.5
    const relY = (event.clientY - rect.top) / rect.height - 0.5

    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current)
    }
    rafRef.current = requestAnimationFrame(() => {
      container.style.setProperty('--orb-x', `${(relX * -18).toFixed(1)}px`)
      container.style.setProperty('--orb-y', `${(relY * -18).toFixed(1)}px`)
    })
  }

  function handlePointerLeave() {
    const container = rightPaneRef.current
    if (!container) return
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current)
    }
    container.style.setProperty('--orb-x', '0px')
    container.style.setProperty('--orb-y', '0px')
  }

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#050816] text-slate-100 lg:grid lg:grid-cols-12">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-xl focus:border focus:border-cyan-400 focus:bg-slate-950 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-cyan-200 focus:shadow-lg"
      >
        Skip to main content
      </a>
      <AmbientBackdrop intense />
      <GrainOverlay opacity={0.025} />

      {/* Left branding panel on desktop */}
      <aside className="relative z-10 hidden flex-col justify-between border-r border-slate-800/80 bg-slate-950/60 px-10 py-10 backdrop-blur-md lg:col-span-5 lg:flex">
        <div>
          <Link to="/" className="group inline-flex items-center gap-3 focus:outline-none">
            <div className="relative rounded-xl border border-cyan-400/35 bg-gradient-to-br from-indigo-500/25 via-violet-500/15 to-cyan-500/20 p-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.2),0_0_28px_-6px_rgba(34,211,238,0.65)] transition-transform duration-200 group-hover:scale-105">
              <img src={documindLogo} alt="DocuMind AI logo" className="h-8 w-8" />
            </div>
            <div className="flex items-center gap-2">
              <span className="text-lg font-semibold tracking-tight text-white">
                DocuMind
              </span>
              <span className="rounded-md border border-cyan-400/35 bg-cyan-500/15 px-1.5 py-0.5 text-xs font-semibold tracking-wider text-cyan-300">
                AI
              </span>
            </div>
          </Link>

          <div className="mt-14 space-y-5">
            <span className="animate-fade-up inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-300 shadow-[0_0_20px_-8px_rgba(34,211,238,0.5)]">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Evidence-First Document Intelligence
            </span>
            <h1
              className="text-gradient-electric animate-fade-up text-3xl font-semibold tracking-tight leading-tight"
              style={{ animationDelay: '60ms' }}
            >
              Research with verifiable answers, not guesswork.
            </h1>
            <p
              className="animate-fade-up text-sm leading-relaxed text-slate-400"
              style={{ animationDelay: '120ms' }}
            >
              DocuMind AI organizes your private PDFs into an isolated research workspace backed
              by page-level citations and strict ownership controls.
            </p>
          </div>

          <ul className="mt-10 space-y-3.5">
            <li
              className="glass-panel glass-card-3d animate-fade-up flex items-start gap-3 rounded-xl p-3.5"
              style={{ animationDelay: '160ms' }}
            >
              <div className="rounded-lg border border-indigo-400/25 bg-indigo-500/15 p-2 text-indigo-300">
                <BookOpenCheck className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <p className="text-sm font-medium text-white">Page-level citations</p>
                <p className="text-xs text-slate-400">
                  Trace every claim directly back to its source document and page.
                </p>
              </div>
            </li>
            <li
              className="glass-panel glass-card-3d animate-fade-up flex items-start gap-3 rounded-xl p-3.5"
              style={{ animationDelay: '220ms' }}
            >
              <div className="rounded-lg border border-cyan-400/25 bg-cyan-500/15 p-2 text-cyan-300">
                <Lock className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <p className="text-sm font-medium text-white">Private by design</p>
                <p className="text-xs text-slate-400">
                  Strict per-user ownership and local-first architecture.
                </p>
              </div>
            </li>
            <li
              className="glass-panel glass-card-3d animate-fade-up flex items-start gap-3 rounded-xl p-3.5"
              style={{ animationDelay: '280ms' }}
            >
              <div className="rounded-lg border border-violet-400/25 bg-violet-500/15 p-2 text-violet-300">
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <p className="text-sm font-medium text-white">HttpOnly cookie sessions</p>
                <p className="text-xs text-slate-400">
                  Protected with server-side session revocation and CSRF verification.
                </p>
              </div>
            </li>
          </ul>
        </div>

        <p className="text-xs text-slate-400">
          DocuMind AI &middot; Verifiable Document Research Workspace
        </p>
      </aside>

      {/* Right form panel with decorative 3D Intelligence Orb */}
      <main
        id="main-content"
        tabIndex={-1}
        ref={rightPaneRef}
        onPointerMove={handlePointerMove}
        onPointerLeave={handlePointerLeave}
        className="relative z-10 flex min-h-screen flex-col justify-center overflow-hidden px-4 py-10 focus:outline-none sm:px-6 lg:col-span-7 lg:px-12"
      >
        {canRenderWebGL ? (
          <Suspense fallback={<IntelligenceOrb />}>
            <LazyAuthOrbCanvas />
          </Suspense>
        ) : (
          <IntelligenceOrb />
        )}

        <div className="animate-fade-up relative z-10 mx-auto w-full max-w-md">
          <div className="mb-8 flex items-center justify-between lg:hidden">
            <Link to="/" className="inline-flex items-center gap-2.5">
              <div className="rounded-lg border border-cyan-400/35 bg-indigo-500/20 p-1.5 shadow-[0_0_18px_-6px_rgba(34,211,238,0.65)]">
                <img src={documindLogo} alt="DocuMind AI logo" className="h-6 w-6" />
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-base font-semibold tracking-tight text-white">
                  DocuMind
                </span>
                <span className="rounded border border-cyan-400/35 bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300">
                  AI
                </span>
              </div>
            </Link>
            <Link
              to="/"
              className="text-xs font-medium text-slate-400 hover:text-cyan-300"
            >
              Back to home
            </Link>
          </div>

          <div className="glass-card-auth rounded-2xl p-6 sm:p-8">
            <div className="mb-6 space-y-1.5">
              <h2 className="text-2xl font-semibold tracking-tight text-white">{title}</h2>
              <p className="text-sm text-slate-400">{subtitle}</p>
            </div>
            {children}
          </div>
        </div>
      </main>
    </div>
  )
}
