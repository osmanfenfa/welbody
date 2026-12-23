import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, ShieldAlert, Siren, Search, ShieldCheck, CheckCircle2 } from 'lucide-react'
import { acknowledgeAlert, listAudit, listEmergencyAccess, listSecurityAlerts, reviewEmergencyAccess } from '../../api/admin'
import { mfaStatus } from '../../api/auth'
import Badge from '../../components/Badge'
import EmptyState from '../../components/EmptyState'
import { PageLoader } from '../../components/LoadingSpinner'
import Modal from '../../components/Modal'
import { Field, FormActions, FormError } from '../../components/form'
import { fmtDateTime } from '../../utils/dates'
import { errorMessage } from '../../utils/files'

const TABS = [
  { key: 'alerts', label: 'Alerts', icon: AlertTriangle },
  { key: 'emergency', label: 'Emergency access', icon: Siren },
  { key: 'access', label: 'Who opened a record', icon: Search },
]
const PAGE = 50

export default function SecurityCenter() {
  const [tab, setTab] = useState('alerts')
  const [counts, setCounts] = useState({ alerts: 0, emergency: 0 })
  const [mfa, setMfa] = useState(null)

  const refreshCounts = useCallback(() => {
    Promise.all([listSecurityAlerts({ open_only: true, limit: 1 }), listEmergencyAccess({ pending_only: true, limit: 1 })])
      .then(([a, e]) => setCounts({ alerts: a.data.open, emergency: e.data.pending }))
      .catch(() => {})
  }, [])
  useEffect(() => { refreshCounts(); mfaStatus().then((r) => setMfa(r.data)).catch(() => {}) }, [refreshCounts])

  return (
    <div className="space-y-4">
      {mfa && (
        <div className={`card px-4 py-3 flex items-center gap-3 text-sm ${mfa.enabled ? '' : 'border-amber-300 bg-amber-50'}`}>
          <ShieldCheck className={`h-5 w-5 ${mfa.enabled ? 'text-green-600' : 'text-amber-600'}`} aria-hidden="true" />
          {mfa.enabled
            ? <span>Two-step sign-in is on. {mfa.recovery_codes_left} recovery code{mfa.recovery_codes_left === 1 ? '' : 's'} left.</span>
            : <span>Two-step sign-in is off for your account. It is turned on at your next sign-in.</span>}
        </div>
      )}

      <div role="tablist" aria-label="Security" className="flex gap-1 border-b border-slate-200">
        {TABS.map((t) => {
          const count = counts[t.key]
          return (
            <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
              className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 -mb-px ${tab === t.key ? 'border-primary-600 text-primary-700' : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
              <t.icon className="h-4 w-4" aria-hidden="true" />{t.label}
              {count > 0 && <span className="rounded-full bg-red-100 px-1.5 text-xs text-red-700">{count}</span>}
            </button>
          )
        })}
      </div>

      <div role="tabpanel">
        {tab === 'alerts' && <Alerts onChange={refreshCounts} />}
        {tab === 'emergency' && <Emergency onChange={refreshCounts} />}
        {tab === 'access' && <RecordAccess />}
      </div>
    </div>
  )
}

function Pager({ page, total, setPage }) {
  if (total <= PAGE) return null
  const last = Math.ceil(total / PAGE) - 1
  return (
    <div className="flex items-center justify-between px-4 py-2 border-t border-slate-100 text-sm text-slate-500">
      <span>{page * PAGE + 1}–{Math.min(total, (page + 1) * PAGE)} of {total}</span>
      <div className="flex gap-2">
        <button className="btn-secondary py-1" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
        <button className="btn-secondary py-1" disabled={page >= last} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </div>
  )
}

function Alerts({ onChange }) {
  const [openOnly, setOpenOnly] = useState(true)
  const [page, setPage] = useState(0)
  const [data, setData] = useState(null)

  const load = useCallback(() => {
    listSecurityAlerts({ open_only: openOnly, skip: page * PAGE, limit: PAGE }).then((r) => setData(r.data)).catch(() => setData({ alerts: [], total: 0 }))
  }, [openOnly, page])
  useEffect(() => { load() }, [load])

  const ack = async (id) => { await acknowledgeAlert(id); load(); onChange() }

  if (!data) return <PageLoader />
  return (
    <div className="card overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2 border-b border-slate-100 text-sm">
        <span className="text-slate-500">{data.total} alert{data.total === 1 ? '' : 's'}</span>
        <label className="flex items-center gap-2 text-slate-600">
          <input type="checkbox" checked={openOnly} onChange={(e) => { setOpenOnly(e.target.checked); setPage(0) }} /> Open only
        </label>
      </div>
      {data.alerts.length === 0 ? <EmptyState title="No alerts" /> : (
        <ul className="divide-y divide-slate-100">
          {data.alerts.map((a) => (
            <li key={a.id} className="px-4 py-3 flex items-start gap-3">
              <ShieldAlert className={`h-5 w-5 shrink-0 mt-0.5 ${a.severity === 'critical' ? 'text-red-600' : 'text-amber-500'}`} aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-slate-900">{a.message}</p>
                <p className="text-xs text-slate-500">
                  <Badge label={a.severity} color={a.severity === 'critical' ? 'red' : 'yellow'} /> {fmtDateTime(a.created_at)}
                  {a.acknowledged_at && <> · Acknowledged by {a.acknowledged_by}</>}
                </p>
              </div>
              {!a.acknowledged_at && <button className="btn-secondary text-xs py-1.5" onClick={() => ack(a.id)}>Acknowledge</button>}
            </li>
          ))}
        </ul>
      )}
      <Pager page={page} total={data.total} setPage={setPage} />
    </div>
  )
}

function Emergency({ onChange }) {
  const [pendingOnly, setPendingOnly] = useState(true)
  const [page, setPage] = useState(0)
  const [data, setData] = useState(null)
  const [reviewing, setReviewing] = useState(null)

  const load = useCallback(() => {
    listEmergencyAccess({ pending_only: pendingOnly, skip: page * PAGE, limit: PAGE }).then((r) => setData(r.data)).catch(() => setData({ grants: [], total: 0 }))
  }, [pendingOnly, page])
  useEffect(() => { load() }, [load])

  if (!data) return <PageLoader />
  return (
    <div className="card overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2 border-b border-slate-100 text-sm">
        <span className="text-slate-500">{data.total} request{data.total === 1 ? '' : 's'}</span>
        <label className="flex items-center gap-2 text-slate-600">
          <input type="checkbox" checked={pendingOnly} onChange={(e) => { setPendingOnly(e.target.checked); setPage(0) }} /> Not reviewed only
        </label>
      </div>
      {data.grants.length === 0 ? <EmptyState title="Nothing to review" /> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 border-b border-slate-100">
              <tr><th className="table-th">When</th><th className="table-th">Doctor</th><th className="table-th">Patient</th><th className="table-th">Reason</th><th className="table-th">Status</th><th className="table-th"><span className="sr-only">Actions</span></th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.grants.map((g) => (
                <tr key={g.id}>
                  <td className="table-td whitespace-nowrap">{fmtDateTime(g.created_at)}</td>
                  <td className="table-td">{g.username}</td>
                  <td className="table-td">{g.patient_name || '—'} <span className="font-mono text-xs text-slate-400">{g.patient_id}</span></td>
                  <td className="table-td max-w-xs">{g.reason}</td>
                  <td className="table-td whitespace-nowrap">
                    {g.reviewed_at ? <Badge label={`Reviewed by ${g.reviewed_by}`} color="green" />
                      : g.active ? <Badge label={`Open until ${fmtDateTime(g.expires_at)}`} color="orange" /> : <Badge label="Ended" color="gray" />}
                  </td>
                  <td className="table-td text-right">{!g.reviewed_at && <button className="btn-secondary text-xs py-1.5" onClick={() => setReviewing(g)}>Review</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager page={page} total={data.total} setPage={setPage} />
      <Modal open={!!reviewing} onClose={() => setReviewing(null)} title="Review emergency access">
        {reviewing && <ReviewForm grant={reviewing} onDone={() => { setReviewing(null); load(); onChange() }} onCancel={() => setReviewing(null)} />}
      </Modal>
    </div>
  )
}

function ReviewForm({ grant, onDone, onCancel }) {
  const [note, setNote] = useState('')
  const [endNow, setEndNow] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    setSaving(true); setError('')
    try { await reviewEmergencyAccess(grant.id, note, endNow); onDone() }
    catch (err) { setError(errorMessage(err, 'Could not save')) }
    finally { setSaving(false) }
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
        <p><b>{grant.username}</b> opened <b>{grant.patient_name || grant.patient_id}</b></p>
        <p className="text-slate-600 mt-1">“{grant.reason}”</p>
      </div>
      <FormError error={error} />
      <Field label="Note"><textarea className="input" rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Confirmed with A&E" /></Field>
      {grant.active && (
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={endNow} onChange={(e) => setEndNow(e.target.checked)} /> End the access now
        </label>
      )}
      <FormActions saving={saving} onCancel={onCancel} label="Mark reviewed" icon={CheckCircle2} />
    </form>
  )
}

function RecordAccess() {
  const [pid, setPid] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const [result, setResult] = useState({ key: null, data: null })
  const key = `${query}|${page}`
  const loading = !!query && result.key !== key
  const data = result.key === key ? result.data : null

  useEffect(() => {
    if (!query) return
    let live = true
    listAudit({ patient_id: query, skip: page * PAGE, limit: PAGE })
      .then((r) => { if (live) setResult({ key: `${query}|${page}`, data: r.data }) })
      .catch(() => { if (live) setResult({ key: `${query}|${page}`, data: { logs: [], total: 0 } }) })
    return () => { live = false }
  }, [query, page])

  return (
    <div className="space-y-3">
      <form onSubmit={(e) => { e.preventDefault(); setPage(0); setQuery(pid.trim()) }} className="flex gap-2 max-w-md">
        <label htmlFor="access-pid" className="sr-only">Patient ID</label>
        <input id="access-pid" className="input" placeholder="Patient ID, e.g. PAT-20261223-0001" value={pid} onChange={(e) => setPid(e.target.value)} />
        <button className="btn-primary" disabled={!pid.trim()}><Search className="h-4 w-4" aria-hidden="true" /> Show</button>
      </form>
      {loading ? <PageLoader /> : data && (
        <div className="card overflow-hidden">
          {data.logs.length === 0 ? <EmptyState title="No one has opened this record" /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 border-b border-slate-100">
                  <tr><th className="table-th">When</th><th className="table-th">Who</th><th className="table-th">What</th><th className="table-th">From</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.logs.map((l) => (
                    <tr key={l.id}>
                      <td className="table-td whitespace-nowrap">{fmtDateTime(l.created_at)}</td>
                      <td className="table-td">{l.username || '—'}</td>
                      <td className="table-td">
                        <span className={l.event_type === 'BREAK_GLASS' ? 'font-semibold text-red-700' : ''}>
                          {l.event_type === 'PHI_ACCESS' ? 'Viewed' : l.event_type === 'PHI_CHANGE' ? 'Changed' : l.event_type.replace(/_/g, ' ').toLowerCase()}
                        </span>
                        <span className="block text-xs text-slate-400 font-mono">{l.endpoint}</span>
                      </td>
                      <td className="table-td text-xs text-slate-500">{l.ip_address || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager page={page} total={data.total} setPage={setPage} />
        </div>
      )}
    </div>
  )
}
