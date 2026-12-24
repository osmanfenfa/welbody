// Free Health Care for one patient: programmes they are covered by, suggestions from
// their age or pregnancy record, and (for triage and the admin) enrolment.
import { useState } from 'react'
import { BadgeCheck, HeartHandshake } from 'lucide-react'
import { endFreeCare, enrolFreeCare, freeCareProgrammes, patientFreeCare } from '../api/ops'
import { useAuth } from '../contexts/AuthContext'
import { FormError } from './form'
import { LoadError, Pill, Table } from './ui'
import { attempt, useApi } from '../utils/useApi'
import { fmtDate } from '../utils/dates'

export default function FreeCarePanel({ patientId, compact = false }) {
  const { can } = useAuth()
  const enrol = can('freecare.enrol')
  const { data, error, loading, reload } = useApi(() => patientFreeCare(patientId), patientId)
  const programmes = useApi(freeCareProgrammes, 'programmes')
  const [form, setForm] = useState({ programme: '', evidence: '', evidence_reference: '', valid_until: '' })
  const [actionError, setActionError] = useState('')
  if (!patientId) return null
  if (loading) return <p className="text-sm text-slate-400">Checking free care…</p>
  const list = programmes.data?.programmes || []
  const evidence = list.find(p => p.name === form.programme)?.evidence || []
  const choose = (name, until = '') => setForm({ programme: name, evidence: '', evidence_reference: '', valid_until: until || '' })

  return (
    <div className="space-y-3">
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      <div className="flex flex-wrap items-center gap-2">
        {data?.covered
          ? data.active_programmes.map(p => <Pill key={p} tone="green"><BadgeCheck className="h-3 w-3" aria-hidden="true" />Free care: {p}</Pill>)
          : <Pill tone="slate">Not covered by free care</Pill>}
      </div>

      {enrol && (data?.suggestions || []).map(s => (
        <div key={s.programme} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm">
          <span className="text-green-800"><b>Looks eligible:</b> {s.programme} ({s.reason})</span>
          <button type="button" className="btn-secondary" onClick={() => choose(s.programme, s.valid_until)}>Enrol</button>
        </div>
      ))}

      {enrol && (
        <form className="space-y-3 rounded-lg border border-slate-200 p-3" onSubmit={async e => {
          e.preventDefault()
          const body = { ...form, evidence_reference: form.evidence_reference || undefined, valid_until: form.valid_until || undefined }
          if (await attempt(() => enrolFreeCare(patientId, body), setActionError, 'Could not enrol')) { choose(''); reload() }
        }}>
          <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-900"><HeartHandshake className="h-4 w-4 text-primary-600" aria-hidden="true" />Enrol in a programme</p>
          <div><label className="label" htmlFor={`fc-p-${patientId}`}>Programme</label>
            <select id={`fc-p-${patientId}`} className="input" value={form.programme} onChange={e => choose(e.target.value)} required>
              <option value="">Choose</option>{list.map(p => <option key={p.name} disabled={data?.active_programmes.includes(p.name)}>{p.name}</option>)}
            </select></div>
          {form.programme && (
            <>
              <fieldset><legend className="label">Proof seen</legend>
                <div className="grid grid-cols-1 gap-1.5">
                  {evidence.map(ev => (
                    <label key={ev} className="flex min-h-[44px] items-center gap-2 rounded-lg border border-slate-200 px-3 text-sm">
                      <input type="radio" name={`ev-${patientId}`} checked={form.evidence === ev} onChange={() => setForm(f => ({ ...f, evidence: ev }))} required />{ev}
                    </label>
                  ))}
                </div></fieldset>
              <div><label className="label" htmlFor={`fc-r-${patientId}`}>Card or document number (optional)</label><input id={`fc-r-${patientId}`} className="input" value={form.evidence_reference} onChange={e => setForm(f => ({ ...f, evidence_reference: e.target.value }))} /></div>
              <div><label className="label" htmlFor={`fc-u-${patientId}`}>Covered until (optional)</label><input id={`fc-u-${patientId}`} type="date" className="input" value={form.valid_until} onChange={e => setForm(f => ({ ...f, valid_until: e.target.value }))} /></div>
              <button type="submit" className="btn-primary w-full justify-center" disabled={!form.evidence}>Enrol</button>
            </>
          )}
        </form>
      )}

      {!compact && (data?.enrolments || []).length > 0 && (
        <Table head={['Programme', 'Proof', 'Covered', 'Status', ...(enrol ? [''] : [])]}>
          {data.enrolments.map(e => (
            <tr key={e.enrolment_id}>
              <td className="table-td font-medium text-slate-900">{e.programme}</td>
              <td className="table-td text-slate-500">{e.evidence}{e.evidence_reference ? ` · ${e.evidence_reference}` : ''}</td>
              <td className="table-td whitespace-nowrap text-slate-500">{fmtDate(e.valid_from)} – {e.valid_until ? fmtDate(e.valid_until) : 'open'}</td>
              <td className="table-td"><Pill tone={e.active ? 'green' : 'slate'}>{e.status}</Pill></td>
              {enrol && <td className="table-td text-right">{e.active && (
                <button type="button" className="btn-ghost px-2 text-xs text-red-600" onClick={async () => {
                  if (window.confirm(`End ${e.programme} cover?`) && await attempt(() => endFreeCare(e.enrolment_id), setActionError)) reload()
                }}>End</button>)}</td>}
            </tr>
          ))}
        </Table>
      )}
    </div>
  )
}
