import Logo from '../Logo'

// Full-screen dark navy backdrop with the teal waves, logo and title block
// shared by the sign-in and sign-up pages.
// The screen is fixed to the window and sized from its height (see .auth-screen in index.css),
// so everything fits and nothing moves when a message appears or the page changes. The logo
// sits in the same place on every one of these screens. Only a window too small for the
// content (a phone held sideways) scrolls, inside this box. `compact`: logo and name on one
// line, for the tall two-step setup.
export default function AuthShell({ heading, children, footer, wide = false, compact = false }) {
  const width = wide ? 'max-w-[530px] sm:max-w-[680px]' : 'max-w-[530px]'
  return (
    <div className="auth-screen fixed inset-0 overflow-y-auto overscroll-none bg-[#020b26] text-white">
      <Backdrop />
      <main className="relative z-10 flex min-h-full flex-col items-center px-4 pb-2 pt-[calc(var(--auth-top)+3.375rem+var(--auth-gap))] sm:px-5">
        <div className={`auth-head ${compact ? 'auth-head-row' : ''}`}>
          <Logo tone="dark" className="auth-head-logo" />
          <h1 className="auth-head-title">Welbody</h1>
          <span className="auth-head-bar h-1 w-14 rounded-full bg-[#1f8ff0]" />
        </div>

        <section className={`mt-[calc(var(--auth-gap)*1.2)] w-full ${width}`}>
          {heading && <h2 className="mb-[var(--auth-gap)] text-center text-lg font-bold leading-6 sm:text-xl sm:leading-6">{heading}</h2>}
          {children}
        </section>

        {footer && <div className={`mt-[calc(var(--auth-gap)*1.2)] w-full space-y-[var(--auth-gap)] ${width}`}>{footer}</div>}
        <p className="auth-copyright mt-auto pt-[var(--auth-gap)] text-center text-xs leading-4 text-[#93a7c7]">
          Welbody &copy; {new Date().getFullYear()}
        </p>
      </main>
    </div>
  )
}

function Backdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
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
// With `label`, the field's name stays visible above it (the placeholder then shows an example).
// `half`: shares its row with another field on phones, so the icon is left out there to make room.
export function AuthField({ icon: Icon, right, label, half = false, className = '', ...props }) {
  const box = (
    <span className="auth-field flex h-[var(--auth-h)] items-center gap-2 rounded-xl border border-white/20 bg-[#0b1a3c]/80 px-3 transition-colors sm:gap-3 sm:px-4 focus-within:border-[#2fa9f6] focus-within:ring-2 focus-within:ring-[#2fa9f6]/30">
      {Icon && <Icon className={`h-5 w-5 shrink-0 text-white/90 ${half ? 'hidden sm:block' : ''}`} strokeWidth={2.2} aria-hidden="true" />}
      <input
        aria-label={label}
        {...props}
        className="auth-input h-full min-w-0 flex-1 bg-transparent text-base text-white placeholder-[#7f93b5] placeholder:text-sm placeholder:text-ellipsis focus:outline-none"
      />
      {right}
    </span>
  )
  return (
    <label className={`block min-w-0 ${className}`}>
      {label && <span className="mb-0.5 block truncate px-1 text-[13px] font-semibold leading-4 sm:mb-1 sm:text-sm sm:leading-5 text-[#c9d6ec]">{label}</span>}
      {box}
    </label>
  )
}

export function AuthDivider({ children }) {
  return (
    <div className="flex items-center gap-3 text-sm leading-5 text-[#b6c4dc]">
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

// A message, shown in the space AuthShell keeps free above the logo. It is placed over the page,
// so nothing jumps when it appears and no gap is left in the form when there is none.
export function AuthNotice({ tone = 'info', icon: Icon, children }) {
  if (!children) return null
  const colors = tone === 'warn' ? 'border-amber-400/40 bg-amber-500/10 text-amber-100'
    : tone === 'error' ? 'border-red-400/40 bg-red-500/10 text-red-100'
    : 'border-white/10 bg-white/5 text-[#b6c4dc]'
  return (
    <div role={tone === 'info' ? 'status' : 'alert'} aria-live="polite"
      className={`absolute inset-x-4 top-[var(--auth-top)] mx-auto flex h-[3.375rem] max-w-[530px] items-center gap-2.5 overflow-hidden rounded-xl border px-3 text-[13px] leading-4 sm:px-4 ${colors}`}>
      {Icon && <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />}
      <p className="line-clamp-3" title={typeof children === 'string' ? children : undefined}>{children}</p>
    </div>
  )
}

export const authPrimaryBtn =
  'flex h-[var(--auth-h)] w-full items-center justify-center gap-3 rounded-xl bg-[#0a9bff] text-lg font-bold text-white shadow-lg shadow-[#0a9bff]/25 transition-colors hover:bg-[#2aa8ff] focus:outline-none focus:ring-2 focus:ring-[#7cc8ff] focus:ring-offset-2 focus:ring-offset-[#04123a] disabled:cursor-not-allowed disabled:opacity-60'

export const authSecondaryBtn =
  'flex h-[var(--auth-h)] w-full items-center justify-center gap-3 rounded-xl border border-white/25 bg-white/5 text-base font-semibold text-white transition-colors hover:border-[#2fa9f6] hover:bg-white/10 focus:outline-none focus:ring-2 focus:ring-[#2fa9f6]/40 disabled:opacity-60'

export const authLink = 'font-bold text-[#22b5ff] hover:text-[#6fd0ff] hover:underline'
