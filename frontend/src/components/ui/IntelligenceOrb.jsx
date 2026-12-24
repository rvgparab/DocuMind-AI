export function IntelligenceOrb() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-0 flex items-center justify-center overflow-hidden select-none"
    >
      <div
        className="orb-parallax-wrapper relative flex h-[28rem] w-[28rem] items-center justify-center sm:h-[34rem] sm:w-[34rem]"
      >
        {/* Layered atmospheric halo behind the sphere */}
        <div
          className="animate-orb-slow absolute inset-0 rounded-full opacity-90"
          style={{
            background:
              'radial-gradient(circle at 48% 46%, rgba(34, 211, 238, 0.22) 0%, rgba(99, 102, 241, 0.2) 34%, rgba(139, 92, 246, 0.1) 58%, transparent 74%)',
          }}
        />

        {/* Secondary warm-violet counter glow */}
        <div
          className="animate-orb-reverse absolute -right-10 -top-6 h-72 w-72 rounded-full opacity-75"
          style={{
            background:
              'radial-gradient(circle, rgba(168, 85, 247, 0.24) 0%, rgba(79, 70, 229, 0.08) 52%, transparent 74%)',
          }}
        />

        {/* 3D Orbital Ring 1 */}
        <div className="orb-ring-tilt-1 absolute h-[21rem] w-[21rem] rounded-full border border-cyan-300/20 sm:h-[25rem] sm:w-[25rem]">
          <div className="orb-spin-slow relative h-full w-full rounded-full">
            <span className="absolute -top-1 left-1/2 h-2 w-2 -translate-x-1/2 rounded-full bg-cyan-300 shadow-[0_0_12px_rgba(34,211,238,0.95)]" />
            <span className="absolute -bottom-1 left-1/3 h-1.5 w-1.5 rounded-full bg-indigo-300/80 shadow-[0_0_8px_rgba(165,180,252,0.8)]" />
          </div>
        </div>

        {/* 3D Orbital Ring 2 */}
        <div className="orb-ring-tilt-2 absolute h-[18rem] w-[18rem] rounded-full border border-violet-300/20 sm:h-[21.5rem] sm:w-[21.5rem]">
          <div className="orb-spin-reverse relative h-full w-full rounded-full">
            <span className="absolute right-0 top-1/2 h-2 w-2 translate-x-1/2 -translate-y-1/2 rounded-full bg-violet-300 shadow-[0_0_12px_rgba(196,181,253,0.95)]" />
          </div>
        </div>

        {/* 3D Orbital Ring 3 (inner equatorial arc) */}
        <div className="orb-ring-tilt-3 absolute h-[14.5rem] w-[14.5rem] rounded-full border border-indigo-300/25 sm:h-[17rem] sm:w-[17rem]">
          <div className="orb-spin-medium relative h-full w-full rounded-full">
            <span className="absolute left-0 top-1/3 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-cyan-200/90 shadow-[0_0_10px_rgba(34,211,238,0.9)]" />
          </div>
        </div>

        {/* Spherical Energy Core */}
        <div
          className="orb-core-float relative h-44 w-44 rounded-full sm:h-52 sm:w-52"
          style={{
            background:
              'radial-gradient(circle at 34% 30%, rgba(224, 242, 254, 0.72) 0%, rgba(34, 211, 238, 0.55) 18%, rgba(99, 102, 241, 0.58) 46%, rgba(109, 40, 217, 0.45) 72%, rgba(15, 23, 42, 0.25) 100%)',
            boxShadow:
              'inset -16px -18px 34px rgba(15, 23, 42, 0.75), inset 10px 10px 26px rgba(165, 243, 252, 0.35), 0 0 60px -12px rgba(99, 102, 241, 0.65), 0 0 90px -20px rgba(34, 211, 238, 0.45)',
          }}
        >
          {/* Specular core inner veil */}
          <div
            className="orb-spin-slow absolute inset-3 rounded-full opacity-55"
            style={{
              background:
                'conic-gradient(from 40deg, transparent 0deg, rgba(34, 211, 238, 0.45) 75deg, transparent 150deg, rgba(167, 139, 250, 0.4) 240deg, transparent 360deg)',
            }}
          />
        </div>

        {/* Ambient floating particles around the orb */}
        <span className="animate-twinkle absolute left-10 top-20 h-1.5 w-1.5 rounded-full bg-cyan-300/80 shadow-[0_0_8px_rgba(34,211,238,0.8)]" />
        <span
          className="animate-twinkle absolute right-14 top-16 h-1 w-1 rounded-full bg-violet-300/85"
          style={{ animationDelay: '1.1s' }}
        />
        <span
          className="animate-twinkle absolute bottom-20 left-16 h-1 w-1 rounded-full bg-indigo-300/80"
          style={{ animationDelay: '2.2s' }}
        />
        <span
          className="animate-twinkle absolute bottom-14 right-12 h-1.5 w-1.5 rounded-full bg-cyan-200/75"
          style={{ animationDelay: '3.1s' }}
        />
        <span
          className="animate-twinkle absolute right-6 top-1/2 h-1 w-1 rounded-full bg-violet-200/75"
          style={{ animationDelay: '1.8s' }}
        />
      </div>
    </div>
  )
}
