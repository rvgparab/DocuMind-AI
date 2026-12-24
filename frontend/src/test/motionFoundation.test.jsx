import { StrictMode } from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { GrainOverlay } from '../components/motion/GrainOverlay'
import { WebGLSceneHost } from '../components/motion/WebGLSceneHost'
import { detectWebGLSupport, useMotionPreference } from '../hooks/useMotionPreference'

function MotionPreferenceProbe() {
  const pref = useMotionPreference()
  return <pre data-testid="motion-pref">{JSON.stringify(pref)}</pre>
}

function createMatchMediaController(overrides = {}) {
  const listenersByQuery = new Map()
  const stateByQuery = { ...overrides }

  const matchMediaMock = vi.fn((query) => {
    if (!listenersByQuery.has(query)) {
      listenersByQuery.set(query, new Set())
    }
    return {
      get matches() {
        return Boolean(stateByQuery[query])
      },
      media: query,
      onchange: null,
      addEventListener: vi.fn((_, fn) => listenersByQuery.get(query).add(fn)),
      removeEventListener: vi.fn((_, fn) => listenersByQuery.get(query).delete(fn)),
      addListener: vi.fn((fn) => listenersByQuery.get(query).add(fn)),
      removeListener: vi.fn((fn) => listenersByQuery.get(query).delete(fn)),
      dispatchEvent: vi.fn(),
    }
  })

  function setMatch(query, nextMatches) {
    stateByQuery[query] = nextMatches
    const listeners = listenersByQuery.get(query)
    if (listeners) {
      for (const listener of listeners) {
        listener({ matches: nextMatches, media: query })
      }
    }
  }

  return { matchMediaMock, setMatch }
}

function mockWebGLCanvasContext({ loseContext = vi.fn() } = {}) {
  const originalGetContext = HTMLCanvasElement.prototype.getContext
  const spy = vi
    .spyOn(HTMLCanvasElement.prototype, 'getContext')
    .mockImplementation(function mockContext(type, ...args) {
      if (type === 'webgl2' || type === 'webgl' || type === 'experimental-webgl') {
        return {
          getExtension: vi.fn((name) =>
            name === 'WEBGL_lose_context' ? { loseContext } : null,
          ),
        }
      }
      return originalGetContext ? originalGetContext.call(this, type, ...args) : null
    })
  return { spy, loseContext }
}

function createMockRendererSetup() {
  const createdRenderers = []
  const disposedObjects = {
    geometry: 0,
    material: 0,
    texture: 0,
    uniformTexture: 0,
    renderer: 0,
    controller: 0,
  }
  const frameCalls = []

  const createRenderer = vi.fn(async () => {
    const canvas = document.createElement('canvas')
    const renderer = {
      domElement: canvas,
      shadowMap: { enabled: true },
      setPixelRatio: vi.fn(),
      setSize: vi.fn(),
      render: vi.fn(),
      dispose: vi.fn(() => {
        disposedObjects.renderer += 1
      }),
    }
    createdRenderers.push(renderer)
    return { renderer, three: {} }
  })

  const setupScene = vi.fn(() => {
    const fakeTexture = {
      dispose: vi.fn(() => {
        disposedObjects.texture += 1
      }),
    }
    const fakeUniformTexture = {
      dispose: vi.fn(() => {
        disposedObjects.uniformTexture += 1
      }),
    }
    const fakeMaterial = {
      map: fakeTexture,
      uniforms: {
        uRamp: { value: fakeUniformTexture },
      },
      dispose: vi.fn(() => {
        disposedObjects.material += 1
      }),
    }
    const fakeGeometry = {
      dispose: vi.fn(() => {
        disposedObjects.geometry += 1
      }),
    }
    const fakeScene = {
      traverse: (cb) => cb({ geometry: fakeGeometry, material: fakeMaterial }),
    }

    return {
      scene: fakeScene,
      camera: { type: 'PerspectiveCamera' },
      onFrame: (info) => {
        frameCalls.push(info)
      },
      onResize: vi.fn(),
      onDispose: () => {
        disposedObjects.controller += 1
      },
    }
  })

  return { createRenderer, setupScene, createdRenderers, disposedObjects, frameCalls }
}

describe('Motion Foundation — Preference, GrainOverlay & WebGLSceneHost', () => {
  const originalMatchMedia = window.matchMedia
  const originalDpr = window.devicePixelRatio
  const originalIntersectionObserver = window.IntersectionObserver
  const originalInnerWidth = window.innerWidth

  beforeEach(() => {
    vi.restoreAllMocks()
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => false })
    Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value: 1280 })
  })

  afterEach(() => {
    window.matchMedia = originalMatchMedia
    window.IntersectionObserver = originalIntersectionObserver
    Object.defineProperty(window, 'devicePixelRatio', {
      configurable: true,
      writable: true,
      value: originalDpr,
    })
    Object.defineProperty(window, 'innerWidth', {
      configurable: true,
      writable: true,
      value: originalInnerWidth,
    })
  })

  it('detects prefers-reduced-motion, coarse pointer, and reacts to media-query changes safely', async () => {
    const { matchMediaMock, setMatch } = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': true,
      '(pointer: coarse)': true,
      '(max-width: 767px)': false,
    })
    window.matchMedia = matchMediaMock
    mockWebGLCanvasContext()

    render(<MotionPreferenceProbe />)

    await waitFor(() => {
      const value = JSON.parse(screen.getByTestId('motion-pref').textContent)
      expect(value.isReady).toBe(true)
      expect(value.prefersReducedMotion).toBe(true)
      expect(value.isCoarsePointer).toBe(true)
      expect(value.isLowSpecMobile).toBe(true)
      expect(value.webglSupported).toBe(true)
      expect(value.canAnimate).toBe(false)
      expect(value.canRenderWebGL).toBe(false)
    })

    act(() => {
      setMatch('(prefers-reduced-motion: reduce)', false)
    })

    await waitFor(() => {
      const value = JSON.parse(screen.getByTestId('motion-pref').textContent)
      expect(value.prefersReducedMotion).toBe(false)
      expect(value.canAnimate).toBe(true)
      expect(value.canRenderWebGL).toBe(true)
    })
  })

  it('handles missing matchMedia and missing WebGL support gracefully without throwing', async () => {
    window.matchMedia = undefined
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(() => {
      throw new Error('No GPU context')
    })

    expect(detectWebGLSupport()).toBe(false)

    render(<MotionPreferenceProbe />)

    await waitFor(() => {
      const value = JSON.parse(screen.getByTestId('motion-pref').textContent)
      expect(value.isReady).toBe(true)
      expect(value.prefersReducedMotion).toBe(false)
      expect(value.webglSupported).toBe(false)
      expect(value.canRenderWebGL).toBe(false)
    })
  })

  it('releases WebGL probe extension cleanly when detectWebGLSupport succeeds', () => {
    const loseContext = vi.fn()
    mockWebGLCanvasContext({ loseContext })
    expect(detectWebGLSupport()).toBe(true)
    expect(loseContext).toHaveBeenCalledTimes(1)
  })

  it('renders GrainOverlay subtly with pointer-events-none and lowered reduced-motion opacity', async () => {
    const { matchMediaMock } = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': true,
    })
    window.matchMedia = matchMediaMock

    render(<GrainOverlay opacity={0.2} />)
    const overlay = screen.getByTestId('grain-overlay')
    expect(overlay).toHaveAttribute('aria-hidden', 'true')
    expect(overlay.className).toContain('pointer-events-none')

    await waitFor(() => {
      expect(overlay.style.opacity).toBe('0.02')
    })
  })

  it('renders CSS fallback in WebGLSceneHost when WebGL is unsupported or reduced motion is enabled', async () => {
    const { matchMediaMock } = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': false,
    })
    window.matchMedia = matchMediaMock
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)

    const { createRenderer, setupScene } = createMockRendererSetup()

    render(
      <WebGLSceneHost
        createRenderer={createRenderer}
        setupScene={setupScene}
        fallback={<div data-testid="css-fallback">Fallback Active</div>}
      />,
    )

    await waitFor(() => {
      expect(screen.getByTestId('css-fallback')).toBeInTheDocument()
      expect(screen.getByTestId('webgl-scene-host')).toHaveAttribute(
        'data-webgl-state',
        'fallback',
      )
    })
    expect(createRenderer).not.toHaveBeenCalled()
    expect(setupScene).not.toHaveBeenCalled()
  })

  it('caps DPR at 1.5, pauses on hidden/offscreen, handles context loss/restore, and stops loop on unmount', async () => {
    const { matchMediaMock } = createMatchMediaController({})
    window.matchMedia = matchMediaMock
    mockWebGLCanvasContext()
    Object.defineProperty(window, 'devicePixelRatio', { configurable: true, value: 3 })

    let intersectionCallback = null
    window.IntersectionObserver = vi.fn(function MockIntersectionObserver(cb) {
      intersectionCallback = cb
      return {
        observe: vi.fn(),
        disconnect: vi.fn(),
        unobserve: vi.fn(),
      }
    })

    const rafQueue = new Map()
    let nextRafId = 1
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      const id = nextRafId++
      rafQueue.set(id, cb)
      return id
    })
    const cancelRafSpy = vi.spyOn(window, 'cancelAnimationFrame').mockImplementation((id) => {
      rafQueue.delete(id)
    })

    const { createRenderer, setupScene, createdRenderers, disposedObjects, frameCalls } =
      createMockRendererSetup()

    const { unmount } = render(
      <WebGLSceneHost
        maxDpr={2.5}
        createRenderer={createRenderer}
        setupScene={setupScene}
        fallback={<div data-testid="css-fallback">CSS Fallback</div>}
      />,
    )

    await waitFor(() => {
      expect(screen.getByTestId('webgl-scene-host')).toHaveAttribute(
        'data-webgl-state',
        'active',
      )
    })

    const renderer = createdRenderers[0]
    expect(renderer.setPixelRatio).toHaveBeenCalledWith(1.5)
    expect(renderer.shadowMap.enabled).toBe(false)
    expect(screen.queryByTestId('css-fallback')).not.toBeInTheDocument()

    // Simulate one animation frame tick.
    act(() => {
      const [firstId, firstCb] = Array.from(rafQueue.entries())[0]
      rafQueue.delete(firstId)
      firstCb(100)
    })
    expect(frameCalls.length).toBe(1)
    expect(renderer.render).toHaveBeenCalledTimes(1)

    // Tab hidden pauses loop.
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => true })
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'))
    })
    expect(cancelRafSpy).toHaveBeenCalled()
    expect(rafQueue.size).toBe(0)

    // Tab visible resumes loop.
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => false })
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'))
    })
    expect(rafQueue.size).toBe(1)

    // Offscreen IntersectionObserver pauses loop; intersecting resumes.
    act(() => {
      intersectionCallback?.([{ isIntersecting: false }])
    })
    expect(rafQueue.size).toBe(0)
    act(() => {
      intersectionCallback?.([{ isIntersecting: true }])
    })
    expect(rafQueue.size).toBe(1)

    // WebGL context lost shows fallback and cancels loop; restored reactivates canvas.
    act(() => {
      const event = new Event('webglcontextlost', { cancelable: true })
      renderer.domElement.dispatchEvent(event)
      expect(event.defaultPrevented).toBe(true)
    })
    expect(screen.getByTestId('css-fallback')).toBeInTheDocument()
    expect(screen.getByTestId('webgl-scene-host')).toHaveAttribute('data-webgl-state', 'fallback')
    expect(rafQueue.size).toBe(0)

    act(() => {
      renderer.domElement.dispatchEvent(new Event('webglcontextrestored'))
    })
    expect(screen.getByTestId('webgl-scene-host')).toHaveAttribute('data-webgl-state', 'active')
    expect(rafQueue.size).toBe(1)

    // Unmount disposes all resources and leaves zero pending animation frames.
    unmount()
    expect(rafQueue.size).toBe(0)
    expect(disposedObjects.controller).toBe(1)
    expect(disposedObjects.geometry).toBe(1)
    expect(disposedObjects.material).toBe(1)
    expect(disposedObjects.texture).toBe(1)
    expect(disposedObjects.uniformTexture).toBe(1)
    expect(disposedObjects.renderer).toBe(1)
  })

  it('handles React StrictMode double mount/unmount safely without leaking renderers or loops', async () => {
    const { matchMediaMock } = createMatchMediaController({})
    window.matchMedia = matchMediaMock
    mockWebGLCanvasContext()

    const rafQueue = new Map()
    let nextRafId = 1
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      const id = nextRafId++
      rafQueue.set(id, cb)
      return id
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation((id) => {
      rafQueue.delete(id)
    })

    const { createRenderer, setupScene, createdRenderers, disposedObjects } =
      createMockRendererSetup()

    const { unmount } = render(
      <StrictMode>
        <WebGLSceneHost
          createRenderer={createRenderer}
          setupScene={setupScene}
          fallback={<div>Fallback</div>}
        />
      </StrictMode>,
    )

    await waitFor(() => {
      expect(screen.getByTestId('webgl-scene-host')).toHaveAttribute(
        'data-webgl-state',
        'active',
      )
    })

    // StrictMode ran mount -> cleanup -> mount; any first-mount renderer must already be disposed.
    expect(createdRenderers.length).toBeGreaterThanOrEqual(1)
    expect(disposedObjects.renderer).toBe(createdRenderers.length - 1)
    expect(rafQueue.size).toBe(1)

    unmount()
    expect(disposedObjects.renderer).toBe(createdRenderers.length)
    expect(rafQueue.size).toBe(0)
  })
})
