import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Heart, Eye, EyeOff, AlertCircle, WifiOff } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: '', password: '' })
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState({ msg: '', type: 'error' })

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError({ msg: '', type: 'error' })
    if (!form.username || !form.password) {
      setError({ msg: 'Please fill in all fields.', type: 'error' })
      return
    }
    setLoading(true)
    try {
      await login(form.username.trim(), form.password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      if (!err.response) {
        // Network error — server unreachable or proxy not running
        setError({
          msg: 'Cannot reach the server. Make sure the backend is running on port 8000.',
          type: 'network',
        })
      } else if (err.response.status === 401) {
        setError({ msg: 'Invalid username or password.', type: 'error' })
      } else if (err.response.status === 422) {
        setError({ msg: 'Invalid request format. Please check your input.', type: 'error' })
      } else {
        const detail = err.response?.data?.detail
        setError({
          msg: typeof detail === 'string' ? detail : 'Something went wrong. Please try again.',
          type: 'error',
        })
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
          <h1 className="text-2xl font-bold text-white">Welbody</h1>
          <p className="text-slate-400 text-sm mt-1">Manage your health facility seamlessly</p>
        </div>

        {/* Card */}
        <div className="bg-white rounded-2xl shadow-2xl p-8">
          <h2 className="text-lg font-semibold text-slate-900 mb-6">Sign in to your account</h2>

          {error.msg && (
            <div className={`flex items-start gap-2 p-3 rounded-lg mb-5 border ${
              error.type === 'network'
                ? 'bg-orange-50 border-orange-200'
                : 'bg-red-50 border-red-200'
            }`}>
              {error.type === 'network'
                ? <WifiOff className="h-4 w-4 text-orange-500 mt-0.5 shrink-0" />
                : <AlertCircle className="h-4 w-4 text-red-500 mt-0.5 shrink-0" />}
              <p className={`text-sm ${error.type === 'network' ? 'text-orange-700' : 'text-red-600'}`}>
                {error.msg}
              </p>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="label">Username</label>
              <input
                className="input"
                type="text"
                placeholder="Enter your username"
                value={form.username}
                onChange={set('username')}
                autoComplete="username"
                autoFocus
              />
            </div>

            <div>
              <label className="label">Password</label>
              <div className="relative">
                <input
                  className="input pr-10"
                  type={showPassword ? 'text' : 'password'}
                  placeholder="Enter your password"
                  value={form.password}
                  onChange={set('password')}
                  autoComplete="current-password"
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

            <button
              type="submit"
              disabled={loading}
              className="btn-primary w-full justify-center py-2.5 mt-2"
            >
              {loading ? <LoadingSpinner size="sm" /> : 'Sign in'}
            </button>
          </form>

          <div className="mt-5 pt-5 border-t border-slate-100 text-center">
            <p className="text-sm text-slate-500">
              First time here?{' '}
              <Link to="/signup" className="text-primary-600 hover:underline font-medium">
                Create Admin Account
              </Link>
            </p>
          </div>
        </div>

        <p className="text-center text-xs text-slate-500 mt-6">
          Welbody Hospital Management System &copy; {new Date().getFullYear()}
        </p>
      </div>
    </div>
  )
}
