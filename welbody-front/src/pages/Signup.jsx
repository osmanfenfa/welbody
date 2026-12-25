import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Building2, User, AtSign, Mail, Lock, Eye, EyeOff, UserPlus, AlertCircle } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'
import AuthShell, { AuthField, AuthDivider, AuthNotice, authPrimaryBtn, authLink } from '../components/auth/AuthShell'
import MfaStep from '../components/auth/MfaStep'
import EmailCodeStep from '../components/auth/EmailCodeStep'
import { signupEmailCode } from '../api/auth'
import { mfaChallenge } from '../utils/mfa'
import { LanguageSelect, useT } from '../i18n/I18nProvider'

function Reveal({ shown, onToggle }) {
  const { t } = useT()
  return (
    <button type="button" onClick={onToggle}
      className="rounded-md p-1 text-white/80 hover:text-white focus:outline-none focus:ring-2 focus:ring-[#2fa9f6]/50"
      aria-label={shown ? t('auth.hidePassword') : t('auth.showPassword')}>
      {shown ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
    </button>
  )
}

export default function Signup() {
  const { signup } = useAuth()
  const { t } = useT()
  const navigate = useNavigate()
  const [mfa, setMfa] = useState(null)
  const [pending, setPending] = useState(false)
  // Set once a code was emailed: what goes with that code when the account is created.
  const [emailToken, setEmailToken] = useState(null)
  const [form, setForm] = useState({
    hospital_name: '', full_name: '', username: '', email: '', password: '', confirm_password: '',
  })
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const validate = () => {
    if (!form.hospital_name.trim()) return t('auth.required', { field: t('auth.hospitalName') })
    if (!form.full_name.trim())     return t('auth.required', { field: t('auth.fullName') })
    if (form.username.trim().length < 3) return t('auth.required', { field: t('auth.username') })
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) return t('auth.emailInvalid')
    if (form.password.length < 10)  return t('auth.passwordShort')
    if (form.password !== form.confirm_password) return t('auth.passwordsDiffer')
    return null
  }

  const details = () => ({
    hospital_name: form.hospital_name.trim(),
    username:      form.username.trim(),
    password:      form.password,
    full_name:     form.full_name.trim(),
    email:         form.email.trim(),
  })

  const createAccount = async (proof = {}) => {
    try {
      // The answer starts the session directly, unless the hospital waits for approval.
      const result = await signup({ ...details(), ...proof })
      if (result.status === 'pending') setPending(true)
      else navigate('/dashboard', { replace: true })
    } catch (err) {
      // The hospital is created; admins then turn on two-step sign-in before the first session.
      const challenge = mfaChallenge(err)
      if (!challenge) throw err
      setMfa(challenge)
    }
  }

  const sendCode = async () => {
    const { data } = await signupEmailCode(details())
    if (data.required) setEmailToken(data.email_token)
    return data.required
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    const err = validate()
    if (err) { setError(err); return }
    setError('')
    setLoading(true)
    try {
      if (!await sendCode()) await createAccount()
    } catch (err) {
      const detail = err.response?.data?.detail
      if (typeof detail === 'string') setError(detail)
      else if (Array.isArray(detail)) setError(detail.map((d) => d.msg).join(', '))
      else setError(err.response ? t('common.error') : t('common.serverDown'))
    } finally {
      setLoading(false)
    }
  }

  if (mfa) {
    return (
      <AuthShell heading={t('mfa.setupHeading')}>
        <MfaStep challenge={mfa} onDone={() => navigate('/dashboard', { replace: true })} onCancel={() => navigate('/login')} />
      </AuthShell>
    )
  }

  if (pending) {
    return (
      <AuthShell heading={t('auth.pendingHeading')}>
        <p role="status" className="mb-[calc(var(--auth-gap)*2)] text-center text-base leading-6 text-[#c9d6ec]">
          {t('auth.pendingText', { hospital: form.hospital_name.trim() })}
        </p>
        <Link to="/login" className={authPrimaryBtn}>{t('auth.pendingBack')}</Link>
      </AuthShell>
    )
  }

  if (emailToken) {
    return (
      <AuthShell heading={t('verify.heading')}>
        <EmailCodeStep email={form.email.trim()} onBack={() => setEmailToken(null)} onResend={sendCode}
          onSubmit={(code) => createAccount({ email_token: emailToken, email_code: code })} />
      </AuthShell>
    )
  }

  return (
    <AuthShell
      wide
      heading={t('auth.signupHeading')}
      footer={
        <>
          <AuthDivider>
            {t('auth.haveAccount')} <Link to="/login" className={authLink}>{t('auth.signIn')}</Link>
          </AuthDivider>
          <div className="flex justify-center"><LanguageSelect dark /></div>
        </>
      }
    >
      {error
        ? <AuthNotice tone="error" icon={AlertCircle}>{error}</AuthNotice>
        : <AuthNotice />}

      <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-x-2 gap-y-[var(--auth-gap)] sm:gap-x-4" noValidate>
        <AuthField className="col-span-2 sm:col-span-1" icon={Building2} type="text" label={t('auth.hospitalName')} placeholder={t('auth.hospitalExample')}
          value={form.hospital_name} onChange={set('hospital_name')} autoComplete="organization" autoFocus />
        <AuthField half icon={User} type="text" label={t('auth.fullName')} placeholder={t('auth.fullNameExample')}
          value={form.full_name} onChange={set('full_name')} autoComplete="name" />
        <AuthField half icon={AtSign} type="text" label={t('auth.username')} placeholder={t('auth.usernameExample')}
          value={form.username} onChange={set('username')} autoComplete="username" />
        <AuthField className="col-span-2 sm:col-span-1" icon={Mail} type="email" label={t('auth.email')} placeholder="name@example.org"
          value={form.email} onChange={set('email')} autoComplete="email" />
        <AuthField half icon={Lock} type={showPassword ? 'text' : 'password'} label={t('auth.newPassword')} placeholder={t('auth.passwordMin')}
          value={form.password} onChange={set('password')} autoComplete="new-password"
          right={<Reveal shown={showPassword} onToggle={() => setShowPassword((s) => !s)} />} />
        <AuthField half icon={Lock} type={showConfirm ? 'text' : 'password'} label={t('auth.confirmPassword')} placeholder={t('auth.confirmExample')}
          value={form.confirm_password} onChange={set('confirm_password')} autoComplete="new-password"
          right={<Reveal shown={showConfirm} onToggle={() => setShowConfirm((s) => !s)} />} />

        <button type="submit" disabled={loading} className={`col-span-2 ${authPrimaryBtn}`}>
          {loading ? <LoadingSpinner size="sm" /> : <><UserPlus className="h-6 w-6" /> {t('auth.createAdmin')}</>}
        </button>
      </form>
    </AuthShell>
  )
}
