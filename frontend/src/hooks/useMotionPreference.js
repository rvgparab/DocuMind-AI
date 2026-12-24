import { useEffect, useState } from 'react'

const MOBILE_MAX_WIDTH = 767

const INITIAL_MOTION_PREFERENCE = {
  prefersReducedMotion: false,
  isMobile: false,
  isCoarsePointer: false,
  webglSupported: false,
  isReady: false,
}

function safeMatchMedia(query) {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return null
  }
  try {
    return window.matchMedia(query)
  } catch {
    return null
  }
}

function subscribeMediaQuery(mediaQueryList, listener) {
  if (!mediaQueryList) {
    return () => {}
  }
  if (typeof mediaQueryList.addEventListener === 'function') {
    mediaQueryList.addEventListener('change', listener)
    return () => mediaQueryList.removeEventListener('change', listener)
  }
  if (typeof mediaQueryList.addListener === 'function') {
    mediaQueryList.addListener(listener)
    return () => mediaQueryList.removeListener(listener)
  }
  return () => {}
}

/**
 * Safely probes whether the current browser environment supports WebGL without
 * leaving an active WebGL probe context allocated.
 */
export function detectWebGLSupport() {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return false
  }
  if (typeof document.createElement !== 'function') {
    return false
  }

  try {
    const canvas = document.createElement('canvas')
    if (!canvas || typeof canvas.getContext !== 'function') {
      return false
    }

    const contextAttributes = {
      alpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'default',
    }

    const gl =
      canvas.getContext('webgl2', contextAttributes) ||
      canvas.getContext('webgl', contextAttributes) ||
      canvas.getContext('experimental-webgl', contextAttributes)

    if (!gl) {
      return false
    }

    try {
      const loseContextExt = gl.getExtension?.('WEBGL_lose_context')
      loseContextExt?.loseContext?.()
    } catch {
      // Ignore cleanup errors on mocked or minimal WebGL implementations.
    }

    return true
  } catch {
    return false
  }
}

/**
 * React hook for motion accessibility, mobile/coarse-pointer tiering, and
 * WebGL capability detection. Avoids touching browser-only APIs before mount.
 */
export function useMotionPreference() {
  const [preference, setPreference] = useState(INITIAL_MOTION_PREFERENCE)

  useEffect(() => {
    if (typeof window === 'undefined') {
      return undefined
    }

    const reducedMotionQuery = safeMatchMedia('(prefers-reduced-motion: reduce)')
    const coarsePointerQuery = safeMatchMedia('(pointer: coarse)')
    const mobileViewportQuery = safeMatchMedia(`(max-width: ${MOBILE_MAX_WIDTH}px)`)
    const webglSupported = detectWebGLSupport()

    function readSnapshot() {
      const viewportMobile =
        typeof window.innerWidth === 'number' ? window.innerWidth <= MOBILE_MAX_WIDTH : false

      return {
        prefersReducedMotion: Boolean(reducedMotionQuery?.matches),
        isMobile: Boolean(mobileViewportQuery?.matches || viewportMobile),
        isCoarsePointer: Boolean(coarsePointerQuery?.matches),
        webglSupported,
        isReady: true,
      }
    }

    const syncPreference = () => {
      setPreference(readSnapshot())
    }

    syncPreference()

    const unsubscribeReduced = subscribeMediaQuery(reducedMotionQuery, syncPreference)
    const unsubscribeCoarse = subscribeMediaQuery(coarsePointerQuery, syncPreference)
    const unsubscribeMobile = subscribeMediaQuery(mobileViewportQuery, syncPreference)

    window.addEventListener('resize', syncPreference)

    return () => {
      unsubscribeReduced()
      unsubscribeCoarse()
      unsubscribeMobile()
      window.removeEventListener('resize', syncPreference)
    }
  }, [])

  const isLowSpecMobile = preference.isMobile || preference.isCoarsePointer
  const canAnimate = preference.isReady && !preference.prefersReducedMotion
  const canRenderWebGL = canAnimate && preference.webglSupported

  return {
    ...preference,
    isLowSpecMobile,
    canAnimate,
    canRenderWebGL,
  }
}
