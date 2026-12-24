import { act, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthOrbCanvas } from '../components/motion/AuthOrbCanvas'
import {
  AUTH_ORB_DESKTOP_PARTICLES,
  AUTH_ORB_MOBILE_PARTICLES,
  buildAuthOrbConfig,
} from '../components/motion/authOrbConfig'
import { AuthContext } from '../context/authContextValue'
import { LoginPage } from '../pages/LoginPage'
import { RegisterPage } from '../pages/RegisterPage'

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

function renderWithAuthContext(ui, initialEntry = '/login') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthContext.Provider
        value={{
          user: null,
          isAuthenticated: false,
          isInitializing: false,
          sessionExpiredMessage: '',
          clearSessionNotice: vi.fn(),
          login: vi.fn(),
          register: vi.fn(),
        }}
      >
        {ui}
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

function createFakeThreeBundle() {
  const disposeCounts = { geometry: 0, material: 0, renderer: 0 }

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
      this.position = { x: 0, y: 0, z: 0 }
      this.rotation = { x: 0, y: 0, z: 0 }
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

  class FakeColor {
    constructor() {
      this.r = 0.2
      this.g = 0.6
      this.b = 0.9
    }
  }

  class FakeBufferAttribute {
    constructor(array, itemSize) {
      this.array = array
      this.itemSize = itemSize
    }
  }

  class FakeGeometry {
    constructor() {
      this.attributes = {}
    }
    setAttribute(name, attr) {
      this.attributes[name] = attr
    }
    dispose() {
      disposeCounts.geometry += 1
    }
  }

  class FakeMaterial {
    constructor(opts = {}) {
      this.uniforms = opts.uniforms
    }
    dispose() {
      disposeCounts.material += 1
    }
  }

  class FakeObject3D {
    constructor(geometry, material) {
      this.geometry = geometry
      this.material = material
      this.position = { set: vi.fn(), x: 0, y: 0, z: 0 }
      this.rotation = { x: 0, y: 0, z: 0 }
    }
  }

  const fakeThree = {
    Scene: FakeScene,
    Group: FakeGroup,
    PerspectiveCamera: FakePerspectiveCamera,
    Color: FakeColor,
    BufferAttribute: FakeBufferAttribute,
    BufferGeometry: FakeGeometry,
    PlaneGeometry: FakeGeometry,
    SphereGeometry: FakeGeometry,
    TorusGeometry: FakeGeometry,
    ShaderMaterial: FakeMaterial,
    MeshBasicMaterial: FakeMaterial,
    Mesh: FakeObject3D,
    Points: FakeObject3D,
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
  }
}

describe('Auth Holographic Intelligence Orb', () => {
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

  it('caps AuthOrb particle and geometry density for desktop vs mobile', () => {
    const desktop = buildAuthOrbConfig({ isLowSpecMobile: false })
    const mobile = buildAuthOrbConfig({ isLowSpecMobile: true })

    expect(desktop.particleCount).toBe(AUTH_ORB_DESKTOP_PARTICLES)
    expect(mobile.particleCount).toBe(AUTH_ORB_MOBILE_PARTICLES)
    expect(mobile.sphereSegments).toBeLessThan(desktop.sphereSegments)
    expect(mobile.ringTubularSegments).toBeLessThan(desktop.ringTubularSegments)
  })

  it('lazy-loads AuthOrbCanvas when WebGL is supported while preserving Login form interaction', async () => {
    window.matchMedia = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': false,
    })
    mockWebGLSupported()

    const { container } = renderWithAuthContext(<LoginPage />, '/login')

    expect(screen.getByRole('heading', { name: /Welcome back/i })).toBeInTheDocument()
    expect(screen.getByLabelText(/Email address/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^Password$/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Sign In/i })).toBeInTheDocument()

    // Lazy AuthOrbCanvas mounts asynchronously and remains decorative.
    const authOrb = await screen.findByTestId('auth-orb-canvas', {}, { timeout: 3000 })
    expect(authOrb).toHaveAttribute('aria-hidden', 'true')
    expect(container.querySelector('form')).toBeInTheDocument()
  })

  it('falls back cleanly to CSS IntelligenceOrb when WebGL is unavailable on Login and Register', async () => {
    window.matchMedia = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': false,
    })
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)

    const loginRender = renderWithAuthContext(<LoginPage />, '/login')
    await waitFor(() => {
      expect(loginRender.container.querySelector('.orb-core-float')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('auth-orb-canvas')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Create an account/i })).toHaveAttribute(
      'href',
      '/register',
    )
    loginRender.unmount()

    const registerRender = renderWithAuthContext(<RegisterPage />, '/register')
    await waitFor(() => {
      expect(registerRender.container.querySelector('.orb-core-float')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('auth-orb-canvas')).not.toBeInTheDocument()
    expect(screen.getByLabelText(/Full name/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Create Account/i })).toBeInTheDocument()
  })

  it('skips WebGL AuthOrbCanvas when prefers-reduced-motion is enabled', async () => {
    window.matchMedia = createMatchMediaController({
      '(prefers-reduced-motion: reduce)': true,
    })
    mockWebGLSupported()

    const { container } = renderWithAuthContext(<RegisterPage />, '/register')

    await waitFor(() => {
      expect(container.querySelector('.orb-core-float')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('auth-orb-canvas')).not.toBeInTheDocument()
  })

  it('renders layered Three.js orb geometry and disposes all resources on unmount', async () => {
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
    const { createRenderer, fakeRenderer, disposeCounts } = createFakeThreeBundle()

    const { unmount } = render(<AuthOrbCanvas createRenderer={createRenderer} />)

    await waitFor(() => {
      expect(screen.getByTestId('webgl-scene-host')).toHaveAttribute(
        'data-webgl-state',
        'active',
      )
    })

    act(() => {
      const [id, cb] = Array.from(rafCallbacks.entries())[0]
      rafCallbacks.delete(id)
      cb(140)
    })
    expect(fakeRenderer.render).toHaveBeenCalledTimes(1)

    unmount()
    expect(rafCallbacks.size).toBe(0)
    // 1 halo + 1 core + 1 outer shell + 3 orbital rings + 1 particle field = 7 meshes/points
    expect(disposeCounts.geometry).toBe(7)
    expect(disposeCounts.material).toBe(7)
    expect(disposeCounts.renderer).toBe(1)
    expect(removeWindowSpy).toHaveBeenCalledWith('pointermove', expect.any(Function))
    expect(removeWindowSpy).toHaveBeenCalledWith('pointerleave', expect.any(Function))
  })
})
