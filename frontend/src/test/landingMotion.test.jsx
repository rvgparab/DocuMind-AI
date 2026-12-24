import { act, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LandingNeuralCanvas } from '../components/motion/LandingNeuralCanvas'
import {
  buildLandingSceneConfig,
  MAX_CONNECTION_EDGES,
  MAX_DESKTOP_PARTICLES,
  MAX_MOBILE_PARTICLES,
} from '../components/motion/landingNeuralConfig'
import { AuthContext } from '../context/authContextValue'
import { LandingPage } from '../pages/LandingPage'

function createMatchMediaController(overrides = {}) {
  return vi.fn((query) => ({
    matches: Boolean(overrides[query]),
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }))
}

function mockWebGLSupported() {
  return vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation((type) => {
    if (type === 'webgl2' || type === 'webgl' || type === 'experimental-webgl') {
      return {
        getExtension: vi.fn(() => ({ loseContext: vi.fn() })),
      }
    }
    return null
  })
}

function renderLanding({ isAuthenticated = false } = {}) {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <AuthContext.Provider
        value={{
          user: isAuthenticated ? { id: 'u1', full_name: 'Alex', email: 'alex@example.com' } : null,
          isAuthenticated,
          isInitializing: false,
          sessionExpiredMessage: '',
          clearSessionNotice: vi.fn(),
          login: vi.fn(),
          logout: vi.fn(),
        }}
      >
        <LandingPage />
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

function createFakeThreeBundle() {
  const disposeCounts = { geometry: 0, material: 0, renderer: 0 }
  const createdGeometries = []

  class FakeScene {
    constructor() {
      this.children = []
    }
    add(obj) {
      this.children.push(obj)
    }
    traverse(cb) {
      const visit = (node) => {
        cb(node)
        if (node.children) {
          for (const child of node.children) {
            visit(child)
          }
        }
      }
      visit(this)
    }
  }

  class FakeGroup {
    constructor() {
      this.children = []
      this.rotation = { x: 0, y: 0 }
    }
    add(obj) {
      this.children.push(obj)
    }
  }

  class FakePerspectiveCamera {
    constructor() {
      this.position = { set: vi.fn() }
      this.aspect = 1
    }
    updateProjectionMatrix() {}
  }

  class FakeVector2 {
    constructor(x = 0, y = 0) {
      this.x = x
      this.y = y
    }
    set(x, y) {
      this.x = x
      this.y = y
    }
  }

  class FakeColor {
    constructor() {
      this.r = 0.4
      this.g = 0.5
      this.b = 0.9
    }
  }

  class FakeBufferAttribute {
    constructor(array, itemSize) {
      this.array = array
      this.itemSize = itemSize
      this.needsUpdate = false
    }
  }

  class FakeBufferGeometry {
    constructor() {
      this.attributes = {}
      this.drawRange = null
      createdGeometries.push(this)
    }
    setAttribute(name, attr) {
      this.attributes[name] = attr
    }
    setDrawRange(start, count) {
      this.drawRange = { start, count }
    }
    dispose() {
      disposeCounts.geometry += 1
    }
  }

  class FakePlaneGeometry extends FakeBufferGeometry {}

  class FakeMaterial {
    constructor(opts = {}) {
      this.uniforms = opts.uniforms
    }
    dispose() {
      disposeCounts.material += 1
    }
  }

  class FakeMesh {
    constructor(geometry, material) {
      this.geometry = geometry
      this.material = material
      this.frustumCulled = true
      this.renderOrder = 0
    }
  }

  const fakeThree = {
    Scene: FakeScene,
    Group: FakeGroup,
    PerspectiveCamera: FakePerspectiveCamera,
    Vector2: FakeVector2,
    Color: FakeColor,
    BufferAttribute: FakeBufferAttribute,
    BufferGeometry: FakeBufferGeometry,
    PlaneGeometry: FakePlaneGeometry,
    ShaderMaterial: FakeMaterial,
    LineBasicMaterial: FakeMaterial,
    Mesh: FakeMesh,
    Points: FakeMesh,
    LineSegments: FakeMesh,
    AdditiveBlending: 2,
  }

  const fakeRenderer = {
    domElement: document.createElement('canvas'),
    shadowMap: { enabled: true },
    setPixelRatio: vi.fn(),
    setSize: vi.fn(),
    render: vi.fn(),
    dispose: vi.fn(() => {
      disposeCounts.renderer += 1
    }),
  }

  return {
    createRenderer: async () => ({ renderer: fakeRenderer, three: fakeThree }),
    fakeRenderer,
    disposeCounts,
    createdGeometries,
  }
}

describe('Landing Page Neural Particle Experience', () => {
  const originalMatchMedia = window.matchMedia
  const originalInnerWidth = window.innerWidth

  beforeEach(() => {
    vi.restoreAllMocks()
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => false })
    Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value: 1280 })
  })

  afterEach(() => {
    window.matchMedia = originalMatchMedia
    Object.defineProperty(window, 'innerWidth', {
      configurable: true,
      writable: true,
      value: originalInnerWidth,
    })
  })

  it('enforces 8 GB RAM particle and edge count caps for desktop and mobile', () => {
    const desktop = buildLandingSceneConfig({ isLowSpecMobile: false })
    const mobile = buildLandingSceneConfig({ isLowSpecMobile: true })

    expect(desktop.particleCount).toBeGreaterThan(0)
    expect(desktop.particleCount).toBeLessThanOrEqual(MAX_DESKTOP_PARTICLES)
    expect(desktop.maxEdges).toBeLessThanOrEqual(MAX_CONNECTION_EDGES)

    expect(mobile.particleCount).toBeGreaterThan(0)
    expect(mobile.particleCount).toBeLessThanOrEqual(MAX_MOBILE_PARTICLES)
    expect(mobile.maxEdges).toBeLessThanOrEqual(MAX_CONNECTION_EDGES)
  })

  it('falls back to CSS AmbientBackdrop on LandingPage when WebGL is unavailable and preserves CTAs', async () => {
    window.matchMedia = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': false,
    })
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)

    renderLanding({ isAuthenticated: false })

    expect(
      screen.getByRole('heading', {
        name: /Understand complex PDFs with verifiable, page-level citations\./i,
      }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Start Researching/i })).toHaveAttribute(
      'href',
      '/register',
    )
    expect(screen.getByRole('link', { name: /Sign In to Your Account/i })).toHaveAttribute(
      'href',
      '/login',
    )

    await waitFor(() => {
      expect(screen.getByTestId('grain-overlay')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('landing-neural-canvas')).not.toBeInTheDocument()
  })

  it('skips WebGL initialization on LandingPage when prefers-reduced-motion is enabled', async () => {
    window.matchMedia = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': true,
    })
    mockWebGLSupported()

    const { unmount } = renderLanding({ isAuthenticated: true })

    expect(screen.getByRole('link', { name: /Launch AI Workspace/i })).toHaveAttribute(
      'href',
      '/workspace',
    )
    expect(screen.getAllByRole('link', { name: /Open Dashboard/i })[0]).toHaveAttribute(
      'href',
      '/dashboard',
    )

    await waitFor(() => {
      expect(screen.getByTestId('grain-overlay')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('landing-neural-canvas')).not.toBeInTheDocument()
    unmount()
  })

  it('renders LandingNeuralCanvas with bounded Three.js buffers and cleans up resources on unmount', async () => {
    await Promise.all([import('gsap'), import('gsap/ScrollTrigger')])
    window.matchMedia = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': false,
      '(pointer: coarse)': false,
      '(max-width: 767px)': false,
    })
    mockWebGLSupported()

    const rafCallbacks = new Map()
    let rafSeq = 1
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      const id = rafSeq++
      rafCallbacks.set(id, cb)
      return id
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation((id) => {
      rafCallbacks.delete(id)
    })

    const removeWindowSpy = vi.spyOn(window, 'removeEventListener')
    const { createRenderer, fakeRenderer, disposeCounts, createdGeometries } =
      createFakeThreeBundle()

    const { unmount } = render(<LandingNeuralCanvas createRenderer={createRenderer} />)

    await waitFor(() => {
      expect(screen.getByTestId('webgl-scene-host')).toHaveAttribute(
        'data-webgl-state',
        'active',
      )
    })

    // Geometry[1] is Points buffer; Geometry[2] is LineSegments buffer.
    const pointsPositions = createdGeometries[1].attributes.position.array
    expect(pointsPositions.length / 3).toBeLessThanOrEqual(MAX_DESKTOP_PARTICLES)

    const edgePositions = createdGeometries[2].attributes.position.array
    expect(edgePositions.length / 6).toBeLessThanOrEqual(MAX_CONNECTION_EDGES)

    // Advance one animation frame.
    act(() => {
      const [id, cb] = Array.from(rafCallbacks.entries())[0]
      rafCallbacks.delete(id)
      cb(120)
    })
    expect(fakeRenderer.render).toHaveBeenCalledTimes(1)
    expect(createdGeometries[2].drawRange.count).toBeLessThanOrEqual(MAX_CONNECTION_EDGES * 2)

    unmount()
    expect(rafCallbacks.size).toBe(0)
    expect(disposeCounts.geometry).toBe(3)
    expect(disposeCounts.material).toBe(3)
    expect(disposeCounts.renderer).toBe(1)
    expect(removeWindowSpy).toHaveBeenCalledWith('pointermove', expect.any(Function))
    expect(removeWindowSpy).toHaveBeenCalledWith('pointerleave', expect.any(Function))
  })
})
