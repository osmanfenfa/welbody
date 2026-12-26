// Shift handover in SBAR form: Situation, Background, Assessment, Recommendation.
// The next shift reads and acknowledges each note.
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CheckCircle2, PenLine } from 'lucide-react'
import { acknowledgeHandover, getHandover, writeHandover } from '../../api/ops'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import { LoadError, MyPatientSelect, Pill, Tabs, Paged } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDateTime } from '../../utils/dates'

const SBAR = [
  ['situation', 'S · Situation', 'What is happening now? e.g. Day 2 post-op, stable, pain controlled', true],
  ['background', 'B · Background', 'Why are they here, key history, allergies'],
  ['assessment', 'A · Assessment', 'Latest vitals and what you think is going on'],
  ['recommendation', 'R · Recommendation', 'What the next shift should do or watch for'],
]

function Write({ onSaved, preset }) {
  const [form, setForm] = useState({ patient_id: preset || '', situation: '', background: '', assessment: '', recommendation: '' })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  return (
    <form className="card mx-auto max-w-2xl space-y-3 p-4" onSubmit={async e => {
      e.preventDefault(); setSaving(true)
      const ok = await attempt(() => writeHandover(form), setError, 'Could not save the handover')
      setSaving(false)
      if (ok) { setForm({ patient_id: '', situation: '', background: '', assessment: '', recommendation: '' }); onSaved() }
    }}>
      <FormError error={error} />
      <div><label className="label">Patient</label><MyPatientSelect value={form.patient_id} onChange={v => setForm(f => ({ ...f, patient_id: v }))} /></div>
      {SBAR.map(([k, label, hint, required]) => (
        <div key={k}>
          <label className="label" htmlFor={`sb-${k}`}>{label}{required && <span className="text-red-500"> *</span>}</label>
          <textarea id={`sb-${k}`} rows={k === 'situation' ? 3 : 2} className="input" placeholder={hint} value={form[k]}
            onChange={e => setForm(f => ({ ...f, [k]: e.target.value }))} required={required} minLength={required ? 3 : undefined} maxLength={4000} />
        </div>
      ))}
      <button type="submit" className="btn-primary w-full justify-center" disabled={saving || !form.patient_id}><PenLine className="h-4 w-4" aria-hidden="true" />{saving ? 'Saving…' : 'Save handover'}</button>
    </form>
  )
}

function Notes({ hours }) {

  const { data, error, loading, reload } = useApi(() => getHandover({ hours }), hours)
  const [actionError, setActionError] = useState('')
  if (loading) return <PageLoader />
  const notes = data?.notes || []
  return (
    <div className="mx-auto max-w-2xl space-y-3">
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {notes.length === 0 && <p className="card px-4 py-10 text-center text-sm text-slate-500">No handover notes for your patients in the last {hours} hours.</p>}
      <Paged className="space-y-3">
        {notes.map(n => (
          <article key={n.note_id} className={`card p-4 ${n.acknowledged_at ? '' : 'border-amber-200'}`}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <Link to={`/patients/${n.patient_id}`} className="font-semibold text-primary-700 hover:underline">{n.patient_name}</Link>
                <p className="text-xs text-slate-500">{n.bed || 'Not in a bed'} · {n.author_name} ({(n.author_role || '').toLowerCase()}) · {fmtDateTime(n.created_at)}</p>
              </div>
              {n.acknowledged_at ? <Pill tone="green">Seen by {n.acknowledged_by_name}</Pill> : <Pill tone="amber">Not acknowledged</Pill>}
            </div>
            <dl className="mt-2 space-y-1.5 text-sm">
              {SBAR.map(([k, label]) => n[k] && (
                <div key={k} className="grid grid-cols-[1.5rem_1fr] gap-1">
                  <dt className="font-bold text-primary-700" title={label}>{label[0]}</dt><dd className="whitespace-pre-line text-slate-700">{n[k]}</dd>
                </div>
              ))}
            </dl>
            {!n.acknowledged_at && (
              <button type="button" className="btn-secondary mt-3 w-full justify-center sm:w-auto" onClick={async () => {
                if (await attempt(() => acknowledgeHandover(n.note_id), setActionError)) reload()
              }}><CheckCircle2 className="h-4 w-4" aria-hidden="true" />I have taken over</button>
            )}
          </article>
        ))}
      </Paged>
    </div>
  )
}

export default function Handover() {
  const { can } = useAuth()
  const [params] = useSearchParams()
  const preset = params.get('patient') || ''
  const [tab, setTab] = useState(preset && can('handover.write') ? 'write' : '24')
  const [stamp, setStamp] = useState(0)
  const tabs = [{ value: '24', label: 'Last 24 hours' }, { value: '72', label: '3 days' },
    ...(can('handover.write') ? [{ value: 'write', label: 'Write handover', icon: PenLine }] : [])]
  return (
    <div className="space-y-3">
      <div className="mx-auto max-w-2xl"><Tabs tabs={tabs} value={tab} onChange={setTab} label="Handover" /></div>
      {tab === 'write'
        ? <Write preset={preset} onSaved={() => { setStamp(s => s + 1); setTab('24') }} />
        : <Notes key={`${tab}-${stamp}`} hours={Number(tab)} />}
    </div>
  )
}
