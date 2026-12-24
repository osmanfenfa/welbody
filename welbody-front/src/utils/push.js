// Web Push: alerts on this phone or computer while Welbody is closed. The browser's push
// service delivers them to the service worker (public/sw.js), which shows them.
import client from '../api/client'

const PUSH_FLAG = 'wb_push_on'

// True when this device gets pushed alerts (so the open app need not show them again).
export const pushActive = () => typeof localStorage !== 'undefined' && localStorage.getItem(PUSH_FLAG) === '1'

export const pushSupported = () =>
  typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

function keyBytes(base64url) {
  const pad = '='.repeat((4 - (base64url.length % 4)) % 4)
  const raw = atob((base64url + pad).replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(raw, (c) => c.charCodeAt(0))
}

// Ties this device to the signed-in person (again after someone else used it). Quiet on failure.
export async function subscribePush() {
  if (!pushSupported() || Notification.permission !== 'granted') return false
  try {
    const { data } = await client.get('/push/config')
    if (!data.enabled || !data.public_key) return false
    const reg = await navigator.serviceWorker.ready
    let sub = await reg.pushManager.getSubscription()
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(data.public_key) })
    const json = sub.toJSON()
    await client.post('/push/subscribe', { endpoint: json.endpoint, keys: json.keys })
    localStorage.setItem(PUSH_FLAG, '1')
    return true
  } catch {
    return false
  }
}

// Before signing out: this device stops receiving this person's alerts.
export async function unsubscribePush() {
  if (!pushSupported()) return
  try {
    const reg = await navigator.serviceWorker.getRegistration()
    const sub = await reg?.pushManager.getSubscription()
    localStorage.removeItem(PUSH_FLAG)
    if (sub) await client.post('/push/unsubscribe', { endpoint: sub.endpoint })
  } catch { /* signing out goes ahead */ }
}
