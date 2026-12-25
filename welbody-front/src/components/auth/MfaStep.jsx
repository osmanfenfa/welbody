import { useEffect, useState } from 'react'
import { AlertCircle, KeyRound, ShieldCheck, Copy, Check } from 'lucide-react'
import LoadingSpinner from '../LoadingSpinner'
import { AuthField, AuthNotice, authPrimaryBtn, authSecondaryBtn } from './AuthShell'
import { mfaSetup, mfaEnable } from '../../api/auth'
import { useAuth } from '../../contexts/AuthContext'
import { useT } from '../../i18n/I18nProvider'

// The second sign-in step for accounts with two-step sign-in (all admins).
// challenge = { setup, token, name } from utils/mfa.js; onDone runs once signed in.
export default function MfaStep({ challenge, onDone, onCancel }) {
  return challenge.setup
    ? <Setup challenge={challenge} onDone={onDone} onCancel={onCancel} />
    : <Verify challenge={challenge} onDone={onDone} onCancel={onCancel} />
}

function errorText(err, t) {
  const status = err.response?.status
  const detail = err.response?.data?.detail
  if (!err.response) return t('common.serverDown')
  if (status === 401) return typeof detail === 'string' && detail.includes('expired') ? t('mfa.expired') : t('mfa.badCode')
  return typeof detail === 'string' ? detail : t('common.error')
}

function CodeInput({ value, onChange, recovery, t }) {
  return (
    <AuthField icon={KeyRound} value={value} onChange={(e) => onChange(e.target.value)} autoFocus
      inputMode={recovery ? 'text' : 'numeric'} autoComplete="one-time-code" maxLength={recovery ? 14 : 6}
      placeholder={recovery ? 'xxxx-xxxx-xxxx' : '123456'} aria-label={recovery ? t('mfa.recoveryCode') : t('mfa.code')}
      pattern={recovery ? undefined : '[0-9]*'} />
  )
}

function Verify({ challenge, onDone, onCancel }) {
  const { t } = useT()
  const { verifyMfa } = useAuth()
  const [code, setCode] = useState('')
  const [recovery, setRecovery] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    if (!code.trim()) return
    setBusy(true); setError('')
    try { await verifyMfa(challenge.token, code.trim()); onDone() }
    catch (err) { setError(errorText(err, t)); setCode('') }
    finally { setBusy(false) }
  }

  return (
    <form onSubmit={submit} className="space-y-[var(--auth-gap)]" noValidate>
      <p className="text-center text-sm text-[#b6c4dc]">{recovery ? t('mfa.recoveryCode') : t('mfa.enterCode')}</p>
      <AuthNotice tone="error" icon={AlertCircle}>{error}</AuthNotice>
      <CodeInput value={code} onChange={setCode} recovery={recovery} t={t} />
      <button type="submit" disabled={busy || !code.trim()} className={authPrimaryBtn}>
        {busy ? <LoadingSpinner size="sm" /> : <><ShieldCheck className="h-6 w-6" /> {t('mfa.verify')}</>}
      </button>
      <div className="flex items-center justify-between text-sm">
        <button type="button" onClick={() => { setRecovery((r) => !r); setCode(''); setError('') }}
          className="text-[#2fa9f6] hover:underline">{recovery ? t('mfa.useApp') : t('mfa.useRecovery')}</button>
        <button type="button" onClick={onCancel} className="text-[#b6c4dc] hover:text-white">{t('common.back')}</button>
      </div>
    </form>
  )
}

// Each request makes a new secret on the server and cancels the one before it. Ask once per
// sign-in, so the key on the screen is always the one the server checks the code against.
let asked = { token: null, reply: null }
function setupOnce(token) {
  if (asked.token !== token) {
    const reply = mfaSetup(token)
    asked = { token, reply }
    reply.catch(() => { if (asked.reply === reply) asked = { token: null, reply: null } })
  }
  return asked.reply
}

function Setup({ challenge, onDone, onCancel }) {
  const { t } = useT()
  const { startSession } = useAuth()
  const [setup, setSetup] = useState(null)
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [signedIn, setSignedIn] = useState(null) // reply with recovery codes, until acknowledged

  useEffect(() => {
    let live = true
    setupOnce(challenge.token)
      .then(({ data }) => { if (live) setSetup(data) })
      .catch((err) => { if (live) setError(errorText(err, t)) })
    return () => { live = false }
  }, [challenge.token, t])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try { const { data } = await mfaEnable(challenge.token, code.trim()); setSignedIn(data) }
    catch (err) { setError(errorText(err, t)); setCode('') }
    finally { setBusy(false) }
  }

  if (signedIn) {
    return <RecoveryCodes codes={signedIn.recovery_codes || []} onDone={() => { startSession(signedIn); onDone() }} />
  }

  // The QR image is an SVG made by our API; shown through <img> so it can never run script.
  const qr = setup?.qr_svg ? `data:image/svg+xml;charset=utf-8,${encodeURIComponent(setup.qr_svg)}` : null
  return (
    <form onSubmit={submit} className="space-y-[var(--auth-gap)]" noValidate>
      <AuthNotice tone="error" icon={AlertCircle}>{error}</AuthNotice>
      <ol className="space-y-1 text-sm text-[#d6e6fb]">
        <li>{t('mfa.setupStep1')}</li>
        <li>{t('mfa.setupStep2')}</li>
      </ol>
      <div className="flex justify-center">
        {/* Same size while loading, so nothing below it moves. */}
        {qr ? <img src={qr} alt="QR code" className="h-[clamp(9rem,24svh,12.5rem)] w-[clamp(9rem,24svh,12.5rem)] rounded-xl bg-white p-2" />
          : <div className="flex h-[clamp(9rem,24svh,12.5rem)] w-[clamp(9rem,24svh,12.5rem)] items-center justify-center">{!error && <LoadingSpinner />}</div>}
      </div>
      <div className="text-center text-xs text-[#93a7c7]">
        {t('mfa.cantScan')}
        <code className="mt-1 block h-10 break-all rounded bg-[#0b1a3c] px-2 font-mono text-sm leading-5 text-white select-all">{setup?.secret}</code>
      </div>
      <p className="text-sm text-[#d6e6fb]">{t('mfa.setupStep3')}</p>
      <CodeInput value={code} onChange={setCode} t={t} />
      <button type="submit" disabled={busy || code.trim().length !== 6 || !setup} className={authPrimaryBtn}>
        {busy ? <LoadingSpinner size="sm" /> : <><ShieldCheck className="h-6 w-6" /> {t('mfa.turnOn')}</>}
      </button>
      <button type="button" onClick={onCancel} className={authSecondaryBtn}>{t('common.back')}</button>
    </form>
  )
}

function RecoveryCodes({ codes, onDone }) {
  const { t } = useT()
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(codes.join('\n')); setCopied(true) } catch { /* select manually */ }
  }
  return (
    <div className="space-y-[var(--auth-gap)]">
      <h3 className="text-center text-lg font-bold">{t('mfa.saveCodes')}</h3>
      <p className="text-center text-sm text-[#b6c4dc]">{t('mfa.saveCodesNote')}</p>
      <ul className="grid grid-cols-2 gap-2 rounded-xl bg-[#0b1a3c] p-4 font-mono text-sm select-all">
        {codes.map((c) => <li key={c}>{c}</li>)}
      </ul>
      <button type="button" onClick={copy} className={authSecondaryBtn}>
        {copied ? <><Check className="h-5 w-5" /> {t('mfa.copied')}</> : <><Copy className="h-5 w-5" /> {t('mfa.copy')}</>}
      </button>
      <button type="button" onClick={onDone} className={authPrimaryBtn}>{t('mfa.saved')}</button>
    </div>
  )
}
