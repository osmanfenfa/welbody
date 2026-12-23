import { useEffect, useState, useSyncExternalStore } from 'react'
import { WifiOff, RefreshCw, CheckCircle2, AlertTriangle, X } from 'lucide-react'
import { discardFailed, flushOutbox, onOutboxChange, outbox } from '../utils/offline'
import { useT } from '../i18n/I18nProvider'

const subscribeOnline = (fn) => {
  window.addEventListener('online', fn)
  window.addEventListener('offline', fn)
  return () => { window.removeEventListener('online', fn); window.removeEventListener('offline', fn) }
}

// Shows when the device is offline or has changes waiting to be sent.
export default function OfflineBanner() {
  const { t } = useT()
  const online = useSyncExternalStore(subscribeOnline, () => navigator.onLine)
  const [items, setItems] = useState(outbox)
  const [syncing, setSyncing] = useState(false)
  const [justSynced, setJustSynced] = useState(false)

  useEffect(() => onOutboxChange(() => setItems(outbox())), [])
  useEffect(() => {
    if (!online) return
    flushOutbox()
    const timer = setInterval(() => flushOutbox(), 30_000)
    return () => clearInterval(timer)
  }, [online])

  const pending = items.filter((i) => !i.error)
  const failed = items.filter((i) => i.error)

  const sync = async () => {
    setSyncing(true)
    await flushOutbox()
    setSyncing(false)
    if (!outbox().filter((i) => !i.error).length) { setJustSynced(true); setTimeout(() => setJustSynced(false), 3000) }
  }

  if (online && !items.length && !justSynced) return null
  return (
    <div role="status" aria-live="polite"
      className={`px-4 py-2 text-sm flex flex-wrap items-center gap-x-3 gap-y-1 border-b ${online ? 'bg-sky-50 border-sky-200 text-sky-900' : 'bg-amber-50 border-amber-200 text-amber-900'}`}>
      {!online && <span className="flex items-center gap-2"><WifiOff className="h-4 w-4" aria-hidden="true" />{t('offline.banner')}</span>}
      {justSynced && online && <span className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-green-600" aria-hidden="true" />{t('offline.synced')}</span>}
      {pending.length > 0 && <span className="font-medium">{t('offline.pending', { count: pending.length })}</span>}
      {pending.length > 0 && online && (
        <button type="button" onClick={sync} disabled={syncing} className="inline-flex items-center gap-1 font-medium underline">
          <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} aria-hidden="true" />{syncing ? t('offline.syncing') : t('offline.syncNow')}
        </button>
      )}
      {failed.length > 0 && (
        <span className="flex flex-wrap items-center gap-2 text-red-700">
          <AlertTriangle className="h-4 w-4" aria-hidden="true" />{t('offline.failed', { count: failed.length })}:
          {failed.map((f) => (
            <span key={f.id} className="inline-flex items-center gap-1 rounded bg-white/70 px-1.5 py-0.5 text-xs">
              {f.label}: {f.error}
              <button type="button" onClick={() => discardFailed(f.id)} aria-label={t('common.close')}><X className="h-3 w-3" /></button>
            </span>
          ))}
        </span>
      )}
    </div>
  )
}
