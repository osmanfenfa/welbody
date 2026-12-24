// Welbody service worker: the app opens like an installed app, loads fast on weak 3G
// and keeps working through network drops.
//
// It caches only the app's own files (the page, /assets/*, icons) and the fonts, never
// API replies: patient data stays out of this cache. Work done offline is queued by the
// app (src/utils/offline.js) and sent when the connection returns.
//
// At build time the welbody-sw plugin in vite.config.js fills in VERSION and PRECACHE
// with the built files, so the whole app is stored on the phone after the first visit.
const VERSION = 'dev'
const PRECACHE = []
const CACHE = `welbody-app-${VERSION}`
const FONTS = 'welbody-fonts-v1'
// On a slow connection, wait this long for a fresh page before opening the stored one.
const NAVIGATION_TIMEOUT_MS = 3500

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE)
    // One file failing (a flaky connection) must not stop the rest from being stored.
    await Promise.all(['/index.html', ...PRECACHE].map((url) => cache.add(url).catch(() => {})))
    await self.skipWaiting()
  })())
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE && k !== FONTS).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

function put(cacheName, request, response) {
  if (response && (response.ok || response.type === 'opaque')) {
    const copy = response.clone()
    caches.open(cacheName).then((cache) => cache.put(request, copy)).catch(() => {})
  }
  return response
}

async function cacheFirst(cacheName, request) {
  const hit = await caches.match(request)
  if (hit) return hit
  return put(cacheName, request, await fetch(request))
}

async function staleWhileRevalidate(cacheName, request) {
  const hit = await caches.match(request)
  const fresh = fetch(request).then((r) => put(cacheName, request, r)).catch(() => hit)
  return hit || fresh
}

// Page loads: a fresh page when the network answers quickly, else the stored app at once
// (the fresh copy still updates the cache for next time).
async function navigation(request) {
  const network = fetch(request).then((r) => put(CACHE, '/index.html', r))
  network.catch(() => {})
  const stored = await caches.match('/index.html')
  if (!stored) return network
  const timeout = new Promise((resolve) => setTimeout(() => resolve(stored), NAVIGATION_TIMEOUT_MS))
  try {
    return await Promise.race([network, timeout])
  } catch {
    return stored
  }
}

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET') return
  const url = new URL(request.url)

  if (url.origin === 'https://fonts.gstatic.com') { event.respondWith(cacheFirst(FONTS, request)); return }
  if (url.origin === 'https://fonts.googleapis.com') { event.respondWith(staleWhileRevalidate(FONTS, request)); return }
  if (url.origin !== self.location.origin) return

  if (request.mode === 'navigate') { event.respondWith(navigation(request)); return }

  // Built files have content hashes in their names, so a stored copy is never stale.
  if (url.pathname.startsWith('/assets/')) { event.respondWith(cacheFirst(CACHE, request)); return }

  if (url.pathname.startsWith('/icons/') || ['/favicon.svg', '/manifest.webmanifest'].includes(url.pathname)) {
    event.respondWith(staleWhileRevalidate(CACHE, request))
  }
})

// An alert pushed while Welbody is closed (Web Push). When the app is open on screen it
// shows the alert itself, so nothing is shown twice.
self.addEventListener('push', (event) => {
  let data = {}
  try { data = event.data ? event.data.json() : {} } catch { data = { title: event.data?.text() } }
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    if (windows.some((w) => w.visibilityState === 'visible' && w.focused)) return
    await self.registration.showNotification(data.title || 'Welbody', {
      body: data.body || '', data: { link: data.link || '/notifications' }, tag: data.link || undefined,
      icon: '/icons/icon-192.png', badge: '/icons/badge-72.png',
    })
  })())
})

// Tapping a notification opens the screen it is about, in the open app if there is one.
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const link = event.notification.data?.link || '/notifications'
  const target = new URL(link, self.location.origin).href
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const open = windows.find((w) => new URL(w.url).origin === self.location.origin)
    if (open) {
      await open.focus()
      if ('navigate' in open) return open.navigate(target).catch(() => open.postMessage({ type: 'open', link }))
      return open.postMessage({ type: 'open', link })
    }
    return self.clients.openWindow(target)
  })())
})
