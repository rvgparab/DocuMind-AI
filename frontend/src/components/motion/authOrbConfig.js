export const AUTH_ORB_DESKTOP_PARTICLES = 120
export const AUTH_ORB_MOBILE_PARTICLES = 60

/**
 * Deterministic geometry/particle budgets for AuthOrbCanvas on 8 GB RAM laptops.
 */
export function buildAuthOrbConfig({ isLowSpecMobile }) {
  return {
    particleCount: isLowSpecMobile ? AUTH_ORB_MOBILE_PARTICLES : AUTH_ORB_DESKTOP_PARTICLES,
    sphereSegments: isLowSpecMobile ? 28 : 42,
    ringTubularSegments: isLowSpecMobile ? 48 : 72,
  }
}
