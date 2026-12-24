import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import LoadingSpinner from '../components/LoadingSpinner'
import AuthShell, { AuthNotice, authPrimaryBtn } from '../components/auth/AuthShell'
import CardPasswordStep from '../components/auth/CardPasswordStep'
import { needsPassword, cardHolderName } from '../utils/badge'

// Opened when a phone camera scans a staff ID card: /badge-login#<secret>.
// The secret is in the URL fragment, which the browser never sends to any server.
export default function BadgeLogin() {
  const { loginWithBadge } = useAuth()
  const navigate = useNavigate()
  // Read once on first render; the effect then removes it from the address bar.
  const [secret] = useState(() => window.location.hash.slice(1))
  const [error, setError] = useState(secret ? '' : 'No ID card code found. Scan the card again.')
  const [askPassword, setAskPassword] = useState(null) // { name } when this phone is new for the card
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return
    started.current = true
    // Remove the secret from the address bar and history straight away.
    window.history.replaceState(null, '', '/badge-login')
    if (!secret) return
    loginWithBadge(secret)
      .then(() => navigate('/dashboard', { replace: true }))
      .catch(err => {
        if (needsPassword(err)) setAskPassword({ name: cardHolderName(err) })
        else setError(typeof err.response?.data?.detail === 'string' ? err.response.data.detail : 'Could not sign in with this card.')
      })
  }, [secret, loginWithBadge, navigate])

  if (askPassword) {
    return (
      <AuthShell heading="Confirm it's you">
        <CardPasswordStep
          name={askPassword.name}
          cancelLabel="Cancel"
          onSubmit={async (password) => {
            await loginWithBadge(secret, password)
            navigate('/dashboard', { replace: true })
          }}
          onCancel={() => navigate('/login', { replace: true })}
        />
      </AuthShell>
    )
  }

  return (
    <AuthShell heading={error ? 'ID card sign-in' : 'Signing you in…'}>
      {error ? (
        <>
          <AuthNotice tone="error" icon={AlertCircle}>{error}</AuthNotice>
          <Link to="/login" className={authPrimaryBtn}>Go to sign in</Link>
        </>
      ) : (
        <div className="flex flex-col items-center gap-3 py-4 text-[#b6c4dc]">
          <LoadingSpinner />
          <p className="text-sm">Checking your ID card…</p>
        </div>
      )}
    </AuthShell>
  )
}
