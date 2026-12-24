// Small pieces shared by the operations pages: status pills, compact tables that fit a
// phone, page tabs, a section header, and a patient chooser that works for every role.
import { useEffect, useState } from 'react'
import { AlertCircle, RefreshCw } from 'lucide-react'
import { getMyAssignments } from '../api/nursing'
import { useAuth } from '../contexts/AuthContext'
import PatientPicker from './PatientPicker'

const TONES = {
  green: 'bg-green-50 text-green-700 ring-green-600/20',
  amber: 'bg-amber-50 text-amber-800 ring-amber-600/20',
  orange: 'bg-orange-50 text-orange-700 ring-orange-600/20',
  red: 'bg-red-50 text-red-700 ring-red-600/20',
  blue: 'bg-blue-50 text-blue-700 ring-blue-600/20',
  slate: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  purple: 'bg-purple-50 text-purple-700 ring-purple-600/20',
}

export function Pill({ tone = 'slate', children, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${TONES[tone] || TONES.slate} ${className}`}>
      {children}
    </span>
  )
}

// A table that fits a phone: small text and padding, scrolls sideways if it must.
// Mark less important columns with className="hidden sm:table-cell".
export function Table({ head, children, empty, caption }) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-left">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="border-b border-slate-100 bg-slate-50/60">
          <tr>{head.map((h, i) => {
            const [label, cls] = Array.isArray(h) ? h : [h, '']
            return <th key={i} scope="col" className={`table-th ${cls}`}>{label}</th>
          })}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
      {empty && <p className="px-4 py-8 text-center text-sm text-slate-500">{empty}</p>}
    </div>
  )
}

export function Tabs({ tabs, value, onChange, label = 'Views' }) {
  return (
    <div role="tablist" aria-label={label} className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1">
      {tabs.map(t => {
        const on = value === t.value
        return (
          <button key={t.value} type="button" role="tab" aria-selected={on} onClick={() => onChange(t.value)}
            className={`inline-flex min-h-[40px] shrink-0 items-center gap-1.5 rounded-full px-3.5 text-sm font-medium transition ${on ? 'bg-primary-600 text-white shadow-sm' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50'}`}>
            {t.icon && <t.icon className="h-4 w-4" aria-hidden="true" />}{t.label}
            {t.count > 0 && <span className={`rounded-full px-1.5 text-[11px] font-semibold ${on ? 'bg-white/25' : 'bg-red-500 text-white'}`}>{t.count}</span>}
          </button>
        )
      })}
    </div>
  )
}

export function SectionTitle({ children, action, hint }) {
  return (
    <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
      <div>
        <h2 className="text-sm font-semibold text-slate-900">{children}</h2>
        {hint && <p className="text-xs text-slate-500">{hint}</p>}
      </div>
      {action}
    </div>
  )
}

export function LoadError({ error, onRetry }) {
  if (!error) return null
  return (
    <div role="alert" className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
      <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" /><span className="flex-1">{error}</span>
      {onRetry && <button type="button" onClick={onRetry} className="btn-ghost px-2 py-1 text-red-700"><RefreshCw className="h-4 w-4" aria-hidden="true" />Retry</button>}
    </div>
  )
}

export function Stat({ label, value, tone = 'slate' }) {
  const color = { red: 'text-red-600', amber: 'text-amber-600', green: 'text-green-600', slate: 'text-slate-900', blue: 'text-blue-600' }[tone]
  return (
    <div className="card px-3 py-2.5">
      <p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`text-xl font-bold ${color}`}>{value}</p>
    </div>
  )
}

// Nurses and surgeons choose from the patients assigned to them; other roles search.
export function MyPatientSelect({ value, onChange }) {
  const { can } = useAuth()
  const searchable = can('patient.lookup')
  const [mine, setMine] = useState([])
  useEffect(() => {
    if (searchable) return undefined
    let live = true
    getMyAssignments().then(r => {
      if (!live) return
      const rows = (r.data.assignments || r.data || []).filter(a => String(a.status).toLowerCase().includes('active'))
      const seen = new Map(rows.map(a => [a.patient_id, a.patient_name || a.patient_id]))
      setMine([...seen].map(([id, name]) => ({ id, name })))
    }).catch(() => {})
    return () => { live = false }
  }, [searchable])
  if (searchable) return <PatientPicker value={value} onChange={onChange} />
  return (
    <select className="input" value={value} onChange={e => onChange(e.target.value)} required>
      <option value="">{mine.length ? 'Select one of your patients' : 'No patients assigned to you'}</option>
      {mine.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select>
  )
}
