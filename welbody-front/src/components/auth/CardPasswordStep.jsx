import { useState } from 'react'
import { Lock, Eye, EyeOff, ShieldCheck, AlertCircle, LogIn } from 'lucide-react'
import LoadingSpinner from '../LoadingSpinner'
import { AuthField, AuthNotice, authPrimaryBtn, authSecondaryBtn } from './AuthShell'

// Shown when an ID card is used on a device its owner has not signed in on before:
// the card is valid, but the password is needed once to trust this device.
export default function CardPasswordStep({ name, onSubmit, onCancel, cancelLabel = 'Use another card' }) {
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    if (!password) { setError('Enter your password.'); return }
    setBusy(true); setError('')
    try {
      await onSubmit(password)
    } catch (err) {
      const status = err.response?.status
      const detail = err.response?.data?.detail
      setError(
        status === 401 ? 'Incorrect password.'
          : typeof detail === 'string' ? detail
            : err.response ? 'Could not sign in. Try again.' : 'Cannot reach the server.',
      )
      setPassword('')
    } finally { setBusy(false) }
  }

  return (
    <div>
      <div className="mb-[var(--auth-gap)] flex items-start gap-3 rounded-xl border border-[#2fa9f6]/40 bg-[#2fa9f6]/10 px-4 py-3">
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#2fa9f6]" />
        <div className="text-sm text-[#d6e6fb]">
          <p className="font-semibold text-white">Welcome{name ? `, ${name}` : ''}</p>
          <p className="mt-0.5">This device is new for your ID card. Enter your password once, and next time the card alone will sign you in here.</p>
        </div>
      </div>

      <AuthNotice tone="error" icon={AlertCircle}>{error}</AuthNotice>

      <form onSubmit={submit} className="space-y-[var(--auth-gap)]" noValidate>
        <AuthField icon={Lock} type={show ? 'text' : 'password'} placeholder="Password" aria-label="Password"
          value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" autoFocus
          right={
            <button type="button" onClick={() => setShow(s => !s)}
              className="rounded-md p-1 text-white/80 hover:text-white focus:outline-none focus:ring-2 focus:ring-[#2fa9f6]/50"
              aria-label={show ? 'Hide password' : 'Show password'}>
              {show ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          } />
        <button type="submit" disabled={busy} className={authPrimaryBtn}>
          {busy ? <LoadingSpinner size="sm" /> : <><LogIn className="h-6 w-6" /> Continue</>}
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className={authSecondaryBtn}>{cancelLabel}</button>
      </form>
    </div>
  )
}

