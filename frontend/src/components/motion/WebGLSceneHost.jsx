import { useEffect, useRef, useState } from 'react'
import { useMotionPreference } from '../../hooks/useMotionPreference'

const TEXTURE_KEYS = [
  'map',
  'alphaMap',
  'aoMap',
  'bumpMap',
  'displacementMap',
  'emissiveMap',
  'envMap',
  'lightMap',
  'metalnessMap',
  'normalMap',
  'roughnessMap',
  'specularMap',
]

function disposeMaterialResources(material) {
  if (!material) {
    return
  }

  if (Array.isArray(material)) {
    for (const item of material) {
      disposeMaterialResources(item)
    }
    return
  }

  for (const key of TEXTURE_KEYS) {
    material[key]?.dispose?.()
  }

  if (material.uniforms && typeof material.uniforms === 'object') {
    for (const uniform of Object.values(material.uniforms)) {
      const value = uniform?.value
      if (value && typeof value.dispose === 'function') {
        value.dispose()
      }
    }
  }

  material.dispose?.()
}

function disposeSceneGraph(scene) {
  if (!scene || typeof scene.traverse !== 'function') {
    return
  }

  scene.traverse((node) => {
    node.geometry?.dispose?.()
    if (node.material) {
      disposeMaterialResources(node.material)
    }
  })
}

async function createDefaultThreeRenderer({ antialias, alpha, powerPreference }) {
  const three = await import('three')
  const renderer = new three.WebGLRenderer({
    antialias,
    alpha,
    powerPreference,
    stencil: false,
    depth: false,
  })
  return { renderer, three }
}

/**
 * Reusable single-renderer WebGL lifecycle host.
 * Enforces <= 1.5 DPR, tab/viewport pause, context-loss CSS fallback,
 * StrictMode-safe cancellation, and full Three.js resource disposal.
 */
export function WebGLSceneHost({
  setupScene,
  fallback = null,
  createRenderer,
  className = '',
  antialias = false,
  alpha = true,
  powerPreference = 'default',
  maxDpr = 1.5,
  onReady,
  onFallback,
}) {
  const hostRef = useRef(null)
  const canvasContainerRef = useRef(null)
  const setupSceneRef = useRef(setupScene)
  const createRendererRef = useRef(createRenderer)
  const onReadyRef = useRef(onReady)
  const onFallbackRef = useRef(onFallback)

  useEffect(() => {
    setupSceneRef.current = setupScene
    createRendererRef.current = createRenderer
    onReadyRef.current = onReady
    onFallbackRef.current = onFallback
  })

  const { isReady, canRenderWebGL, isMobile, isCoarsePointer, isLowSpecMobile } =
    useMotionPreference()

  const [webglFailed, setWebglFailed] = useState(false)
  const [isContextLost, setIsContextLost] = useState(false)
  const [sceneActive, setSceneActive] = useState(false)

  useEffect(() => {
    if (!isReady || !canRenderWebGL) {
      return undefined
    }

    const hostElement = hostRef.current
    const containerElement = canvasContainerRef.current
    if (!hostElement || !containerElement || typeof setupSceneRef.current !== 'function') {
      return undefined
    }

    let disposed = false
    let rafId = null
    let renderer = null
    let controller = null
    let resizeObserver = null
    let intersectionObserver = null
    let inViewport = true
    let docHidden = typeof document !== 'undefined' ? Boolean(document.hidden) : false
    let contextLost = false
    let lastTimestamp = 0
    let elapsedSeconds = 0

    const dprCap = Math.min(Number(maxDpr) || 1.5, 1.5)

    function computeDpr() {
      const raw = typeof window !== 'undefined' ? Number(window.devicePixelRatio) || 1 : 1
      return Math.min(Math.max(raw, 1), dprCap)
    }

    function measureHostSize() {
      const rect = hostElement.getBoundingClientRect?.()
      const width = Math.max(Math.round(rect?.width || hostElement.clientWidth || 0), 1)
      const height = Math.max(Math.round(rect?.height || hostElement.clientHeight || 0), 1)
      return { width, height }
    }

    function cancelLoop() {
      if (rafId !== null && typeof cancelAnimationFrame === 'function') {
        cancelAnimationFrame(rafId)
      }
      rafId = null
    }

    function isPaused() {
      return (
        disposed ||
        docHidden ||
        !inViewport ||
        contextLost ||
        typeof requestAnimationFrame !== 'function'
      )
    }

    function handleResize() {
      if (disposed || !renderer) {
        return
      }
      const { width, height } = measureHostSize()
      const nextDpr = computeDpr()
      renderer.setPixelRatio?.(nextDpr)
      renderer.setSize?.(width, height, false)
      controller?.onResize?.(width, height, nextDpr)
    }

    function tick(timestamp) {
      if (isPaused() || !renderer) {
        rafId = null
        return
      }

      try {
        const dt = lastTimestamp ? Math.min(Math.max((timestamp - lastTimestamp) / 1000, 0), 0.05) : 0.016
        lastTimestamp = timestamp
        elapsedSeconds += dt

        controller?.onFrame?.({
          dt,
          elapsed: elapsedSeconds,
          width: measureHostSize().width,
          height: measureHostSize().height,
        })

        if (controller?.scene && controller?.camera) {
          renderer.render?.(controller.scene, controller.camera)
        }
      } catch {
        cancelLoop()
        setSceneActive(false)
        setWebglFailed(true)
        onFallbackRef.current?.()
        return
      }

      if (!isPaused()) {
        rafId = requestAnimationFrame(tick)
      } else {
        rafId = null
      }
    }

    function scheduleLoop() {
      if (isPaused() || rafId !== null) {
        return
      }
      lastTimestamp = 0
      rafId = requestAnimationFrame(tick)
    }

    function handleVisibilityChange() {
      docHidden = typeof document !== 'undefined' ? Boolean(document.hidden) : false
      if (docHidden) {
        cancelLoop()
      } else {
        scheduleLoop()
      }
    }

    function handleContextLost(event) {
      event?.preventDefault?.()
      contextLost = true
      cancelLoop()
      setIsContextLost(true)
      setSceneActive(false)
      onFallbackRef.current?.()
    }

    function handleContextRestored() {
      if (disposed) {
        return
      }
      contextLost = false
      setIsContextLost(false)
      handleResize()
      controller?.onContextRestored?.()
      setSceneActive(true)
      scheduleLoop()
    }

    async function initWebGL() {
      try {
        const factory = createRendererRef.current
        const created = factory
          ? await factory({ antialias, alpha, powerPreference })
          : await createDefaultThreeRenderer({ antialias, alpha, powerPreference })

        const nextRenderer = created?.renderer || created
        const threeModule = created?.three || null

        if (disposed) {
          nextRenderer?.dispose?.()
          return
        }

        if (!nextRenderer) {
          throw new Error('WebGL renderer creation returned empty result')
        }

        renderer = nextRenderer
        if (renderer.shadowMap) {
          renderer.shadowMap.enabled = false
        }

        const { width, height } = measureHostSize()
        const initialDpr = computeDpr()
        renderer.setPixelRatio?.(initialDpr)
        renderer.setSize?.(width, height, false)

        const domElement = renderer.domElement
        if (domElement) {
          if (domElement.style) {
            domElement.style.display = 'block'
            domElement.style.width = '100%'
            domElement.style.height = '100%'
          }
          domElement.addEventListener?.('webglcontextlost', handleContextLost, false)
          domElement.addEventListener?.('webglcontextrestored', handleContextRestored, false)
          containerElement.appendChild(domElement)
        }

        controller = await setupSceneRef.current({
          container: containerElement,
          host: hostElement,
          renderer,
          three: threeModule,
          width,
          height,
          dpr: initialDpr,
          isMobile,
          isCoarsePointer,
          isLowSpecMobile,
        })

        if (disposed) {
          try {
            controller?.onDispose?.()
          } catch {
            // Ignore cleanup errors during early teardown.
          }
          disposeSceneGraph(controller?.scene)
          domElement?.removeEventListener?.('webglcontextlost', handleContextLost, false)
          domElement?.removeEventListener?.('webglcontextrestored', handleContextRestored, false)
          domElement?.remove?.()
          renderer.dispose?.()
          renderer = null
          controller = null
          return
        }

        if (typeof ResizeObserver === 'function') {
          resizeObserver = new ResizeObserver(handleResize)
          resizeObserver.observe(hostElement)
        }
        window.addEventListener('resize', handleResize)

        if (typeof IntersectionObserver === 'function') {
          intersectionObserver = new IntersectionObserver(
            (entries) => {
              const entry = entries[0]
              inViewport = entry ? entry.isIntersecting : true
              if (inViewport) {
                scheduleLoop()
              } else {
                cancelLoop()
              }
            },
            { threshold: 0.01 },
          )
          intersectionObserver.observe(hostElement)
        }

        document.addEventListener('visibilitychange', handleVisibilityChange)

        setWebglFailed(false)
        setIsContextLost(false)
        setSceneActive(true)
        onReadyRef.current?.({ renderer, width, height, dpr: initialDpr })
        scheduleLoop()
      } catch {
        if (!disposed) {
          cancelLoop()
          setSceneActive(false)
          setWebglFailed(true)
          onFallbackRef.current?.()
        }
      }
    }

    initWebGL()

    return () => {
      disposed = true
      cancelLoop()

      resizeObserver?.disconnect?.()
      intersectionObserver?.disconnect?.()
      window.removeEventListener('resize', handleResize)
      document.removeEventListener('visibilitychange', handleVisibilityChange)

      const domElement = renderer?.domElement
      domElement?.removeEventListener?.('webglcontextlost', handleContextLost, false)
      domElement?.removeEventListener?.('webglcontextrestored', handleContextRestored, false)

      try {
        controller?.onDispose?.()
      } catch {
        // Ignore scene disposal errors on unmount.
      }
      disposeSceneGraph(controller?.scene)

      domElement?.remove?.()
      renderer?.dispose?.()

      renderer = null
      controller = null
    }
  }, [
    alpha,
    antialias,
    canRenderWebGL,
    isCoarsePointer,
    isLowSpecMobile,
    isMobile,
    isReady,
    maxDpr,
    powerPreference,
  ])

  const showFallback = !canRenderWebGL || webglFailed || isContextLost || !sceneActive
  const showCanvas = canRenderWebGL && !webglFailed && !isContextLost && sceneActive

  return (
    <div
      ref={hostRef}
      aria-hidden="true"
      data-testid="webgl-scene-host"
      data-webgl-state={showCanvas ? 'active' : 'fallback'}
      className={`pointer-events-none select-none ${className}`}
    >
      {showFallback ? fallback : null}
      <div
        ref={canvasContainerRef}
        data-testid="webgl-canvas-container"
        className={showCanvas ? 'h-full w-full' : 'hidden'}
      />
    </div>
  )
}
