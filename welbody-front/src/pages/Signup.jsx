import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Building2, User, AtSign, Mail, Lock, Eye, EyeOff, UserPlus, ShieldCheck, AlertCircle } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'
import AuthShell, { AuthField, AuthDivider, AuthAlert, authPrimaryBtn, authLink } from '../components/auth/AuthShell'

function Reveal({ shown, onToggle, label }) {
  return (
    <button type="button" onClick={onToggle}
      className="rounded-md p-1 text-white/80 hover:text-white focus:outline-none focus:ring-2 focus:ring-[#2fa9f6]/50"
      aria-label={shown ? `Hide ${label}` : `Show ${label}`}>
      {shown ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
    </button>
  )
}

export default function Signup() {
  const { signup } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    hospital_name: '', full_name: '', username: '', email: '', password: '', confirm_password: '',
  })
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const validate = () => {
    if (!form.hospital_name.trim()) return 'Hospital / clinic name is required.'
    if (!form.full_name.trim())     return 'Full name is required.'
    if (!form.username.trim())      return 'Username is required.'
    if (form.username.trim().length < 3) return 'Username must be at least 3 characters.'
    if (form.password.length < 8)   return 'Password must be at least 8 characters.'
    if (form.password !== form.confirm_password) return 'Passwords do not match.'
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
      const detail = err.response?.data?.detail
      if (typeof detail === 'string') setError(detail)
      else if (Array.isArray(detail)) setError(detail.map((d) => d.msg).join(', '))
      else setError(err.response ? 'Signup failed. Please try again.' : 'Cannot reach the server. Make sure the backend is running.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell
      heading="Create your admin account"
      footer={
        <div className="mt-7 w-full max-w-[530px]">
          <AuthDivider>
            Already have an account? <Link to="/login" className={authLink}>Sign in</Link>
          </AuthDivider>
        </div>
      }
    >
      <p className="-mt-2 mb-5 flex items-center justify-center gap-2 text-center text-sm text-[#a9bbd8]">
        <ShieldCheck className="h-4 w-4 shrink-0 text-[#2fa9f6]" />
        Sets up your hospital and its Administrator.
      </p>

      {error && <AuthAlert icon={AlertCircle}>{error}</AuthAlert>}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <AuthField icon={Building2} type="text" placeholder="Hospital / clinic name" aria-label="Hospital or clinic name"
          value={form.hospital_name} onChange={set('hospital_name')} autoComplete="organization" autoFocus />
        <AuthField icon={User} type="text" placeholder="Full name" aria-label="Full name"
          value={form.full_name} onChange={set('full_name')} autoComplete="name" />
        <AuthField icon={AtSign} type="text" placeholder="Username" aria-label="Username"
          value={form.username} onChange={set('username')} autoComplete="username" />
        <AuthField icon={Mail} type="email" placeholder="Email (optional)" aria-label="Email, optional"
          value={form.email} onChange={set('email')} autoComplete="email" />
        <AuthField icon={Lock} type={showPassword ? 'text' : 'password'} placeholder="Password (min. 8 characters)" aria-label="Password"
          value={form.password} onChange={set('password')} autoComplete="new-password"
          right={<Reveal shown={showPassword} onToggle={() => setShowPassword((s) => !s)} label="password" />} />
        <AuthField icon={Lock} type={showConfirm ? 'text' : 'password'} placeholder="Confirm password" aria-label="Confirm password"
          value={form.confirm_password} onChange={set('confirm_password')} autoComplete="new-password"
          right={<Reveal shown={showConfirm} onToggle={() => setShowConfirm((s) => !s)} label="confirmation" />} />

        <div className="pt-2">
          <button type="submit" disabled={loading} className={authPrimaryBtn}>
            {loading ? <LoadingSpinner size="sm" /> : <><UserPlus className="h-6 w-6" /> Create Admin Account</>}
          </button>
        </div>
      </form>
    </AuthShell>
  )
}
