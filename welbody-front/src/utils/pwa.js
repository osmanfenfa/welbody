// Installing Welbody as an app on the phone's home screen, and phone notifications.
import { useSyncExternalStore } from 'react'
import { subscribePush } from './push'

let deferredPrompt = null
const listeners = new Set()
const emit = () => listeners.forEach(fn => fn())

if (typeof window !== 'undefined') {
  // Chrome and Edge on Android offer installation through this event.
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    deferredPrompt = e
    emit()
  })
  window.addEventListener('appinstalled', () => { deferredPrompt = null; emit() })
}

export const isStandalone = () =>
  typeof window !== 'undefined' &&
  (window.matchMedia?.('(display-mode: standalone)').matches || window.navigator.standalone === true)

export const isIOS = () => typeof navigator !== 'undefined' && /iphone|ipad|ipod/i.test(navigator.userAgent)

function subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn) }

// "install" (a button can install), "ios" (show the Share > Add to Home Screen hint), or null.
export function useInstall() {
  const ready = useSyncExternalStore(subscribe, () => !!deferredPrompt, () => false)
  if (isStandalone()) return { mode: null, install: null }
  if (ready) {
    return {
      mode: 'install',
      install: async () => {
        const prompt = deferredPrompt
        deferredPrompt = null
        emit()
        await prompt.prompt()
        return prompt.userChoice
      },
    }
  }
  return { mode: isIOS() ? 'ios' : null, install: null }
}

export const notificationsSupported = () => typeof window !== 'undefined' && 'Notification' in window

export async function enablePhoneNotifications() {
  if (!notificationsSupported()) return 'unsupported'
  const permission = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission()
  if (permission === 'granted') subscribePush() // alerts also when the app is closed
  return permission
}

// Shows a notification on the phone or computer. Through the service worker when there is
// one (works when the app is in the background and on Android), else directly.
export async function showSystemNotification({ title, body, link, tag }) {
  if (!notificationsSupported() || Notification.permission !== 'granted') return
  const options = { body: body || '', tag, data: { link: link || '/notifications' }, icon: '/icons/icon-192.png', badge: '/icons/badge-72.png' }
  try {
    const reg = await navigator.serviceWorker?.getRegistration()
    if (reg) { await reg.showNotification(title, options); return }
  } catch { /* fall back below */ }
  try { new Notification(title, options) } catch { /* some browsers only allow the service worker */ }
}
