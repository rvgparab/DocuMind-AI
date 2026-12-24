import {
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  Cpu,
  FileSearch,
  Layers,
  Lock,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { lazy, Suspense, useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import documindLogo from '../assets/documind-logo.svg'
import { GrainOverlay } from '../components/motion/GrainOverlay'
import { AmbientBackdrop } from '../components/ui/AmbientBackdrop'
import { Button } from '../components/ui/Button'
import { useAuth } from '../hooks/useAuth'
import { useMotionPreference } from '../hooks/useMotionPreference'

const LazyLandingNeuralCanvas = lazy(() =>
  import('../components/motion/LandingNeuralCanvas').then((module) => ({
    default: module.LandingNeuralCanvas,
  })),
)

export function LandingPage() {
  const { isAuthenticated } = useAuth()
  const { canAnimate, canRenderWebGL } = useMotionPreference()
  const pageRef = useRef(null)

  useEffect(() => {
    if (!canAnimate || !pageRef.current) {
      return undefined
    }

    let cancelled = false
    let ctx = null

    async function initLandingChoreography() {
      try {
        const [{ default: gsap }, { ScrollTrigger }] = await Promise.all([
          import('gsap'),
          import('gsap/ScrollTrigger'),
        ])
        if (cancelled || !pageRef.current) {
          return
        }

        gsap.registerPlugin(ScrollTrigger)

        ctx = gsap.context(() => {
          const heroTargets = gsap.utils.toArray('[data-gsap-hero]')
          if (heroTargets.length > 0) {
            gsap.fromTo(
              heroTargets,
              { y: 14, opacity: 0.92 },
              {
                y: 0,
                opacity: 1,
                duration: 0.42,
                stagger: 0.055,
                ease: 'power3.out',
                clearProps: 'transform,opacity',
              },
            )
          }

          const showcaseTarget = pageRef.current.querySelector('[data-gsap-showcase]')
          if (showcaseTarget) {
            gsap.fromTo(
              showcaseTarget,
              { y: 18, opacity: 0.92 },
              {
                y: 0,
                opacity: 1,
                duration: 0.48,
                delay: 0.08,
                ease: 'power3.out',
                clearProps: 'transform,opacity',
              },
            )
          }

          const featureWrappers = gsap.utils.toArray('[data-gsap-feature]')
          if (featureWrappers.length > 0) {
            gsap.fromTo(
              featureWrappers,
              { y: 18, opacity: 0.9 },
              {
                y: 0,
                opacity: 1,
                duration: 0.42,
                stagger: 0.055,
                ease: 'power3.out',
                clearProps: 'transform,opacity',
                scrollTrigger: {
                  trigger: featureWrappers[0],
                  start: 'top 88%',
                  once: true,
                },
              },
            )
          }

          const stripTarget = pageRef.current.querySelector('[data-gsap-strip]')
          if (stripTarget) {
            gsap.fromTo(
              stripTarget,
              { y: 16, opacity: 0.9 },
              {
                y: 0,
                opacity: 1,
                duration: 0.42,
                ease: 'power3.out',
                clearProps: 'transform,opacity',
                scrollTrigger: {
                  trigger: stripTarget,
                  start: 'top 90%',
                  once: true,
                },
              },
            )
          }
        }, pageRef)
      } catch {
        // Keep page content legible if GSAP fails to initialize.
      }
    }

    initLandingChoreography()

    return () => {
      cancelled = true
      ctx?.revert()
    }
  }, [canAnimate])

  const cssFallbackBackdrop = (
    <>
      <AmbientBackdrop intense />
      <GrainOverlay opacity={0.032} />
    </>
  )

  return (
    <div ref={pageRef} className="relative min-h-screen overflow-hidden bg-[#050816] text-slate-100">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-xl focus:border focus:border-cyan-400 focus:bg-slate-950 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-cyan-200 focus:shadow-lg"
      >
        Skip to main content
      </a>
      {canRenderWebGL ? (
        <Suspense fallback={cssFallbackBackdrop}>
          <LazyLandingNeuralCanvas />
        </Suspense>
      ) : (
        cssFallbackBackdrop
      )}

      <header className="relative z-20 border-b border-slate-800/80 bg-slate-950/60 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="rounded-lg border border-indigo-400/30 bg-indigo-500/15 p-1 shadow-[0_0_20px_-6px_rgba(99,102,241,0.75)]">
              <img src={documindLogo} alt="DocuMind AI logo" className="h-7 w-7" />
            </div>
            <span className="text-base font-semibold tracking-tight text-white">
              DocuMind <span className="text-cyan-400">AI</span>
            </span>
          </Link>

          <div className="flex items-center gap-3">
            {isAuthenticated ? (
              <Link to="/dashboard">
                <Button size="sm">Open Dashboard</Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost" size="sm">
                    Sign In
                  </Button>
                </Link>
                <Link to="/register">
                  <Button size="sm">Get Started</Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="relative z-10 focus:outline-none">
        {/* Hero section */}
        <section className="mx-auto max-w-6xl px-4 pb-16 pt-14 sm:px-6 sm:pb-24 sm:pt-20">
          <div className="grid items-center gap-12 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <span
                data-gsap-hero=""
                className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3.5 py-1 text-xs font-medium text-cyan-300 shadow-[0_0_24px_-8px_rgba(34,211,238,0.6)]"
              >
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                Evidence-First AI Document Research
              </span>

              <h1
                data-gsap-hero=""
                className="text-gradient-electric mt-6 text-4xl font-semibold tracking-tight leading-[1.12] sm:text-5xl lg:text-[3.25rem]"
              >
                Understand complex PDFs with verifiable, page-level citations.
              </h1>

              <p
                data-gsap-hero=""
                className="mt-5 max-w-2xl text-base leading-relaxed text-slate-300 sm:text-lg"
              >
                DocuMind AI turns your private PDFs into an isolated semantic research workspace.
                Every generated answer is anchored to retrieved source passages and verified
                against canonical page records.
              </p>

              <div data-gsap-hero="" className="mt-8 flex flex-wrap items-center gap-3.5">
                <Link to={isAuthenticated ? '/workspace' : '/register'}>
                  <Button size="lg">
                    <span>{isAuthenticated ? 'Launch AI Workspace' : 'Start Researching'}</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </Link>
                {isAuthenticated ? (
                  <Link to="/dashboard">
                    <Button variant="secondary" size="lg">
                      Open Dashboard
                    </Button>
                  </Link>
                ) : (
                  <Link to="/login">
                    <Button variant="secondary" size="lg">
                      Sign In to Your Account
                    </Button>
                  </Link>
                )}
              </div>

              <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-slate-400">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                  Deterministic citation verification
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Lock className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
                  HttpOnly cookie &amp; CSRF protection
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Cpu className="h-3.5 w-3.5 text-violet-400" aria-hidden="true" />
                  Local-first SQLite + sqlite-vec
                </span>
              </div>
            </div>

            {/* 3D Dimensional Architecture Showcase Card */}
            <div data-gsap-showcase="" className="lg:col-span-5">
              <div className="glass-panel-elevated glass-card-3d relative rounded-2xl p-5 sm:p-6">
                <div className="flex items-center justify-between border-b border-slate-800/80 pb-3.5">
                  <div className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-full bg-cyan-400 shadow-[0_0_10px_rgba(34,211,238,0.85)]" />
                    <span className="text-xs font-semibold tracking-wide text-slate-200 uppercase">
                      Verification Pipeline
                    </span>
                  </div>
                  <span className="rounded-full border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
                    Evidence Grounded
                  </span>
                </div>

                <div className="mt-4 space-y-3">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                    <div className="flex items-center justify-between text-[11px] text-slate-400">
                      <span>1. Semantic Retrieval</span>
                      <span className="text-cyan-300">sqlite-vec · 384d</span>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-200">
                      Filters strictly by <code className="text-cyan-300">user_id</code> and{' '}
                      <code className="text-indigo-300">COMPLETED</code> document chunks.
                    </p>
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                    <div className="flex items-center justify-between text-[11px] text-slate-400">
                      <span>2. Grounded Synthesis</span>
                      <span className="text-violet-300">Strict JSON Contract</span>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-200">
                      Flags insufficient evidence instead of inventing unsupported claims.
                    </p>
                  </div>

                  <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/25 p-3.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-medium text-emerald-300">3. Citation Verification</span>
                      <span className="rounded-full border border-emerald-400/35 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                        VERIFIED
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-200">
                      Resolves canonical document title, exact page number, and quoted passage from
                      SQLite.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* 3D Glass Feature Cards */}
          <div className="mt-16 grid gap-6 sm:grid-cols-3">
            <div data-gsap-feature="">
              <div className="glass-panel glass-card-3d h-full rounded-2xl p-6">
                <div className="inline-flex rounded-xl border border-indigo-400/30 bg-indigo-500/15 p-2.5 text-indigo-300">
                  <FileSearch className="h-5 w-5" aria-hidden="true" />
                </div>
                <h2 className="mt-4 text-base font-semibold text-white">
                  Evidence-Grounded Answers
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">
                  Retrieve relevant passages across multiple documents and surface clear
                  insufficient-evidence notices whenever support is missing.
                </p>
              </div>
            </div>

            <div data-gsap-feature="">
              <div className="glass-panel glass-card-3d h-full rounded-2xl p-6">
                <div className="inline-flex rounded-xl border border-cyan-400/30 bg-cyan-500/15 p-2.5 text-cyan-300">
                  <BookOpenCheck className="h-5 w-5" aria-hidden="true" />
                </div>
                <h2 className="mt-4 text-base font-semibold text-white">
                  Page-Level Citations
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">
                  Jump straight to cited PDF pages and track{' '}
                  <code className="text-emerald-300">VERIFIED</code>,{' '}
                  <code className="text-amber-300">REVIEW_REQUIRED</code>, and deleted-source states.
                </p>
              </div>
            </div>

            <div data-gsap-feature="">
              <div className="glass-panel glass-card-3d h-full rounded-2xl p-6">
                <div className="inline-flex rounded-xl border border-violet-400/30 bg-violet-500/15 p-2.5 text-violet-300">
                  <ShieldCheck className="h-5 w-5" aria-hidden="true" />
                </div>
                <h2 className="mt-4 text-base font-semibold text-white">
                  Private &amp; Isolated Access
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">
                  Protected by HttpOnly session cookies, CSRF double-submit verification, and strict
                  per-user document ownership.
                </p>
              </div>
            </div>
          </div>

          {/* Lightweight Workflow Strip */}
          <div
            data-gsap-strip=""
            className="glass-panel mt-10 flex flex-wrap items-center justify-between gap-4 rounded-2xl px-6 py-5"
          >
            <div className="flex items-center gap-3">
              <div className="rounded-xl border border-cyan-400/25 bg-cyan-500/10 p-2 text-cyan-300">
                <Layers className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <p className="text-sm font-semibold text-white">
                  Built for local-first reliability on standard hardware
                </p>
                <p className="text-xs text-slate-400">
                  Sequential PDF extraction, persistent SQLite + sqlite-vec indexing, and FastEmbed
                  CPU inference.
                </p>
              </div>
            </div>
            <Link to={isAuthenticated ? '/documents' : '/register'}>
              <Button variant="secondary" size="sm">
                <span>{isAuthenticated ? 'Manage PDFs' : 'Create Free Account'}</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </Link>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-slate-800/80 bg-slate-950/60 py-6 text-center text-xs text-slate-400 backdrop-blur-sm">
        DocuMind AI &middot; Built for verifiable document research
      </footer>
    </div>
  )
}
