import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Heart, AlertCircle } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'

// Opened when a phone camera scans a staff ID card: /badge-login#<secret>.
// The secret is in the URL fragment, which the browser never sends to any server.
export default function BadgeLogin() {
  const { loginWithBadge } = useAuth()
  const navigate = useNavigate()
  // Read once on first render; the effect then removes it from the address bar.
  const [secret] = useState(() => window.location.hash.slice(1))
  const [error, setError] = useState(secret ? '' : 'No ID card code found. Scan the card again.')
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return
    started.current = true
    // Remove the secret from the address bar and history straight away.
    window.history.replaceState(null, '', '/badge-login')
    if (!secret) return
    loginWithBadge(secret)
      .then(() => navigate('/dashboard', { replace: true }))
      .catch(err => setError(err.response?.data?.detail || 'Could not sign in with this card.'))
  }, [secret, loginWithBadge, navigate])

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-primary-900 flex items-center justify-center p-4">
      <div className="w-full max-w-sm bg-white rounded-2xl shadow-2xl p-8 text-center">
        <div className="inline-flex p-3 bg-primary-600 rounded-2xl mb-4"><Heart className="h-7 w-7 text-white" /></div>
        {error ? (
          <>
            <div className="flex items-start gap-2 p-3 rounded-lg mb-5 border bg-red-50 border-red-200 text-left">
              <AlertCircle className="h-4 w-4 text-red-500 mt-0.5 shrink-0" />
              <p className="text-sm text-red-600">{error}</p>
            </div>
            <Link to="/login" className="btn-primary justify-center w-full">Go to sign in</Link>
          </>
        ) : (
          <div className="flex flex-col items-center gap-3 py-4">
            <LoadingSpinner />
            <p className="text-sm text-slate-500">Signing you in with your ID card…</p>
          </div>
        )}
      </div>
    </div>
  )
}
