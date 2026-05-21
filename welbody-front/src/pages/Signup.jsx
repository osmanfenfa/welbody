import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Heart, Eye, EyeOff, AlertCircle, ShieldCheck } from 'lucide-react'
import { adminSignup } from '../api/auth'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'

export default function Signup() {
  const { login } = useAuth()
  const navigate = useNavigate()

  const [form, setForm] = useState({
    hospital_name: '',
    full_name: '',
    username: '',
    email: '',
    password: '',
    confirm_password: '',
  })
  const [showPassword, setShowPassword]        = useState(false)
  const [showConfirm, setShowConfirm]           = useState(false)
  const [loading, setLoading]                   = useState(false)
  const [error, setError]                       = useState('')

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const validate = () => {
    if (!form.hospital_name.trim()) return 'Hospital / clinic name is required.'
    if (!form.username.trim())      return 'Username is required.'
    if (form.username.length < 3)   return 'Username must be at least 3 characters.'
    if (!form.full_name.trim())     return 'Full name is required.'
    if (form.password.length < 6)   return 'Password must be at least 6 characters.'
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
      const { data } = await adminSignup({
        hospital_name: form.hospital_name.trim(),
        username:      form.username.trim(),
        password:      form.password,
        full_name:     form.full_name.trim(),
        email:         form.email.trim() || undefined,
      })
      // The signup endpoint returns a JWT — log user in directly
      localStorage.setItem('wb_token', data.access_token)
      const userData = {
        user_id:     data.user_id,
        username:    data.username,
        role:        data.role,
        hospital_id: data.hospital_id,
        permissions: data.permissions,
      }
      localStorage.setItem('wb_user', JSON.stringify(userData))
      // Sync auth context without a second network call
      await login(form.username.trim(), form.password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      const detail = err.response?.data?.detail
      if (typeof detail === 'string') {
        setError(detail)
      } else if (Array.isArray(detail)) {
        setError(detail.map((d) => d.msg).join(', '))
      } else {
        setError('Signup failed. Please try again.')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-primary-900 flex items-center justify-center p-4">
      <div className="w-full max-w-sm">
        {/* Logo */}
        <div className="flex flex-col items-center mb-8">
          <div className="p-3 bg-primary-600 rounded-2xl shadow-lg mb-4">
            <Heart className="h-8 w-8 text-white" />
          </div>
          <h1 className="text-2xl font-bold text-white">Welbody HMS</h1>
          <p className="text-slate-400 text-sm mt-1">Hospital Management System</p>
        </div>

        {/* Card */}
        <div className="bg-white rounded-2xl shadow-2xl p-8">
          {/* Admin badge */}
          <div className="flex items-center gap-2 mb-5 p-3 bg-primary-50 rounded-xl border border-primary-100">
            <ShieldCheck className="h-4 w-4 text-primary-600 shrink-0" />
            <p className="text-xs text-primary-700 font-medium">
              This creates the <strong>Administrator</strong> account. Only one admin account is allowed.
            </p>
          </div>

          <h2 className="text-lg font-semibold text-slate-900 mb-5">Create Admin Account</h2>

          {error && (
            <div className="flex items-start gap-2 p-3 bg-red-50 border border-red-200 rounded-lg mb-5">
              <AlertCircle className="h-4 w-4 text-red-500 mt-0.5 shrink-0" />
              <p className="text-sm text-red-600">{error}</p>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="label">Hospital / Clinic Name *</label>
              <input
                className="input"
                type="text"
                placeholder="City General Hospital"
                value={form.hospital_name}
                onChange={set('hospital_name')}
                autoFocus
              />
            </div>

            <div className="border-t border-slate-100 pt-4">
              <p className="text-xs text-slate-400 mb-3 font-medium uppercase tracking-wide">Administrator Account</p>
            </div>

            <div>
              <label className="label">Full Name *</label>
              <input
                className="input"
                type="text"
                placeholder="Dr. Jane Smith"
                value={form.full_name}
                onChange={set('full_name')}
              />
            </div>

            <div>
              <label className="label">Username *</label>
              <input
                className="input"
                type="text"
                placeholder="admin"
                value={form.username}
                onChange={set('username')}
                autoComplete="username"
              />
            </div>

            <div>
              <label className="label">Email <span className="text-slate-400 font-normal">(optional)</span></label>
              <input
                className="input"
                type="email"
                placeholder="admin@hospital.com"
                value={form.email}
                onChange={set('email')}
                autoComplete="email"
              />
            </div>

            <div>
              <label className="label">Password *</label>
              <div className="relative">
                <input
                  className="input pr-10"
                  type={showPassword ? 'text' : 'password'}
                  placeholder="Min. 6 characters"
                  value={form.password}
                  onChange={set('password')}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                  onClick={() => setShowPassword((s) => !s)}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div>
              <label className="label">Confirm Password *</label>
              <div className="relative">
                <input
                  className="input pr-10"
                  type={showConfirm ? 'text' : 'password'}
                  placeholder="Repeat your password"
                  value={form.confirm_password}
                  onChange={set('confirm_password')}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                  onClick={() => setShowConfirm((s) => !s)}
                >
                  {showConfirm ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="btn-primary w-full justify-center py-2.5 mt-2"
            >
              {loading ? <LoadingSpinner size="sm" /> : 'Create Admin Account'}
            </button>
          </form>

          <p className="text-center text-sm text-slate-500 mt-5">
            Already have an account?{' '}
            <Link to="/login" className="text-primary-600 hover:underline font-medium">
              Sign in
            </Link>
          </p>
        </div>

        <p className="text-center text-xs text-slate-500 mt-6">
          Welbody Hospital Management System &copy; {new Date().getFullYear()}
        </p>
      </div>
    </div>
  )
}
