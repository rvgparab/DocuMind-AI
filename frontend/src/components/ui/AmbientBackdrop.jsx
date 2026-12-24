export function AmbientBackdrop({ intense = false }) {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden select-none"
    >
      {/* Subtle atmospheric cyber grid + intersection nodes */}
      <div
        className={`cyber-grid-bg absolute inset-0 ${intense ? 'opacity-80' : 'opacity-45'}`}
        style={{
          maskImage: 'radial-gradient(ellipse at 55% 32%, black 22%, transparent 80%)',
          WebkitMaskImage: 'radial-gradient(ellipse at 55% 32%, black 22%, transparent 80%)',
        }}
      />
      <div
        className={`cyber-grid-fine absolute inset-0 ${intense ? 'opacity-65' : 'opacity-30'}`}
        style={{
          maskImage: 'radial-gradient(ellipse at 55% 32%, black 18%, transparent 72%)',
          WebkitMaskImage: 'radial-gradient(ellipse at 55% 32%, black 18%, transparent 72%)',
        }}
      />

      {/* Deep ambient lighting horizon wash */}
      <div
        className="absolute inset-0"
        style={{
          background: intense
            ? 'radial-gradient(ellipse at 72% 45%, rgba(79, 70, 229, 0.16) 0%, rgba(14, 165, 233, 0.08) 38%, transparent 72%)'
            : 'radial-gradient(ellipse at 50% 0%, rgba(79, 70, 229, 0.12) 0%, transparent 65%)',
        }}
      />

      {/* Lightweight radial-gradient 3D orbs (GPU transform only, no heavy filter blur) */}
      <div
        className="animate-orb-slow absolute -left-32 -top-28 h-[34rem] w-[34rem] rounded-full"
        style={{
          background: intense
            ? 'radial-gradient(circle, rgba(99, 102, 241, 0.28) 0%, rgba(139, 92, 246, 0.12) 42%, transparent 72%)'
            : 'radial-gradient(circle, rgba(99, 102, 241, 0.18) 0%, rgba(139, 92, 246, 0.07) 42%, transparent 72%)',
        }}
      />

      <div
        className="animate-orb-reverse absolute -right-36 top-1/4 h-[32rem] w-[32rem] rounded-full"
        style={{
          background: intense
            ? 'radial-gradient(circle, rgba(34, 211, 238, 0.22) 0%, rgba(79, 70, 229, 0.1) 45%, transparent 72%)'
            : 'radial-gradient(circle, rgba(34, 211, 238, 0.14) 0%, rgba(79, 70, 229, 0.06) 45%, transparent 72%)',
        }}
      />

      <div
        className="animate-orb-slow absolute -bottom-40 left-1/3 h-[28rem] w-[28rem] rounded-full"
        style={{
          background:
            'radial-gradient(circle, rgba(139, 92, 246, 0.16) 0%, rgba(14, 165, 233, 0.06) 46%, transparent 72%)',
        }}
      />

      {/* Minimal ambient particles */}
      <span className="animate-twinkle absolute left-[18%] top-[22%] h-1.5 w-1.5 rounded-full bg-cyan-300/60" />
      <span
        className="animate-twinkle absolute right-[22%] top-[16%] h-1 w-1 rounded-full bg-violet-300/70"
        style={{ animationDelay: '1.4s' }}
      />
      <span
        className="animate-twinkle absolute left-[68%] bottom-[26%] h-1.5 w-1.5 rounded-full bg-indigo-300/50"
        style={{ animationDelay: '2.6s' }}
      />
      <span
        className="animate-twinkle absolute left-[12%] bottom-[18%] h-1 w-1 rounded-full bg-cyan-400/50"
        style={{ animationDelay: '3.2s' }}
      />
    </div>
  )
}
