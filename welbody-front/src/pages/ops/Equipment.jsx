// Equipment: anyone can report a fault from their phone; the admin keeps the service log.
import { useState } from 'react'
import { AlertTriangle, ChevronRight, Pencil, Plus, Trash2, Wrench } from 'lucide-react'
import { addEquipment, deleteEquipment, equipmentDetail, listEquipment, recordService, reportFault, updateEquipment } from '../../api/ops'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import Modal from '../../components/Modal'
import { LoadError, Pill, SectionTitle, Stat, Table, Paged } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate, fmtDateTime } from '../../utils/dates'

const STATUS_TONE = { Working: 'green', 'Needs service': 'amber', Faulty: 'red', 'Out of service': 'slate' }
const SERVICE_TONE = { Overdue: 'red', 'Due soon': 'amber', OK: 'green', 'Not scheduled': 'slate' }
const EMPTY = { name: '', category: '', serial_number: '', location: '', status: 'Working', last_service_date: '', service_interval_days: '', next_service_date: '', notes: '' }

function Editor({ initial, onClose, onSaved }) {
  const [form, setForm] = useState({ ...EMPTY, ...Object.fromEntries(Object.entries(initial).map(([k, v]) => [k, v ?? ''])) })
  const [error, setError] = useState('')
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const field = (k, label, props = {}) => (
    <div><label className="label" htmlFor={`eq-${k}`}>{label}</label><input id={`eq-${k}`} className="input" value={form[k]} onChange={e => set(k, e.target.value)} {...props} /></div>
  )
  return (
    <Modal open onClose={onClose} title={initial.equipment_id ? `Edit ${initial.name}` : 'Add equipment'}>
      <form className="space-y-3" onSubmit={async e => {
        e.preventDefault()
        const body = Object.fromEntries(Object.keys(EMPTY).map(k => [k, form[k] === '' ? null : form[k]]))
        body.status = form.status
        body.service_interval_days = form.service_interval_days ? Number(form.service_interval_days) : null
        const ok = await attempt(() => (initial.equipment_id ? updateEquipment(initial.equipment_id, body) : addEquipment(body)), setError, 'Could not save')
        if (ok) onSaved()
      }}>
        <FormError error={error} />
        {field('name', 'Name', { required: true, minLength: 2, placeholder: 'e.g. Oxygen concentrator' })}
        {field('category', 'Type (optional)', { placeholder: 'Monitor, oxygen, lab, theatre…' })}
        {field('location', 'Where it is', { placeholder: 'e.g. Female ward' })}
        {field('serial_number', 'Serial number (optional)')}
        <div><label className="label" htmlFor="eq-status">Status</label>
          <select id="eq-status" className="input" value={form.status} onChange={e => set('status', e.target.value)}>{Object.keys(STATUS_TONE).map(s => <option key={s}>{s}</option>)}</select></div>
        {field('last_service_date', 'Last serviced', { type: 'date' })}
        {field('service_interval_days', 'Service every (days)', { type: 'number', inputMode: 'numeric', min: 1, max: 3650, placeholder: 'e.g. 180' })}
        {field('next_service_date', 'Next service (if not from the interval)', { type: 'date' })}
        <div className="flex justify-end gap-2 border-t border-slate-100 pt-3"><button type="button" className="btn-secondary" onClick={onClose}>Cancel</button><button type="submit" className="btn-primary">Save</button></div>
      </form>
    </Modal>
  )
}

function Detail({ id, onClose, onChanged, onEdit }) {
  const { can } = useAuth()
  const manage = can('equipment.manage')
  const { data, error, loading, reload } = useApi(() => equipmentDetail(id), id)
  const [fault, setFault] = useState({ description: '', status: 'Faulty' })
  const [service, setService] = useState({ kind: 'Service', description: '', done_on: '' })
  const [actionError, setActionError] = useState('')
  const done = () => { reload(); onChanged() }
  return (
    <Modal open onClose={onClose} title={data?.name || 'Equipment'}>
      {loading ? <PageLoader /> : !data ? <LoadError error={error} onRetry={reload} /> : (
        <div className="space-y-4">
          <FormError error={actionError} />
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Pill tone={STATUS_TONE[data.status]}>{data.status}</Pill>
            <Pill tone={SERVICE_TONE[data.service_state]}>Service: {data.service_state}{data.next_service_date ? ` · ${fmtDate(data.next_service_date)}` : ''}</Pill>
            <span className="text-slate-500">{[data.location, data.serial_number].filter(Boolean).join(' · ')}</span>
            {manage && <button type="button" className="btn-ghost ml-auto px-2" onClick={() => onEdit(data)}><Pencil className="h-4 w-4" aria-hidden="true" />Edit</button>}
          </div>

          {can('equipment.report') && (
            <form className="space-y-2 rounded-lg border border-red-200 bg-red-50/40 p-3" onSubmit={async e => {
              e.preventDefault()
              if (await attempt(() => reportFault(id, fault), setActionError, 'Could not report')) { setFault({ description: '', status: 'Faulty' }); done() }
            }}>
              <p className="flex items-center gap-1.5 text-sm font-semibold text-red-700"><AlertTriangle className="h-4 w-4" aria-hidden="true" />Report a problem</p>
              <textarea rows={2} className="input" placeholder="What is wrong? e.g. Alarm keeps beeping, will not power on" value={fault.description} onChange={e => setFault(f => ({ ...f, description: e.target.value }))} required minLength={3} aria-label="Problem" />
              <div className="flex gap-2">
                <select className="input flex-1" value={fault.status} onChange={e => setFault(f => ({ ...f, status: e.target.value }))} aria-label="How bad">
                  <option value="Needs service">Still usable, needs a check</option><option value="Faulty">Faulty</option><option value="Out of service">Cannot be used</option>
                </select>
                <button type="submit" className="btn-danger shrink-0">Report</button>
              </div>
            </form>
          )}

          {manage && (
            <form className="space-y-2 rounded-lg border border-slate-200 p-3" onSubmit={async e => {
              e.preventDefault()
              if (await attempt(() => recordService(id, { ...service, done_on: service.done_on || undefined }), setActionError, 'Could not save')) { setService({ kind: 'Service', description: '', done_on: '' }); done() }
            }}>
              <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-900"><Wrench className="h-4 w-4" aria-hidden="true" />Record a service or repair</p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <select className="input" value={service.kind} onChange={e => setService(s => ({ ...s, kind: e.target.value }))} aria-label="Type"><option>Service</option><option>Repair</option><option>Note</option></select>
                <input type="date" className="input" value={service.done_on} onChange={e => setService(s => ({ ...s, done_on: e.target.value }))} aria-label="Done on" />
              </div>
              <textarea rows={2} className="input" placeholder="What was done" value={service.description} onChange={e => setService(s => ({ ...s, description: e.target.value }))} required minLength={3} aria-label="What was done" />
              <p className="text-xs text-slate-500">A service or repair closes the open faults and marks it Working.</p>
              <button type="submit" className="btn-primary w-full justify-center">Save</button>
            </form>
          )}

          <div>
            <SectionTitle>History</SectionTitle>
            <Paged as="ul" step={5} className="divide-y divide-slate-100 rounded-lg border border-slate-100">
              {data.events.map(v => (
                <li key={v.event_id} className="px-3 py-2 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-900">{v.kind}{v.kind === 'Fault' && <Pill tone={v.status === 'Open' ? 'red' : 'green'} className="ml-1.5">{v.status}</Pill>}</span>
                    <span className="text-[11px] text-slate-400">{fmtDateTime(v.created_at)}</span>
                  </div>
                  <p className="text-slate-700">{v.description}</p>
                  <p className="text-[11px] text-slate-400">{v.reported_by_name}{v.resolved_by_name ? ` · fixed by ${v.resolved_by_name}` : ''}</p>
                </li>
              ))}
              {data.events.length === 0 && <li className="px-3 py-3 text-sm text-slate-400">Nothing recorded yet.</li>}
            </Paged>
          </div>
          {manage && (
            <button type="button" className="btn-ghost w-full justify-center text-red-600" onClick={async () => {
              if (window.confirm(`Delete ${data.name} and its history?`) && await attempt(() => deleteEquipment(id), setActionError)) { onChanged(); onClose() }
            }}><Trash2 className="h-4 w-4" aria-hidden="true" />Delete</button>
          )}
        </div>
      )}
    </Modal>
  )
}

export default function Equipment() {
  const { can } = useAuth()
  const manage = can('equipment.manage')
  const { data, error, loading, reload } = useApi(listEquipment, 'eq')
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(null)
  const [editing, setEditing] = useState(null)
  if (loading) return <PageLoader />
  const items = (data?.equipment || []).filter(e => !q || `${e.name} ${e.location || ''} ${e.category || ''}`.toLowerCase().includes(q.toLowerCase()))
  const s = data?.summary || {}

  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Open faults" value={s.open_faults ?? 0} tone={s.open_faults ? 'red' : 'slate'} />
        <Stat label="Not working" value={(s.Faulty || 0) + (s['Out of service'] || 0)} tone={(s.Faulty || s['Out of service']) ? 'red' : 'slate'} />
        <Stat label="Service overdue" value={s.service_overdue ?? 0} tone={s.service_overdue ? 'red' : 'slate'} />
        <Stat label="Service due soon" value={s.service_due_soon ?? 0} tone={s.service_due_soon ? 'amber' : 'slate'} />
      </div>
      <div className="flex gap-2">
        <input type="search" className="input flex-1" placeholder="Search equipment or place…" value={q} onChange={e => setQ(e.target.value)} aria-label="Search equipment" />
        {manage && <button type="button" className="btn-primary shrink-0" onClick={() => setEditing(EMPTY)}><Plus className="h-4 w-4" aria-hidden="true" />Add</button>}
      </div>
      <LoadError error={error} onRetry={reload} />
      <p className="text-xs text-slate-500">Something not working? Tap it and report the problem.</p>
      <Table head={['Equipment', 'Status', ['Service', 'hidden sm:table-cell'], ['', 'w-8']]} empty={items.length ? null : manage ? 'No equipment yet. Add the hospital’s equipment.' : 'No equipment has been listed yet.'}>
        {items.map(e => (
          <tr key={e.equipment_id} onClick={() => setOpen(e.equipment_id)} className="cursor-pointer active:bg-slate-50">
            <td className="table-td"><span className="font-medium text-slate-900">{e.name}</span><span className="block text-[10px] text-slate-400">{[e.location, e.category].filter(Boolean).join(' · ') || '—'}</span></td>
            <td className="table-td"><Pill tone={STATUS_TONE[e.status]}>{e.status}</Pill>{e.open_faults > 0 && <span className="block text-[10px] text-red-600">{e.open_faults} open fault{e.open_faults > 1 ? 's' : ''}</span>}</td>
            <td className="table-td hidden sm:table-cell"><Pill tone={SERVICE_TONE[e.service_state]}>{e.service_state}</Pill>{e.next_service_date && <span className="block text-[10px] text-slate-400">{fmtDate(e.next_service_date)}</span>}</td>
            <td className="table-td"><ChevronRight className="h-4 w-4 text-slate-400" aria-hidden="true" /></td>
          </tr>
        ))}
      </Table>
      {open && <Detail id={open} onClose={() => setOpen(null)} onChanged={reload} onEdit={(d) => { setOpen(null); setEditing(d) }} />}
      {editing && <Editor initial={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
    </div>
  )
}
