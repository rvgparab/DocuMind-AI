import { AmbientBackdrop } from '../ui/AmbientBackdrop'
import { GrainOverlay } from './GrainOverlay'
import { buildLandingSceneConfig } from './landingNeuralConfig'
import { WebGLSceneHost } from './WebGLSceneHost'

const AURORA_VERTEX_SHADER = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = vec4(position.xy, 0.0, 1.0);
  }
`

const AURORA_FRAGMENT_SHADER = `
  uniform float uTime;
  uniform vec2 uPointer;
  varying vec2 vUv;

  void main() {
    vec2 uv = vUv;
    vec2 shift = uPointer * 0.045;

    float waveA = sin((uv.x + shift.x) * 3.1 + uTime * 0.16) * cos((uv.y - shift.y) * 2.4 - uTime * 0.11);
    float waveB = sin((uv.x - uv.y) * 2.6 - uTime * 0.13 + shift.y * 2.0);
    float glowField = clamp(0.5 + 0.35 * waveA + 0.25 * waveB, 0.0, 1.0);

    vec3 deepNavy = vec3(0.020, 0.031, 0.086);
    vec3 indigoWash = vec3(0.110, 0.105, 0.310);
    vec3 violetWash = vec3(0.175, 0.095, 0.340);
    vec3 cyanAccent = vec3(0.045, 0.220, 0.320);

    float upperRightMask = smoothstep(0.08, 0.92, uv.x * 0.65 + (1.0 - uv.y) * 0.45);
    float lowerLeftMask = smoothstep(0.0, 0.85, (1.0 - uv.x) * 0.55 + uv.y * 0.5);

    vec3 col = deepNavy;
    col = mix(col, indigoWash, 0.38 * glowField);
    col = mix(col, violetWash, 0.22 * lowerLeftMask * (0.5 + 0.5 * waveB));
    col += cyanAccent * (0.28 * upperRightMask * smoothstep(0.35, 0.95, glowField));

    float vignette = smoothstep(1.15, 0.25, distance(uv, vec2(0.5, 0.46)));
    col *= mix(0.68, 1.0, vignette);

    gl_FragColor = vec4(col, 0.92);
  }
`

const NODE_VERTEX_SHADER = `
  attribute float aSize;
  attribute vec3 aColor;
  attribute float aPhase;
  uniform float uTime;
  uniform float uPixelRatio;
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vColor = aColor;
    vAlpha = 0.58 + 0.34 * sin(uTime * 0.9 + aPhase);
    vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
    float perspectiveScale = clamp(18.0 / max(-mvPosition.z, 4.0), 0.75, 2.6);
    gl_PointSize = aSize * uPixelRatio * perspectiveScale;
    gl_Position = projectionMatrix * mvPosition;
  }
`

const NODE_FRAGMENT_SHADER = `
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vec2 centered = gl_PointCoord - vec2(0.5);
    float dist = length(centered);
    if (dist > 0.5) {
      discard;
    }

    float core = smoothstep(0.5, 0.08, dist);
    float hotCenter = smoothstep(0.24, 0.0, dist) * 0.45;
    gl_FragColor = vec4(vColor + vec3(hotCenter * 0.25), (core * 0.72 + hotCenter) * vAlpha);
  }
`

/**
 * Lazy-loaded Three.js neural-lattice + GLSL aurora scene for LandingPage.
 * Reuses WebGLSceneHost for DPR<=1.5 capping, pause-on-hidden, and disposal.
 */
export function LandingNeuralCanvas({ createRenderer, onReady, onFallback }) {
  function setupScene({ three, width, height, dpr, isLowSpecMobile }) {
    if (!three) {
      throw new Error('Three.js runtime module was not loaded')
    }

    const { particleCount, maxEdges, edgeHubCount } = buildLandingSceneConfig({ isLowSpecMobile })

    const scene = new three.Scene()
    const camera = new three.PerspectiveCamera(48, width / Math.max(height, 1), 0.1, 60)
    camera.position.set(0, 0, 15.5)

    // 1. Procedural GLSL fluid aurora backdrop quad.
    const backdropGeo = new three.PlaneGeometry(2, 2)
    const backdropUniforms = {
      uTime: { value: 0 },
      uPointer: { value: new three.Vector2(0, 0) },
    }
    const backdropMat = new three.ShaderMaterial({
      vertexShader: AURORA_VERTEX_SHADER,
      fragmentShader: AURORA_FRAGMENT_SHADER,
      uniforms: backdropUniforms,
      depthWrite: false,
      depthTest: false,
      transparent: true,
    })
    const backdropMesh = new three.Mesh(backdropGeo, backdropMat)
    backdropMesh.frustumCulled = false
    backdropMesh.renderOrder = -10
    scene.add(backdropMesh)

    // 2. Neural lattice container for subtle desktop pointer parallax.
    const networkGroup = new three.Group()
    scene.add(networkGroup)

    const palette = [
      new three.Color('#818cf8'), // Indigo
      new three.Color('#a78bfa'), // Violet
      new three.Color('#22d3ee'), // Cyan
    ]

    const boundsX = 11.5
    const boundsY = 6.8
    const boundsZ = 5.0

    const positions = new Float32Array(particleCount * 3)
    const velocities = new Float32Array(particleCount * 3)
    const colors = new Float32Array(particleCount * 3)
    const sizes = new Float32Array(particleCount)
    const phases = new Float32Array(particleCount)

    for (let i = 0; i < particleCount; i += 1) {
      const i3 = i * 3
      positions[i3] = (Math.random() - 0.5) * boundsX * 2
      positions[i3 + 1] = (Math.random() - 0.5) * boundsY * 2
      positions[i3 + 2] = (Math.random() - 0.5) * boundsZ * 2

      velocities[i3] = (Math.random() - 0.5) * 0.24
      velocities[i3 + 1] = (Math.random() - 0.5) * 0.18
      velocities[i3 + 2] = (Math.random() - 0.5) * 0.12

      const tone = palette[i % palette.length]
      colors[i3] = tone.r
      colors[i3 + 1] = tone.g
      colors[i3 + 2] = tone.b

      sizes[i] = 2.6 + Math.random() * 3.4
      phases[i] = Math.random() * Math.PI * 2
    }

    const pointsGeo = new three.BufferGeometry()
    const positionAttr = new three.BufferAttribute(positions, 3)
    pointsGeo.setAttribute('position', positionAttr)
    pointsGeo.setAttribute('aColor', new three.BufferAttribute(colors, 3))
    pointsGeo.setAttribute('aSize', new three.BufferAttribute(sizes, 1))
    pointsGeo.setAttribute('aPhase', new three.BufferAttribute(phases, 1))

    const pointsUniforms = {
      uTime: { value: 0 },
      uPixelRatio: { value: dpr },
    }
    const pointsMat = new three.ShaderMaterial({
      vertexShader: NODE_VERTEX_SHADER,
      fragmentShader: NODE_FRAGMENT_SHADER,
      uniforms: pointsUniforms,
      transparent: true,
      depthWrite: false,
      blending: three.AdditiveBlending,
    })

    const pointsMesh = new three.Points(pointsGeo, pointsMat)
    networkGroup.add(pointsMesh)

    // 3. Pre-allocated buffer for <= 120 connecting neural edges (zero loop allocations).
    const maxEdgeVertices = maxEdges * 2
    const edgePositions = new Float32Array(maxEdgeVertices * 3)
    const edgeColors = new Float32Array(maxEdgeVertices * 3)

    const edgeGeo = new three.BufferGeometry()
    const edgePosAttr = new three.BufferAttribute(edgePositions, 3)
    const edgeColorAttr = new three.BufferAttribute(edgeColors, 3)
    edgeGeo.setAttribute('position', edgePosAttr)
    edgeGeo.setAttribute('color', edgeColorAttr)
    edgeGeo.setDrawRange(0, 0)

    const edgeMat = new three.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.24,
      blending: three.AdditiveBlending,
      depthWrite: false,
    })
    const edgeLines = new three.LineSegments(edgeGeo, edgeMat)
    networkGroup.add(edgeLines)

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

    const maxConnectionDist = isLowSpecMobile ? 3.2 : 3.45
    const maxConnectionDistSq = maxConnectionDist * maxConnectionDist

    return {
      scene,
      camera,
      onResize(nextWidth, nextHeight, nextDpr) {
        camera.aspect = nextWidth / Math.max(nextHeight, 1)
        camera.updateProjectionMatrix()
        pointsUniforms.uPixelRatio.value = nextDpr
      },
      onFrame({ dt, elapsed }) {
        backdropUniforms.uTime.value = elapsed
        pointsUniforms.uTime.value = elapsed

        const lerpFactor = Math.min(dt * 3.0, 1)
        currentPointerX += (targetPointerX - currentPointerX) * lerpFactor
        currentPointerY += (targetPointerY - currentPointerY) * lerpFactor

        backdropUniforms.uPointer.value.set(currentPointerX, currentPointerY)
        networkGroup.rotation.y = currentPointerX * 0.08 + Math.sin(elapsed * 0.08) * 0.04
        networkGroup.rotation.x = currentPointerY * 0.05 + Math.cos(elapsed * 0.07) * 0.025

        for (let i = 0; i < particleCount; i += 1) {
          const i3 = i * 3
          positions[i3] += velocities[i3] * dt
          positions[i3 + 1] += velocities[i3 + 1] * dt
          positions[i3 + 2] += velocities[i3 + 2] * dt

          if (positions[i3] > boundsX) positions[i3] = -boundsX
          else if (positions[i3] < -boundsX) positions[i3] = boundsX

          if (positions[i3 + 1] > boundsY) positions[i3 + 1] = -boundsY
          else if (positions[i3 + 1] < -boundsY) positions[i3 + 1] = boundsY

          if (positions[i3 + 2] > boundsZ) positions[i3 + 2] = -boundsZ
          else if (positions[i3 + 2] < -boundsZ) positions[i3 + 2] = boundsZ
        }
        positionAttr.needsUpdate = true

        // Update bounded neural connection segments from hub nodes.
        let edgeCount = 0
        for (let a = 0; a < edgeHubCount && edgeCount < maxEdges; a += 1) {
          const a3 = a * 3
          const ax = positions[a3]
          const ay = positions[a3 + 1]
          const az = positions[a3 + 2]

          for (let b = a + 1; b < edgeHubCount && edgeCount < maxEdges; b += 1) {
            const b3 = b * 3
            const dx = ax - positions[b3]
            const dy = ay - positions[b3 + 1]
            const dz = az - positions[b3 + 2]
            const distSq = dx * dx + dy * dy + dz * dz

            if (distSq < maxConnectionDistSq) {
              const strength = 1 - Math.sqrt(distSq) / maxConnectionDist
              const vIndex = edgeCount * 6

              edgePositions[vIndex] = ax
              edgePositions[vIndex + 1] = ay
              edgePositions[vIndex + 2] = az
              edgePositions[vIndex + 3] = positions[b3]
              edgePositions[vIndex + 4] = positions[b3 + 1]
              edgePositions[vIndex + 5] = positions[b3 + 2]

              edgeColors[vIndex] = 0.25 * strength
              edgeColors[vIndex + 1] = 0.65 * strength
              edgeColors[vIndex + 2] = 0.95 * strength
              edgeColors[vIndex + 3] = 0.56 * strength
              edgeColors[vIndex + 4] = 0.42 * strength
              edgeColors[vIndex + 5] = 0.96 * strength

              edgeCount += 1
            }
          }
        }

        edgeGeo.setDrawRange(0, edgeCount * 2)
        edgePosAttr.needsUpdate = true
        edgeColorAttr.needsUpdate = true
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
      data-testid="landing-neural-canvas"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none"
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
        fallback={<AmbientBackdrop intense />}
      />
      <div
        className="cyber-grid-bg pointer-events-none absolute inset-0 opacity-35"
        style={{
          maskImage: 'radial-gradient(ellipse at 55% 32%, black 20%, transparent 78%)',
          WebkitMaskImage: 'radial-gradient(ellipse at 55% 32%, black 20%, transparent 78%)',
        }}
      />
      <GrainOverlay opacity={0.032} />
    </div>
  )
}
