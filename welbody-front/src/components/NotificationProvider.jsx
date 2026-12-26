// Checks for new notifications every minute while the app is open (at once when the phone
// wakes the app up), shows new ones as a phone notification when allowed, and as a toast.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, X } from 'lucide-react'
import { getNotifications, readAllNotifications, readNotification } from '../api/ops'
import { NotificationContext } from '../utils/notify'
import { showSystemNotification } from '../utils/pwa'
import { pushActive, subscribePush } from '../utils/push'

const EVERY_MS = 60_000

export default function NotificationProvider({ children }) {
  const navigate = useNavigate()
  const [unread, setUnread] = useState(0)
  const [latest, setLatest] = useState([])
  const [toast, setToast] = useState(null)
  const since = useRef(null)
  const busy = useRef(false)

  const refresh = useCallback(async () => {
    if (busy.current || !navigator.onLine) return
    busy.current = true
    try {
      const first = since.current === null
      const { data } = await getNotifications(first ? { limit: 100 } : { since: since.current, limit: 20 })
      since.current = data.now
      setUnread(data.unread)
      if (first) { setLatest(data.notifications); return }
      if (data.notifications.length) {
        setLatest(prev => [...data.notifications, ...prev].slice(0, 100))
        const newest = data.notifications[0]
        setToast(newest)
        // Not focused: a device with Web Push already got these from the push service.
        const pushed = pushActive() && !document.hasFocus()
        for (const n of pushed ? [] : data.notifications.slice(0, 3)) {
          showSystemNotification({ title: n.title, body: n.body, link: n.link, tag: n.notification_id })
        }
      }
    } catch { /* offline or signed out: try again next time */ } finally { busy.current = false }
  }, [])

  // This device receives the signed-in person's alerts while the app is closed.
  useEffect(() => { subscribePush() }, [])

  useEffect(() => {
    // The first check runs in a timeout so no state is set while the effect itself runs.
    const first = setTimeout(refresh, 0)
    const timer = setInterval(() => { if (document.visibilityState === 'visible') refresh() }, EVERY_MS)
    const wake = () => { if (document.visibilityState === 'visible') refresh() }
    document.addEventListener('visibilitychange', wake)
    window.addEventListener('online', wake)
    return () => { clearTimeout(first); clearInterval(timer); document.removeEventListener('visibilitychange', wake); window.removeEventListener('online', wake) }
  }, [refresh])

  // A tapped phone notification, when the browser could not open the link itself.
  useEffect(() => {
    const sw = navigator.serviceWorker
    if (!sw) return undefined
    const onMessage = (e) => { if (e.data?.type === 'open' && typeof e.data.link === 'string' && e.data.link.startsWith('/')) navigate(e.data.link) }
    sw.addEventListener('message', onMessage)
    return () => sw.removeEventListener('message', onMessage)
  }, [navigate])

  useEffect(() => {
    if (!toast) return undefined
    const t = setTimeout(() => setToast(null), 6000)
    return () => clearTimeout(t)
  }, [toast])

  const markRead = useCallback(async (id) => {
    if (id === 'all') {
      await readAllNotifications().catch(() => {})
      setLatest(l => l.map(n => ({ ...n, read_at: n.read_at || new Date().toISOString() })))
      setUnread(0)
      return
    }
    await readNotification(id).catch(() => {})
    setLatest(l => l.map(n => (n.notification_id === id ? { ...n, read_at: n.read_at || new Date().toISOString() } : n)))
    setUnread(u => Math.max(0, u - 1))
  }, [])

  const value = useMemo(() => ({ unread, latest, refresh, markRead }), [unread, latest, refresh, markRead])

  return (
    <NotificationContext.Provider value={value}>
      {children}
      {toast && (
        <div role="status" className="fixed inset-x-3 top-3 z-[70] mx-auto max-w-md lg:left-auto lg:right-6 lg:mx-0">
          <div className="flex items-start gap-3 rounded-2xl bg-slate-900 px-4 py-3 text-white shadow-xl">
            <Bell className="mt-0.5 h-5 w-5 shrink-0 text-primary-300" aria-hidden="true" />
            <button type="button" className="min-w-0 flex-1 text-left" onClick={() => {
              markRead(toast.notification_id); setToast(null); navigate(toast.link || '/notifications')
            }}>
              <p className="truncate text-sm font-semibold">{toast.title}</p>
              {toast.body && <p className="truncate text-xs text-slate-300">{toast.body}</p>}
            </button>
            <button type="button" onClick={() => setToast(null)} aria-label="Dismiss" className="-mr-1 rounded-lg p-1 text-slate-400 hover:text-white">
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
    </NotificationContext.Provider>
  )
}
