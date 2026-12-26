import { useState, useEffect } from 'react'
import { Search, CheckCircle, Pill, AlertTriangle } from 'lucide-react'
import { prescriptionQueue, pharmacySummary } from '../../api/pharmacy'
import { cacheGet, cacheSet, isNetworkError, sendOrQueue } from '../../utils/offline'
import { useT } from '../../i18n/I18nProvider'
import { fmtTime } from '../../utils/dates'
import Badge from '../../components/Badge'
import StatCard from '../../components/StatCard'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { fmtDateTime } from '../../utils/dates'
import { errorMessage } from '../../utils/files'
import { LoadError, SeeMore } from '../../components/ui'
import { usePages } from '../../utils/usePages'

const VIEWS = [
  { key: 'pending', label: 'To dispense' },
  { key: 'dispensed', label: 'Dispensed' },
  { key: 'all', label: 'All' },
]

export default function Prescriptions() {
  const [view, setView] = useState('pending')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('') // the search, once typing pauses
  const [summary, setSummary] = useState(null)
  const [dispensing, setDispensing] = useState(null)
  const [message, setMessage] = useState(null)
  const [queuedIds, setQueuedIds] = useState(() => new Set())
  const { t } = useT()

  useEffect(() => { const t = setTimeout(() => setQuery(search), 250); return () => clearTimeout(t) }, [search])

  // Offline, the first 100 of the list as last loaded are shown (cachedAt: when that was).
  const { rows: items, data, loading, error, more, reload: load } = usePages(async page => {
    const cacheName = `rx:${view}:${query}`
    try {
      const [q, s] = await Promise.all([prescriptionQueue({ ...page, status: view, q: query || undefined }), pharmacySummary()])
      const rows = q.data.prescriptions || []
      const total = q.data.total || 0
      setSummary(s.data)
      if (!page.skip) cacheSet(cacheName, { items: rows.slice(0, 100), total, summary: s.data })
      return { rows, total }
    } catch (err) {
      const cached = !page.skip && isNetworkError(err) && cacheGet(cacheName)
      if (!cached) throw err
      setSummary(cached.data.summary)
      return { rows: cached.data.items, total: cached.data.items.length, count: cached.data.total, cachedAt: cached.at }
    }
  }, `${view}|${query}`)
  const total = data?.count ?? data?.total ?? 0
  const cachedAt = data?.cachedAt

  const handleDispense = async (rx) => {
    setDispensing(rx.prescription_id); setMessage(null)
    try {
      const res = await sendOrQueue({ url: `/pharmacy/prescriptions/${rx.prescription_id}/dispense`,
        label: `${rx.medication_name} → ${rx.patient_name}` })
      if (res.queued) {
        setQueuedIds((s) => new Set(s).add(rx.prescription_id))
        setMessage({ ok: true, text: t('offline.queuedDispense') })
      } else {
        const data = res.data
        setMessage({ ok: true, text: `Dispensed ${data.quantity} × ${rx.medication_name} to ${rx.patient_name}. ${data.remaining} left in stock.` })
        load()
      }
    } catch (e) {
      setMessage({ ok: false, text: errorMessage(e, 'Dispense failed') })
    } finally { setDispensing(null) }
  }

  return (
    <div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <StatCard label="Waiting to dispense" value={summary?.pending} icon={Pill} color="primary" />
        <StatCard label="Dispensed today" value={summary?.dispensed_today} icon={CheckCircle} color="green" />
        <StatCard label="Drugs at or below reorder level" value={summary?.low_stock} icon={AlertTriangle} color="orange" />
      </div>

      <div className="flex flex-col sm:flex-row gap-3 mb-4">
        <div className="flex gap-2">
          {VIEWS.map(v => (
            <button key={v.key} onClick={() => setView(v.key)} aria-pressed={view === v.key}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${view === v.key ? 'bg-primary-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'}`}>
              {v.label}
            </button>
          ))}
        </div>
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search patient, medication or prescription ID…" value={search} onChange={e => setSearch(e.target.value)} />
        </div>
      </div>

      {cachedAt && (
        <p role="status" className="text-sm rounded-lg px-3 py-2 mb-4 border text-amber-800 bg-amber-50 border-amber-200">{t('offline.cached', { time: fmtTime(new Date(cachedAt)) })}</p>
      )}
      {message && (
        <p className={`text-sm rounded-lg px-3 py-2 mb-4 border ${message.ok ? 'text-green-700 bg-green-50 border-green-200' : 'text-red-600 bg-red-50 border-red-200'}`}>{message.text}</p>
      )}

      <LoadError error={error} onRetry={load} />
      {loading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 text-xs text-slate-500">{total} prescription{total !== 1 ? 's' : ''}</div>
          {items.length === 0 ? (
            <EmptyState title={view === 'pending' ? 'Nothing waiting to be dispensed' : 'No prescriptions'}
              description={view === 'pending' ? 'New prescriptions from doctors appear here.' : ''} />
          ) : (
            <div className="divide-y divide-slate-100">
              {items.map(m => (
                <div key={m.prescription_id} className="px-5 py-4 flex flex-col md:flex-row md:items-start justify-between gap-4">
                  <div className="flex gap-3 min-w-0">
                    <div className="p-2 bg-primary-50 rounded-lg shrink-0 mt-0.5"><Pill className="h-4 w-4 text-primary-600" /></div>
                    <div className="min-w-0">
                      <p className="font-medium text-slate-900 text-sm">{m.medication_name} <span className="text-slate-500 font-normal">· {m.dose}</span></p>
                      <p className="text-xs text-slate-500">{m.route} · {m.frequency?.replace(/_/g, ' ')}{m.duration ? ` · ${m.duration}` : ''} · qty {m.total_quantity || 1}</p>
                      {m.instructions && <p className="text-xs text-slate-500 mt-0.5">{m.instructions}</p>}
                      <p className="text-xs text-slate-700 mt-1.5">
                        <span className="font-medium">{m.patient_name}</span> <span className="font-mono text-slate-400">{m.patient_id}</span>
                      </p>
                      {m.allergies && <p className="mt-1 text-xs font-semibold text-red-600">⚠ Allergies: {m.allergies}</p>}
                      <p className="text-xs text-slate-400 mt-0.5">Prescribed by {m.doctor_name} · {fmtDateTime(m.prescribed_date)}{m.dispensed_date ? ` · dispensed ${fmtDateTime(m.dispensed_date)}` : ''}</p>
                    </div>
                  </div>
                  <div className="flex md:flex-col items-center md:items-end gap-2 shrink-0">
                    <Badge status={m.status} />
                    {(m.status === 'issued' || m.status === 'draft') && (
                      <>
                        <span className={`text-xs ${m.in_stock == null ? 'text-red-600' : m.in_stock > 0 ? 'text-slate-500' : 'text-red-600'}`}>
                          {m.in_stock == null ? 'Not in inventory' : `${m.in_stock} in stock`}
                        </span>
                        <button onClick={() => handleDispense(m)} disabled={dispensing === m.prescription_id || queuedIds.has(m.prescription_id)} className="btn-primary text-xs py-1.5">
                          <CheckCircle className="h-3 w-3" />{queuedIds.has(m.prescription_id) ? 'Waiting to sync' : dispensing === m.prescription_id ? 'Dispensing…' : 'Dispense'}
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
          <SeeMore {...more} />
        </div>
      )}
    </div>
  )
}
