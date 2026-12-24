export const MAX_DESKTOP_PARTICLES = 800
export const MAX_MOBILE_PARTICLES = 250
export const MAX_CONNECTION_EDGES = 120

const DESKTOP_PARTICLE_COUNT = 520
const MOBILE_PARTICLE_COUNT = 200
const DESKTOP_EDGE_HUBS = 72
const MOBILE_EDGE_HUBS = 36
const MOBILE_MAX_EDGES = 48

/**
 * Deterministic scene configuration builder capped for 8 GB RAM / CPU-first hardware.
 */
export function buildLandingSceneConfig({ isLowSpecMobile }) {
  const particleCount = Math.min(
    isLowSpecMobile ? MOBILE_PARTICLE_COUNT : DESKTOP_PARTICLE_COUNT,
    isLowSpecMobile ? MAX_MOBILE_PARTICLES : MAX_DESKTOP_PARTICLES,
  )
  const maxEdges = Math.min(
    isLowSpecMobile ? MOBILE_MAX_EDGES : MAX_CONNECTION_EDGES,
    MAX_CONNECTION_EDGES,
  )
  const edgeHubCount = Math.min(
    isLowSpecMobile ? MOBILE_EDGE_HUBS : DESKTOP_EDGE_HUBS,
    particleCount,
  )

  return {
    particleCount,
    maxEdges,
    edgeHubCount,
  }
}
