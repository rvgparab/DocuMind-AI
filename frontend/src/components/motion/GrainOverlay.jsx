import { useId } from 'react'
import { useMotionPreference } from '../../hooks/useMotionPreference'

/**
 * Lightweight static SVG fractal-noise film grain overlay.
 * Uses zero image assets, zero continuous animation, and pointer-events: none.
 */
export function GrainOverlay({ opacity = 0.035, className = '' }) {
  const rawId = useId()
  const filterId = `documind-grain-${rawId.replace(/:/g, '')}`
  const { prefersReducedMotion } = useMotionPreference()

  const clampedOpacity = Math.min(Math.max(Number(opacity) || 0, 0), 0.08)
  const effectiveOpacity = prefersReducedMotion ? Math.min(clampedOpacity, 0.02) : clampedOpacity

  if (effectiveOpacity <= 0) {
    return null
  }

  return (
    <div
      aria-hidden="true"
      data-testid="grain-overlay"
      className={`pointer-events-none fixed inset-0 z-[1] overflow-hidden select-none ${className}`}
      style={{ opacity: effectiveOpacity }}
    >
      <svg className="h-full w-full" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
        <filter id={filterId}>
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.8"
            numOctaves="2"
            stitchTiles="stitch"
          />
        </filter>
        <rect width="100%" height="100%" filter={`url(#${filterId})`} />
      </svg>
    </div>
  )
}
