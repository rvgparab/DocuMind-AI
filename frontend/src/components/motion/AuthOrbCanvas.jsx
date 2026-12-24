import { IntelligenceOrb } from '../ui/IntelligenceOrb'
import { buildAuthOrbConfig } from './authOrbConfig'
import { WebGLSceneHost } from './WebGLSceneHost'

const HALO_VERTEX_SHADER = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`

const HALO_FRAGMENT_SHADER = `
  uniform float uTime;
  varying vec2 vUv;

  void main() {
    float dist = length(vUv - vec2(0.5)) * 2.0;
    float pulse = 0.92 + 0.08 * sin(uTime * 0.85);
    float innerGlow = exp(-dist * dist * 4.2) * 0.42 * pulse;
    float outerWash = smoothstep(1.0, 0.15, dist) * 0.18;

    vec3 indigo = vec3(0.310, 0.275, 0.898);
    vec3 violet = vec3(0.545, 0.361, 0.965);
    vec3 cyan = vec3(0.133, 0.827, 0.933);

    vec3 col = mix(violet, indigo, smoothstep(0.1, 0.75, dist));
    col = mix(col, cyan, clamp(innerGlow * 1.4, 0.0, 0.65));

    float alpha = clamp(innerGlow + outerWash, 0.0, 0.55) * smoothstep(1.0, 0.78, dist);
    gl_FragColor = vec4(col, alpha);
  }
`

const CORE_VERTEX_SHADER = `
  varying vec3 vNormalView;
  varying vec3 vViewPos;
  varying vec3 vLocalPos;

  void main() {
    vLocalPos = position;
    vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
    vViewPos = -mvPos.xyz;
    vNormalView = normalize(normalMatrix * normal);
    gl_Position = projectionMatrix * mvPos;
  }
`

const CORE_FRAGMENT_SHADER = `
  uniform float uTime;
  varying vec3 vNormalView;
  varying vec3 vViewPos;
  varying vec3 vLocalPos;

  void main() {
    vec3 normal = normalize(vNormalView);
    vec3 viewDir = normalize(vViewPos);
    float fresnel = pow(1.0 - max(dot(normal, viewDir), 0.0), 2.35);

    float waveA = sin(vLocalPos.x * 3.8 + uTime * 0.9) * cos(vLocalPos.y * 3.4 - uTime * 0.7);
    float waveB = sin(vLocalPos.z * 4.2 + vLocalPos.y * 2.5 + uTime * 0.65);
    float harmonic = clamp(0.5 + 0.32 * waveA + 0.22 * waveB, 0.0, 1.0);
    float breath = 0.9 + 0.1 * sin(uTime * 1.05);

    vec3 deepCore = vec3(0.065, 0.085, 0.260);
    vec3 deepViolet = vec3(0.420, 0.210, 0.850);
    vec3 electricBlue = vec3(0.240, 0.420, 0.960);
    vec3 cyanRim = vec3(0.180, 0.860, 0.950);

    vec3 surface = mix(deepCore, deepViolet, harmonic * 0.72);
    surface = mix(surface, electricBlue, smoothstep(0.35, 0.92, harmonic) * 0.75);
    surface = mix(surface, cyanRim, clamp(fresnel * 1.15, 0.0, 0.92));

    float alpha = clamp((0.36 + fresnel * 0.56) * breath, 0.28, 0.92);
    gl_FragColor = vec4(surface * (0.95 + fresnel * 0.45), alpha);
  }
`

const SHELL_FRAGMENT_SHADER = `
  uniform float uTime;
  varying vec3 vNormalView;
  varying vec3 vViewPos;
  varying vec3 vLocalPos;

  void main() {
    vec3 normal = normalize(vNormalView);
    vec3 viewDir = normalize(vViewPos);
    float fresnel = pow(1.0 - max(dot(normal, viewDir), 0.0), 3.1);
    float shimmer = 0.82 + 0.18 * sin(vLocalPos.y * 4.0 - uTime * 1.1);

    vec3 violet = vec3(0.580, 0.420, 0.980);
    vec3 cyan = vec3(0.160, 0.840, 0.940);
    vec3 tint = mix(violet, cyan, smoothstep(-0.8, 0.8, vLocalPos.y));

    float alpha = clamp(fresnel * 0.48 * shimmer, 0.0, 0.48);
    gl_FragColor = vec4(tint, alpha);
  }
`

const PARTICLE_VERTEX_SHADER = `
  attribute float aSize;
  attribute vec3 aColor;
  attribute float aPhase;
  uniform float uTime;
  uniform float uPixelRatio;
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vColor = aColor;
    vAlpha = 0.42 + 0.45 * sin(uTime * 1.15 + aPhase);
    vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
    gl_PointSize = aSize * uPixelRatio * clamp(10.0 / max(-mvPos.z, 2.0), 0.7, 2.2);
    gl_Position = projectionMatrix * mvPos;
  }
`

const PARTICLE_FRAGMENT_SHADER = `
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    float dist = length(gl_PointCoord - vec2(0.5));
    if (dist > 0.5) {
      discard;
    }
    float falloff = smoothstep(0.5, 0.05, dist);
    gl_FragColor = vec4(vColor, falloff * vAlpha * 0.85);
  }
`

/**
 * Lazy-loaded Three.js holographic intelligence orb for AuthLayout (/login, /register).
 * Falls back cleanly to the CSS 3D IntelligenceOrb when WebGL or motion is unavailable.
 */
export function AuthOrbCanvas({ createRenderer, onReady, onFallback }) {
  function setupScene({ three, width, height, dpr, isLowSpecMobile }) {
    if (!three) {
      throw new Error('Three.js runtime module was not loaded')
    }

    const { particleCount, sphereSegments, ringTubularSegments } = buildAuthOrbConfig({
      isLowSpecMobile,
    })

    const scene = new three.Scene()
    const camera = new three.PerspectiveCamera(40, width / Math.max(height, 1), 0.1, 40)
    camera.position.set(0, 0, 9.2)

    const rootGroup = new three.Group()
    scene.add(rootGroup)

    // 1. Soft radial backdrop halo behind the holographic sphere.
    const haloGeo = new three.PlaneGeometry(7.2, 7.2)
    const haloUniforms = { uTime: { value: 0 } }
    const haloMat = new three.ShaderMaterial({
      vertexShader: HALO_VERTEX_SHADER,
      fragmentShader: HALO_FRAGMENT_SHADER,
      uniforms: haloUniforms,
      transparent: true,
      depthWrite: false,
      blending: three.AdditiveBlending,
    })
    const haloMesh = new three.Mesh(haloGeo, haloMat)
    haloMesh.position.set(0, 0, -1.6)
    rootGroup.add(haloMesh)

    // 2. Layered holographic energy core + Fresnel outer shell.
    const coreGeo = new three.SphereGeometry(1.16, sphereSegments, sphereSegments)
    const coreUniforms = { uTime: { value: 0 } }
    const coreMat = new three.ShaderMaterial({
      vertexShader: CORE_VERTEX_SHADER,
      fragmentShader: CORE_FRAGMENT_SHADER,
      uniforms: coreUniforms,
      transparent: true,
      depthWrite: false,
    })
    const coreMesh = new three.Mesh(coreGeo, coreMat)
    rootGroup.add(coreMesh)

    const shellGeo = new three.SphereGeometry(1.38, sphereSegments, sphereSegments)
    const shellUniforms = { uTime: { value: 0 } }
    const shellMat = new three.ShaderMaterial({
      vertexShader: CORE_VERTEX_SHADER,
      fragmentShader: SHELL_FRAGMENT_SHADER,
      uniforms: shellUniforms,
      transparent: true,
      depthWrite: false,
      blending: three.AdditiveBlending,
    })
    const shellMesh = new three.Mesh(shellGeo, shellMat)
    rootGroup.add(shellMesh)

    // 3. Three lightweight tilted orbital rings.
    const ringConfigs = [
      { radius: 2.02, tube: 0.014, color: '#22d3ee', opacity: 0.36, tiltX: 1.18, tiltY: 0.32 },
      { radius: 2.34, tube: 0.012, color: '#a78bfa', opacity: 0.32, tiltX: 1.12, tiltY: -0.48 },
      { radius: 1.72, tube: 0.011, color: '#818cf8', opacity: 0.38, tiltX: 1.32, tiltY: 0.08 },
    ]

    const rings = ringConfigs.map((cfg) => {
      const geo = new three.TorusGeometry(cfg.radius, cfg.tube, 8, ringTubularSegments)
      const mat = new three.MeshBasicMaterial({
        color: cfg.color,
        transparent: true,
        opacity: cfg.opacity,
        depthWrite: false,
      })
      const mesh = new three.Mesh(geo, mat)
      mesh.rotation.x = cfg.tiltX
      mesh.rotation.y = cfg.tiltY
      rootGroup.add(mesh)
      return mesh
    })

    // 4. Subtle ambient particles orbiting the intelligence core.
    const palette = [
      new three.Color('#22d3ee'),
      new three.Color('#818cf8'),
      new three.Color('#c084fc'),
    ]

    const positions = new Float32Array(particleCount * 3)
    const colors = new Float32Array(particleCount * 3)
    const sizes = new Float32Array(particleCount)
    const phases = new Float32Array(particleCount)

    for (let i = 0; i < particleCount; i += 1) {
      const i3 = i * 3
      const radius = 1.65 + Math.random() * 1.65
      const theta = Math.random() * Math.PI * 2
      const phi = Math.acos(2 * Math.random() - 1)

      positions[i3] = radius * Math.sin(phi) * Math.cos(theta)
      positions[i3 + 1] = radius * Math.sin(phi) * Math.sin(theta)
      positions[i3 + 2] = radius * Math.cos(phi)

      const tone = palette[i % palette.length]
      colors[i3] = tone.r
      colors[i3 + 1] = tone.g
      colors[i3 + 2] = tone.b

      sizes[i] = 2.0 + Math.random() * 2.8
      phases[i] = Math.random() * Math.PI * 2
    }

    const particlesGeo = new three.BufferGeometry()
    particlesGeo.setAttribute('position', new three.BufferAttribute(positions, 3))
    particlesGeo.setAttribute('aColor', new three.BufferAttribute(colors, 3))
    particlesGeo.setAttribute('aSize', new three.BufferAttribute(sizes, 1))
    particlesGeo.setAttribute('aPhase', new three.BufferAttribute(phases, 1))

    const particlesUniforms = {
      uTime: { value: 0 },
      uPixelRatio: { value: dpr },
    }
    const particlesMat = new three.ShaderMaterial({
      vertexShader: PARTICLE_VERTEX_SHADER,
      fragmentShader: PARTICLE_FRAGMENT_SHADER,
      uniforms: particlesUniforms,
      transparent: true,
      depthWrite: false,
      blending: three.AdditiveBlending,
    })
    const particlesMesh = new three.Points(particlesGeo, particlesMat)
    rootGroup.add(particlesMesh)

    let targetPointerX = 0
    let targetPointerY = 0
    let currentPointerX = 0
    let currentPointerY = 0

    function handlePointerMove(event) {
      if (typeof window === 'undefined' || window.innerWidth <= 0 || window.innerHeight <= 0) {
        return
      }
      targetPointerX = (event.clientX / window.innerWidth - 0.5) * 2
      targetPointerY = -(event.clientY / window.innerHeight - 0.5) * 2
    }

    function handlePointerLeave() {
      targetPointerX = 0
      targetPointerY = 0
    }

    if (!isLowSpecMobile && typeof window !== 'undefined') {
      window.addEventListener('pointermove', handlePointerMove, { passive: true })
      window.addEventListener('pointerleave', handlePointerLeave, { passive: true })
    }

    return {
      scene,
      camera,
      onResize(nextWidth, nextHeight, nextDpr) {
        camera.aspect = nextWidth / Math.max(nextHeight, 1)
        camera.updateProjectionMatrix()
        particlesUniforms.uPixelRatio.value = nextDpr
      },
      onFrame({ dt, elapsed }) {
        haloUniforms.uTime.value = elapsed
        coreUniforms.uTime.value = elapsed
        shellUniforms.uTime.value = elapsed
        particlesUniforms.uTime.value = elapsed

        const lerpFactor = Math.min(dt * 3.0, 1)
        currentPointerX += (targetPointerX - currentPointerX) * lerpFactor
        currentPointerY += (targetPointerY - currentPointerY) * lerpFactor

        rootGroup.position.x = -currentPointerX * 0.22
        rootGroup.position.y = Math.sin(elapsed * 0.65) * 0.09 - currentPointerY * 0.16

        coreMesh.rotation.y = elapsed * 0.18
        shellMesh.rotation.y = -elapsed * 0.12
        shellMesh.rotation.z = Math.sin(elapsed * 0.25) * 0.12

        rings[0].rotation.z = elapsed * 0.22
        rings[1].rotation.z = -elapsed * 0.17
        rings[2].rotation.z = elapsed * 0.28

        particlesMesh.rotation.y = elapsed * 0.09 + currentPointerX * 0.08
        particlesMesh.rotation.x = currentPointerY * 0.06
      },
      onDispose() {
        if (!isLowSpecMobile && typeof window !== 'undefined') {
          window.removeEventListener('pointermove', handlePointerMove)
          window.removeEventListener('pointerleave', handlePointerLeave)
        }
      },
    }
  }

  return (
    <div
      aria-hidden="true"
      data-testid="auth-orb-canvas"
      className="pointer-events-none absolute inset-0 z-0 overflow-hidden select-none"
    >
      <WebGLSceneHost
        className="h-full w-full"
        setupScene={setupScene}
        createRenderer={createRenderer}
        maxDpr={1.5}
        alpha
        antialias={false}
        onReady={onReady}
        onFallback={onFallback}
        fallback={<IntelligenceOrb />}
      />
    </div>
  )
}
