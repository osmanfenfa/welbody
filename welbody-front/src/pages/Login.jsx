import { lazy, Suspense, useCallback, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { User, Lock, Eye, EyeOff, LogIn, QrCode, AlertCircle, WifiOff, Clock, Info } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'
import Modal from '../components/Modal'
import AuthShell, { AuthField, AuthDivider, AuthNotice, authPrimaryBtn, authSecondaryBtn, authLink } from '../components/auth/AuthShell'
import CardPasswordStep from '../components/auth/CardPasswordStep'
import MfaStep from '../components/auth/MfaStep'
import { needsPassword, cardHolderName } from '../utils/badge'
import { mfaChallenge } from '../utils/mfa'
import { LanguageSelect, useT } from '../i18n/I18nProvider'

// The QR reader is large: load it only when someone opens the scanner.
const BadgeScanner = lazy(() => import('../components/BadgeScanner'))

export default function Login() {
  const { login, loginWithBadge, signedOutReason, idleMinutes } = useAuth()
  const { t } = useT()
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: '', password: '' })
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState({ msg: '', type: 'error' })
  const [scanning, setScanning] = useState(false)
  const [badgeBusy, setBadgeBusy] = useState(false)
  // A valid card used on a device new to its owner: { code, name } until the password is given.
  const [cardStep, setCardStep] = useState(null)
  // Password accepted, second step needed: { setup, token, name }.
  const [mfa, setMfa] = useState(null)

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const done = () => navigate('/dashboard', { replace: true })

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError({ msg: '', type: 'error' })
    if (!form.username || !form.password) {
      setError({ msg: t('auth.enterBoth'), type: 'error' })
      return
    }
    setLoading(true)
    try {
      await login(form.username.trim(), form.password)
      done()
    } catch (err) {
      const challenge = mfaChallenge(err)
      if (challenge) { setMfa(challenge); setForm((f) => ({ ...f, password: '' })); return }
      if (!err.response) setError({ msg: t('common.serverDown'), type: 'network' })
      else if (err.response.status === 401) setError({ msg: t('auth.invalid'), type: 'error' })
      else {
        const detail = err.response?.data?.detail
        setError({ msg: typeof detail === 'string' ? detail : t('common.error'), type: 'error' })
      }
    } finally {
      setLoading(false)
    }
  }

  const handleBadge = useCallback(async (code) => {
    setBadgeBusy(true)
    try {
      await loginWithBadge(code)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setScanning(false)
      if (needsPassword(err)) {
        setCardStep({ code, name: cardHolderName(err) })
        return
      }
      setError({
        msg: err.response?.data?.detail || (err.response ? t('common.error') : t('common.serverDown')),
        type: err.response ? 'error' : 'network',
      })
    } finally { setBadgeBusy(false) }
  }, [loginWithBadge, navigate, t])

  if (mfa) {
    return (
      <AuthShell heading={mfa.setup ? t('mfa.setupHeading') : t('mfa.heading')}>
        <MfaStep challenge={mfa} onDone={done} onCancel={() => setMfa(null)} />
      </AuthShell>
    )
  }

  if (cardStep) {
    return (
      <AuthShell heading={t('auth.confirmItsYou')}>
        <CardPasswordStep
          name={cardStep.name}
          onSubmit={async (password) => {
            await loginWithBadge(cardStep.code, password)
            done()
          }}
          onCancel={() => setCardStep(null)}
        />
      </AuthShell>
    )
  }

  return (
    <AuthShell
      heading={t('auth.signInHeading')}
      footer={
        <div className="mt-7 w-full max-w-[530px] space-y-4">
          <AuthDivider>
            {t('auth.firstTime')} <Link to="/signup" className={authLink}>{t('auth.createAdmin')}</Link>
          </AuthDivider>
          <div className="flex justify-center"><LanguageSelect dark /></div>
        </div>
      }
    >
      {error.msg ? (
        <AuthNotice tone={error.type === 'network' ? 'warn' : 'error'} icon={error.type === 'network' ? WifiOff : AlertCircle}>
          {error.msg}
        </AuthNotice>
      ) : signedOutReason === 'idle' ? (
        <AuthNotice tone="warn" icon={Clock}>{t('auth.signedOutIdle', { minutes: idleMinutes })}</AuthNotice>
      ) : (
        <AuthNotice icon={Info}>{t('auth.loginInfo')}</AuthNotice>
      )}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <AuthField icon={User} type="text" label={t('auth.username')} placeholder={t('auth.usernameExample')}
          value={form.username} onChange={set('username')} autoComplete="username" autoFocus />
        <AuthField icon={Lock} type={showPassword ? 'text' : 'password'} label={t('auth.password')} placeholder={t('auth.passwordPlaceholder')}
          value={form.password} onChange={set('password')} autoComplete="current-password"
          right={
            <button type="button" onClick={() => setShowPassword((s) => !s)}
              className="rounded-md p-1 text-white/80 hover:text-white focus:outline-none focus:ring-2 focus:ring-[#2fa9f6]/50"
              aria-label={showPassword ? t('auth.hidePassword') : t('auth.showPassword')}>
              {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          } />

        <div className="pt-2">
          <button type="submit" disabled={loading} className={authPrimaryBtn}>
            {loading ? <LoadingSpinner size="sm" /> : <><LogIn className="h-6 w-6" /> {t('auth.signIn')}</>}
          </button>
        </div>
      </form>

      <div className="my-5"><AuthDivider>{t('auth.or')}</AuthDivider></div>

      <button type="button" className={authSecondaryBtn}
        onClick={() => { setError({ msg: '', type: 'error' }); setScanning(true) }}>
        <QrCode className="h-5 w-5 text-[#2fa9f6]" /> {t('auth.withCard')}
      </button>

      <Modal open={scanning} onClose={() => setScanning(false)} title={t('auth.scanCard')}>
        {scanning && <Suspense fallback={<LoadingSpinner />}><BadgeScanner onCode={handleBadge} busy={badgeBusy} /></Suspense>}
      </Modal>
    </AuthShell>
  )
}
