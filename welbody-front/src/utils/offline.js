// Offline support for wards with unreliable internet.
//
// - Outbox: patient registrations and dispensing done while offline are kept on this
//   device and sent, in order, when the connection returns. Each carries an
//   Idempotency-Key, so a request that reached the server before the reply was lost
//   is not applied twice.
// - Cached lists: the last pharmacy queue is kept so it can be read offline.
//
// Stored per signed-in user in localStorage and deleted at sign-out. The access token
// is never stored. Keep what is cached to what staff need to keep working.
import client from '../api/client'

const OUTBOX = 'wb_outbox:'
const CACHE = 'wb_cache:'
const EVENT = 'wb:outbox'
let userId = null
let flushing = null

export const setOfflineUser = (id) => { userId = id || null; notify() }

const read = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback } catch { return fallback }
}
const write = (key, value) => {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* storage full: stays online-only */ }
}
const outboxKey = () => (userId ? OUTBOX + userId : null)

export const outbox = () => (outboxKey() ? read(outboxKey(), []) : [])
const saveOutbox = (items) => { if (outboxKey()) write(outboxKey(), items); notify() }
const notify = () => window.dispatchEvent(new Event(EVENT))
export const onOutboxChange = (fn) => {
  window.addEventListener(EVENT, fn)
  return () => window.removeEventListener(EVENT, fn)
}

export const isNetworkError = (err) => !!err && !err.response && err.code !== 'ERR_CANCELED'

const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`)

// Send now; if the network is down, keep it for later. Resolves with
// { queued: false, data } or { queued: true }.
export async function sendOrQueue({ method = 'post', url, data, label }) {
  const key = newKey()
  try {
    const res = await client.request({ method, url, data, headers: { 'Idempotency-Key': key } })
    return { queued: false, data: res.data }
  } catch (err) {
    if (!isNetworkError(err) || !outboxKey()) throw err
    saveOutbox([...outbox(), { id: key, key, method, url, data, label, createdAt: Date.now(), error: null }])
    return { queued: true }
  }
}

// Send what is waiting. Stops at the first network failure; a request the server
// refuses (e.g. validation) is kept with its error so staff can see it.
export function flushOutbox() {
  if (flushing || !navigator.onLine || !outbox().length) return flushing || Promise.resolve()
  flushing = (async () => {
    for (const item of outbox()) {
      if (item.error) continue
      try {
        await client.request({ method: item.method, url: item.url, data: item.data, headers: { 'Idempotency-Key': item.key } })
        saveOutbox(outbox().filter((x) => x.id !== item.id))
      } catch (err) {
        if (isNetworkError(err)) break
        if (err.response?.status === 401) break // signed out: try after the next sign-in
        const detail = err.response?.data?.detail
        saveOutbox(outbox().map((x) => (x.id === item.id ? { ...x, error: typeof detail === 'string' ? detail : (typeof detail?.message === 'string' ? detail.message : `Error ${err.response?.status}`) } : x)))
      }
    }
  })().finally(() => { flushing = null; notify() })
  return flushing
}

export const discardFailed = (id) => saveOutbox(outbox().filter((x) => x.id !== id))

export function cacheSet(name, data) {
  if (userId) write(CACHE + userId + ':' + name, { at: Date.now(), data })
}
export function cacheGet(name) {
  return userId ? read(CACHE + userId + ':' + name, null) : null
}

// Everything this app keeps for offline use is removed at sign-out.
export function clearOfflineData() {
  for (let i = localStorage.length - 1; i >= 0; i--) {
    const k = localStorage.key(i)
    if (k && (k.startsWith(OUTBOX) || k.startsWith(CACHE))) localStorage.removeItem(k)
  }
  notify()
}

window.addEventListener('online', () => { flushOutbox() })
window.addEventListener('wb:logout', clearOfflineData)
