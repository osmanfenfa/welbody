import { useCallback, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { User, Lock, Eye, EyeOff, LogIn, QrCode, AlertCircle, WifiOff } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'
import Modal from '../components/Modal'
import BadgeScanner from '../components/BadgeScanner'
import AuthShell, { AuthField, AuthDivider, AuthAlert, authPrimaryBtn, authSecondaryBtn, authLink } from '../components/auth/AuthShell'
import CardPasswordStep from '../components/auth/CardPasswordStep'
import { needsPassword, cardHolderName } from '../utils/badge'

export default function Login() {
  const { login, loginWithBadge } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: '', password: '' })
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState({ msg: '', type: 'error' })
  const [scanning, setScanning] = useState(false)
  const [badgeBusy, setBadgeBusy] = useState(false)
  // A valid card used on a device new to its owner: { code, name } until the password is given.
  const [cardStep, setCardStep] = useState(null)

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError({ msg: '', type: 'error' })
    if (!form.username || !form.password) {
      setError({ msg: 'Please enter your username and password.', type: 'error' })
      return
    }
    setLoading(true)
    try {
      await login(form.username.trim(), form.password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      if (!err.response) {
        setError({ msg: 'Cannot reach the server. Make sure the backend is running.', type: 'network' })
      } else if (err.response.status === 401) {
        setError({ msg: 'Invalid username or password.', type: 'error' })
      } else {
        const detail = err.response?.data?.detail
        setError({ msg: typeof detail === 'string' ? detail : 'Something went wrong. Please try again.', type: 'error' })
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
        msg: err.response?.data?.detail || (err.response ? 'Could not sign in with this card.' : 'Cannot reach the server.'),
        type: err.response ? 'error' : 'network',
      })
    } finally { setBadgeBusy(false) }
  }, [loginWithBadge, navigate])

  if (cardStep) {
    return (
      <AuthShell heading="Confirm it's you">
        <CardPasswordStep
          name={cardStep.name}
          onSubmit={async (password) => {
            await loginWithBadge(cardStep.code, password)
            navigate('/dashboard', { replace: true })
          }}
          onCancel={() => setCardStep(null)}
        />
      </AuthShell>
    )
  }

  return (
    <AuthShell
      heading="Sign in to your account"
      footer={
        <div className="mt-7 w-full max-w-[530px]">
          <AuthDivider>
            First time here? <Link to="/signup" className={authLink}>Create Admin Account</Link>
          </AuthDivider>
        </div>
      }
    >
      {error.msg && (
        <AuthAlert tone={error.type === 'network' ? 'warn' : 'error'} icon={error.type === 'network' ? WifiOff : AlertCircle}>
          {error.msg}
        </AuthAlert>
      )}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <AuthField icon={User} type="text" placeholder="Username" aria-label="Username"
          value={form.username} onChange={set('username')} autoComplete="username" autoFocus />
        <AuthField icon={Lock} type={showPassword ? 'text' : 'password'} placeholder="Password" aria-label="Password"
          value={form.password} onChange={set('password')} autoComplete="current-password"
          right={
            <button type="button" onClick={() => setShowPassword((s) => !s)}
              className="rounded-md p-1 text-white/80 hover:text-white focus:outline-none focus:ring-2 focus:ring-[#2fa9f6]/50"
              aria-label={showPassword ? 'Hide password' : 'Show password'}>
              {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          } />

        <div className="pt-2">
          <button type="submit" disabled={loading} className={authPrimaryBtn}>
            {loading ? <LoadingSpinner size="sm" /> : <><LogIn className="h-6 w-6" /> Sign in</>}
          </button>
        </div>
      </form>

      <div className="my-5"><AuthDivider>or</AuthDivider></div>

      <button type="button" className={authSecondaryBtn}
        onClick={() => { setError({ msg: '', type: 'error' }); setScanning(true) }}>
        <QrCode className="h-5 w-5 text-[#2fa9f6]" /> Sign in with ID card
      </button>

      <Modal open={scanning} onClose={() => setScanning(false)} title="Scan your staff ID card">
        {scanning && <BadgeScanner onCode={handleBadge} busy={badgeBusy} />}
      </Modal>
    </AuthShell>
  )
}
