import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Building2, User, AtSign, Mail, Lock, Eye, EyeOff, UserPlus, ShieldCheck, AlertCircle } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'
import AuthShell, { AuthField, AuthDivider, AuthAlert, authPrimaryBtn, authLink } from '../components/auth/AuthShell'
import MfaStep from '../components/auth/MfaStep'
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
    if (form.password.length < 10)  return t('auth.passwordShort')
    if (form.password !== form.confirm_password) return t('auth.passwordsDiffer')
    return null
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    const err = validate()
    if (err) { setError(err); return }
    setError('')
    setLoading(true)
    try {
      // The signup response starts the session directly (refresh cookie + in-memory access token).
      await signup({
        hospital_name: form.hospital_name.trim(),
        username:      form.username.trim(),
        password:      form.password,
        full_name:     form.full_name.trim(),
        email:         form.email.trim() || undefined,
      })
      navigate('/dashboard', { replace: true })
    } catch (err) {
      // The hospital is created; admins then turn on two-step sign-in before the first session.
      const challenge = mfaChallenge(err)
      if (challenge) { setMfa(challenge); return }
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

  return (
    <AuthShell
      heading={t('auth.signupHeading')}
      footer={
        <div className="mt-7 w-full max-w-[530px] space-y-4">
          <AuthDivider>
            {t('auth.haveAccount')} <Link to="/login" className={authLink}>{t('auth.signIn')}</Link>
          </AuthDivider>
          <div className="flex justify-center"><LanguageSelect dark /></div>
        </div>
      }
    >
      <p className="-mt-2 mb-5 flex items-center justify-center gap-2 text-center text-sm text-[#a9bbd8]">
        <ShieldCheck className="h-4 w-4 shrink-0 text-[#2fa9f6]" />
        {t('auth.signupNote')}
      </p>

      {error && <AuthAlert icon={AlertCircle}>{error}</AuthAlert>}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <AuthField icon={Building2} type="text" placeholder={t('auth.hospitalName')} aria-label={t('auth.hospitalName')}
          value={form.hospital_name} onChange={set('hospital_name')} autoComplete="organization" autoFocus />
        <AuthField icon={User} type="text" placeholder={t('auth.fullName')} aria-label={t('auth.fullName')}
          value={form.full_name} onChange={set('full_name')} autoComplete="name" />
        <AuthField icon={AtSign} type="text" placeholder={t('auth.username')} aria-label={t('auth.username')}
          value={form.username} onChange={set('username')} autoComplete="username" />
        <AuthField icon={Mail} type="email" placeholder={t('auth.email')} aria-label={t('auth.email')}
          value={form.email} onChange={set('email')} autoComplete="email" />
        <AuthField icon={Lock} type={showPassword ? 'text' : 'password'} placeholder={t('auth.newPassword')} aria-label={t('auth.newPassword')} aria-describedby="pw-hint"
          value={form.password} onChange={set('password')} autoComplete="new-password"
          right={<Reveal shown={showPassword} onToggle={() => setShowPassword((s) => !s)} />} />
        <AuthField icon={Lock} type={showConfirm ? 'text' : 'password'} placeholder={t('auth.confirmPassword')} aria-label={t('auth.confirmPassword')}
          value={form.confirm_password} onChange={set('confirm_password')} autoComplete="new-password"
          right={<Reveal shown={showConfirm} onToggle={() => setShowConfirm((s) => !s)} />} />

        <p id="pw-hint" className="px-1 text-xs text-[#93a7c7]">{t('auth.passwordHint')}</p>
        <div className="pt-2">
          <button type="submit" disabled={loading} className={authPrimaryBtn}>
            {loading ? <LoadingSpinner size="sm" /> : <><UserPlus className="h-6 w-6" /> {t('auth.createAdmin')}</>}
          </button>
        </div>
      </form>
    </AuthShell>
  )
}
