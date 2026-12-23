import { useEffect, useRef, useState } from 'react'
import { Clock } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import Modal from './Modal'
import { refreshSession } from '../api/client'
import { useAuth } from '../contexts/AuthContext'
import { useT } from '../i18n/I18nProvider'

const WARN_SECONDS = 60
const RENEW_EVERY_MS = 10 * 60 * 1000 // keep the server session fresh while someone is working
const ACTIVITY_KEY = 'wb_activity'    // shared between tabs (a timestamp only)
const EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'scroll']

// Signs out after the hospital's idle timeout (shared computers on wards).
// Activity in any tab of this browser counts for all of them.
export default function IdleGuard() {
  const { user, logout } = useAuth()
  const { t } = useT()
  const navigate = useNavigate()
  const minutes = user?.idle_timeout_minutes || 15
  const last = useRef(0)
  const lastRenew = useRef(0)
  const [left, setLeft] = useState(null) // seconds until sign-out while the warning shows

  useEffect(() => {
    last.current = Date.now()
    lastRenew.current = Date.now()
    const mark = () => {
      const now = Date.now()
      if (now - last.current < 1000) return
      last.current = now
      try { localStorage.setItem(ACTIVITY_KEY, String(now)) } catch { /* private mode */ }
      if (now - lastRenew.current > RENEW_EVERY_MS) {
        lastRenew.current = now
        refreshSession().catch(() => {})
      }
    }
    const fromOtherTab = (e) => {
      if (e.key === ACTIVITY_KEY && e.newValue) last.current = Math.max(last.current, Number(e.newValue))
    }
    EVENTS.forEach((ev) => window.addEventListener(ev, mark, { passive: true }))
    window.addEventListener('storage', fromOtherTab)

    const timer = setInterval(() => {
      const remaining = Math.round((last.current + minutes * 60_000 - Date.now()) / 1000)
      if (remaining <= 0) {
        clearInterval(timer)
        logout('idle').then(() => navigate('/login', { replace: true }))
      } else {
        setLeft(remaining <= WARN_SECONDS ? remaining : null)
      }
    }, 1000)

    return () => {
      EVENTS.forEach((ev) => window.removeEventListener(ev, mark))
      window.removeEventListener('storage', fromOtherTab)
      clearInterval(timer)
    }
  }, [minutes, logout, navigate])

  const stay = () => {
    last.current = Date.now()
    lastRenew.current = Date.now()
    try { localStorage.setItem(ACTIVITY_KEY, String(last.current)) } catch { /* ignore */ }
    setLeft(null)
    refreshSession().catch(() => {})
  }

  return (
    <Modal open={left !== null} onClose={stay} title={t('idle.title')} size="sm">
      <div className="flex items-start gap-3" role="alert">
        <Clock className="h-5 w-5 text-amber-500 shrink-0 mt-0.5" aria-hidden="true" />
        <p className="text-sm text-slate-700">{t('idle.body', { seconds: left ?? 0 })}</p>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={() => logout().then(() => navigate('/login'))}>{t('idle.signOut')}</button>
        <button type="button" className="btn-primary" onClick={stay} autoFocus>{t('idle.stay')}</button>
      </div>
    </Modal>
  )
}
