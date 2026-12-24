// Leave and absence: staff ask, the admin approves, and the rota updates itself.
import { useState } from 'react'
import { CalendarOff, Inbox, Send } from 'lucide-react'
import { allLeave, cancelLeave, decideLeave, myLeave, requestLeave } from '../../api/ops'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import { LoadError, Pill, SectionTitle, Table, Tabs } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, dayMonth, todayISO, useApi } from '../../utils/useApi'

const TYPES = ['Annual', 'Sick', 'Maternity', 'Paternity', 'Study', 'Compassionate', 'Unpaid', 'Other']
const TONE = { Pending: 'amber', Approved: 'green', Rejected: 'red', Cancelled: 'slate' }
const span = x => `${dayMonth(x.start_date)}${x.end_date !== x.start_date ? ` – ${dayMonth(x.end_date)}` : ''} · ${x.days} day${x.days > 1 ? 's' : ''}`

function MyLeave() {
  const { data, error, loading, reload } = useApi(myLeave, 'mine')
  const [form, setForm] = useState({ leave_type: 'Annual', start_date: todayISO(), end_date: todayISO(), reason: '' })
  const [formError, setFormError] = useState('')
  const [sent, setSent] = useState('')
  const set = (k, v) => setForm(f => ({ ...f, [k]: v, ...(k === 'start_date' && f.end_date < v ? { end_date: v } : {}) }))

  const submit = async (e) => {
    e.preventDefault()
    setSent('')
    const r = await attempt(() => requestLeave(form), setFormError, 'Could not send the request')
    if (r) {
      setSent(r.data.shifts_affected ? `Sent. ${r.data.shifts_affected} of your shifts fall in this period; they come off the rota when it is approved.` : 'Sent to the admin.')
      setForm(f => ({ ...f, reason: '' })); reload()
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
      <form onSubmit={submit} className="card h-fit space-y-3 p-4 lg:col-span-2">
        <SectionTitle>Ask for leave</SectionTitle>
        <FormError error={formError} />
        {sent && <p role="status" className="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">{sent}</p>}
        <div><label className="label" htmlFor="lv-type">Type</label>
          <select id="lv-type" className="input" value={form.leave_type} onChange={e => set('leave_type', e.target.value)}>{TYPES.map(t => <option key={t}>{t}</option>)}</select></div>
        <div><label className="label" htmlFor="lv-from">First day</label><input id="lv-from" type="date" className="input" value={form.start_date} min={todayISO()} onChange={e => set('start_date', e.target.value)} required /></div>
        <div><label className="label" htmlFor="lv-to">Last day</label><input id="lv-to" type="date" className="input" value={form.end_date} min={form.start_date} onChange={e => set('end_date', e.target.value)} required /></div>
        <div><label className="label" htmlFor="lv-why">Reason (optional)</label><textarea id="lv-why" rows={3} className="input" value={form.reason} onChange={e => set('reason', e.target.value)} maxLength={2000} /></div>
        <button type="submit" className="btn-primary w-full justify-center"><Send className="h-4 w-4" aria-hidden="true" />Send request</button>
      </form>
      <div className="space-y-2 lg:col-span-3">
        <SectionTitle>My requests</SectionTitle>
        <LoadError error={error} onRetry={reload} />
        {loading ? <PageLoader /> : (
          <Table head={['Type', 'When', 'Status', '']} empty={data?.leave?.length ? null : 'No requests yet.'}>
            {(data?.leave || []).map(x => (
              <tr key={x.leave_id}>
                <td className="table-td font-medium text-slate-900">{x.leave_type}</td>
                <td className="table-td">{span(x)}{x.decision_note && <span className="block text-[11px] text-slate-400">“{x.decision_note}”</span>}</td>
                <td className="table-td"><Pill tone={TONE[x.status]}>{x.status}</Pill></td>
                <td className="table-td text-right">{(x.status === 'Pending' || (x.status === 'Approved' && x.start_date > todayISO())) && (
                  <button type="button" className="btn-ghost px-2 text-red-600" onClick={async () => {
                    if (window.confirm('Cancel this leave request?') && await attempt(() => cancelLeave(x.leave_id), setFormError)) reload()
                  }}>Cancel</button>)}</td>
              </tr>
            ))}
          </Table>
        )}
      </div>
    </div>
  )
}

function Approvals() {
  const [filter, setFilter] = useState('Pending')
  const { data, error, loading, reload } = useApi(() => allLeave(filter === 'All' ? '' : filter), filter)
  const [actionError, setActionError] = useState('')
  const decide = async (x, approve) => {
    const note = approve ? '' : (window.prompt('Reason for rejecting (optional):') ?? null)
    if (note === null) return
    if (await attempt(() => decideLeave(x.leave_id, approve, note || undefined), setActionError)) reload()
  }
  return (
    <div className="space-y-3">
      <Tabs value={filter} onChange={setFilter} label="Filter" tabs={[{ value: 'Pending', label: 'Waiting', count: data?.pending || 0 }, { value: 'Approved', label: 'Approved' }, { value: 'All', label: 'All' }]} />
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {loading ? <PageLoader /> : (
        <Table head={['Staff', 'Leave', ['Shifts', 'hidden sm:table-cell'], '']} empty={data?.leave?.length ? null : 'Nothing here.'}>
          {(data?.leave || []).map(x => (
            <tr key={x.leave_id}>
              <td className="table-td"><span className="font-medium text-slate-900">{x.staff_name}</span><span className="block text-[10px] text-slate-400">{(x.staff_role || '').replace('_', ' ').toLowerCase()}</span></td>
              <td className="table-td">{x.leave_type} · {span(x)}{x.reason && <span className="block text-[11px] text-slate-400">{x.reason}</span>}</td>
              <td className="table-td hidden sm:table-cell">{x.shifts_affected ?? '—'}</td>
              <td className="table-td text-right">{x.status === 'Pending' ? (
                <div className="flex justify-end gap-1">
                  <button type="button" className="btn-primary px-3" onClick={() => decide(x, true)}>Approve</button>
                  <button type="button" className="btn-secondary px-3" onClick={() => decide(x, false)}>Reject</button>
                </div>) : <Pill tone={TONE[x.status]}>{x.status}</Pill>}</td>
            </tr>
          ))}
        </Table>
      )}
      <p className="text-xs text-slate-500">Approving takes the person's shifts in those days off the rota (marked “on leave”).</p>
    </div>
  )
}

export default function Leave() {
  const { can } = useAuth()
  const manage = can('leave.manage')
  const mine = can('leave.request')
  const [tab, setTab] = useState(manage ? 'approve' : 'mine')
  return (
    <div className="mx-auto max-w-5xl space-y-4">
      {manage && mine && <Tabs value={tab} onChange={setTab} tabs={[{ value: 'mine', label: 'My leave', icon: CalendarOff }, { value: 'approve', label: 'Requests', icon: Inbox }]} />}
      {manage && tab === 'approve' ? <Approvals /> : <MyLeave />}
    </div>
  )
}
