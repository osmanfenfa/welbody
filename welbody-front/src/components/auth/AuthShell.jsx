import Logo from '../Logo'

// Full-screen dark navy backdrop with the teal waves, logo and title block
// shared by the sign-in and sign-up pages.
export default function AuthShell({ heading, children, footer }) {
  return (
    <div className="auth-screen relative min-h-screen overflow-hidden bg-[#020b26] text-white">
      <Backdrop />
      <main className="relative z-10 flex min-h-screen flex-col items-center justify-center px-5 py-12">
        <Logo tone="dark" className="h-20 w-auto sm:h-24" />
        <h1 className="mt-5 text-4xl font-extrabold tracking-tight sm:text-5xl">Welbody</h1>
        <span className="mt-5 h-1 w-14 rounded-full bg-[#1f8ff0]" />

        <section className="mt-9 w-full max-w-[530px]">
          {heading && <h2 className="mb-5 text-center text-xl font-bold">{heading}</h2>}
          {children}
        </section>

        {footer}
        <p className="mt-12 text-center text-sm text-[#93a7c7]">
          Welbody Hospital Management System &copy; {new Date().getFullYear()}
        </p>
      </main>
    </div>
  )
}

function Backdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0">
      {/* deep blue glow, top-left and bottom-left */}
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_10%_0%,#0b3fa0_0%,transparent_45%),radial-gradient(ellipse_at_0%_100%,#0846b8_0%,transparent_40%),radial-gradient(ellipse_at_100%_30%,#0b5a7a_0%,transparent_50%)]" />
      <svg className="absolute inset-0 h-full w-full" viewBox="0 0 1440 900" preserveAspectRatio="none">
        <defs>
          <linearGradient id="wTop" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#0d3a9c" stopOpacity="0.85" />
            <stop offset="1" stopColor="#04185a" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="wTeal" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#0a4d82" stopOpacity="0.55" />
            <stop offset="1" stopColor="#079aa3" stopOpacity="0.95" />
          </linearGradient>
          <linearGradient id="wTeal2" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#063f6e" stopOpacity="0.5" />
            <stop offset="1" stopColor="#0a8a9c" stopOpacity="0.75" />
          </linearGradient>
        </defs>
        {/* sweeping curve from the top-left */}
        <path d="M0 0 H360 C200 120 90 300 40 520 C20 620 10 760 0 900 Z" fill="url(#wTop)" />
        {/* teal waves rising on the right */}
        <path d="M1440 230 C1300 330 1180 520 1060 680 C980 790 900 860 820 900 H1440 Z" fill="url(#wTeal2)" />
        <path d="M1440 430 C1330 500 1240 620 1150 730 C1090 805 1030 860 980 900 H1440 Z" fill="url(#wTeal)" />
        <path d="M1440 0 V140 C1400 90 1380 40 1370 0 Z" fill="#0a6a86" fillOpacity="0.35" />
      </svg>
    </div>
  )
}

// A tall, rounded input with an icon on the left and an optional control on the right.
export function AuthField({ icon: Icon, right, ...props }) {
  return (
    <label className="auth-field flex h-14 items-center gap-3 rounded-xl border border-white/20 bg-[#0b1a3c]/80 px-5 transition focus-within:border-[#2fa9f6] focus-within:ring-2 focus-within:ring-[#2fa9f6]/30">
      {Icon && <Icon className="h-6 w-6 shrink-0 text-white/90" strokeWidth={2.2} aria-hidden="true" />}
      <input
        {...props}
        className="auth-input h-full min-w-0 flex-1 bg-transparent text-base text-white placeholder-[#7f93b5] focus:outline-none"
      />
      {right}
    </label>
  )
}

export function AuthDivider({ children }) {
  return (
    <div className="flex items-center gap-4 text-sm text-[#b6c4dc]">
      <span className="h-px flex-1 bg-white/20" />
      <span className="flex flex-wrap items-center justify-center gap-1.5 text-center">{children}</span>
      <span className="h-px flex-1 bg-white/20" />
    </div>
  )
}

export function AuthAlert({ tone = 'error', icon: Icon, children }) {
  const colors = tone === 'warn'
    ? 'border-amber-400/40 bg-amber-500/10 text-amber-100'
    : 'border-red-400/40 bg-red-500/10 text-red-100'
  return (
    <div role="alert" className={`mb-4 flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm ${colors}`}>
      {Icon && <Icon className="mt-0.5 h-4 w-4 shrink-0" />}
      <p>{children}</p>
    </div>
  )
}

export const authPrimaryBtn =
  'flex h-14 w-full items-center justify-center gap-3 rounded-xl bg-[#0a9bff] text-lg font-bold text-white shadow-lg shadow-[#0a9bff]/25 transition hover:bg-[#2aa8ff] focus:outline-none focus:ring-2 focus:ring-[#7cc8ff] focus:ring-offset-2 focus:ring-offset-[#04123a] disabled:cursor-not-allowed disabled:opacity-60'

export const authSecondaryBtn =
  'flex h-14 w-full items-center justify-center gap-3 rounded-xl border border-white/25 bg-white/5 text-base font-semibold text-white transition hover:border-[#2fa9f6] hover:bg-white/10 focus:outline-none focus:ring-2 focus:ring-[#2fa9f6]/40 disabled:opacity-60'

export const authLink = 'font-bold text-[#22b5ff] hover:text-[#6fd0ff] hover:underline'
