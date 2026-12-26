// The rota: my shifts (clock in/out, swaps), the week for everyone, and for the admin:
// building the rota, approving swaps and today's attendance.
import { useEffect, useMemo, useState } from 'react'
import { ArrowLeftRight, CalendarDays, ChevronLeft, ChevronRight, ClipboardCheck, LogIn, LogOut, Plus, UserCheck } from 'lucide-react'
import {
  addShifts, cancelSwap, clockIn, clockOut, decideSwap, getAttendance, getMyRota, getRota, getSwaps,
  requestSwap, respondSwap, updateShift,
} from '../../api/ops'
import { listStaff } from '../../api/directory'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import { LoadError, Pill, SectionTitle, Stat, Table, Tabs, Paged } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { addDaysISO, attempt, dayMonth, todayISO, useApi, weekdayShort } from '../../utils/useApi'
import { fmtTime } from '../../utils/dates'

const TYPE_STYLE = {
  Morning: ['M', 'bg-sky-100 text-sky-800'], Afternoon: ['A', 'bg-amber-100 text-amber-800'],
  Night: ['N', 'bg-indigo-100 text-indigo-800'], Day: ['D', 'bg-emerald-100 text-emerald-800'], Custom: ['C', 'bg-slate-200 text-slate-700'],
}
const STATUS_TONE = { Scheduled: 'blue', 'On Leave': 'purple', Cancelled: 'slate' }
const SWAP_TONE = { 'Waiting for colleague': 'amber', 'Waiting for approval': 'amber', Approved: 'green', Declined: 'red', Rejected: 'red', Cancelled: 'slate' }

function monday(iso) {
  const d = new Date(`${iso}T12:00:00`)
  return addDaysISO(iso, -((d.getDay() + 6) % 7))
}

function useStaff(enabled = true) {
  const [staff, setStaff] = useState([])
  useEffect(() => {
    if (!enabled) return undefined
    let live = true
    listStaff().then(r => { if (live) setStaff((r.data.staff || []).filter(s => s.role !== 'ADMIN')) }).catch(() => {})
    return () => { live = false }
  }, [enabled])
  return staff
}

function ShiftLine({ s }) {
  const [code, cls] = TYPE_STYLE[s.shift_type] || TYPE_STYLE.Custom
  return (
    <div className="flex min-w-0 items-center gap-3">
      <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-sm font-bold ${cls}`} aria-hidden="true">{code}</span>
      <div className="min-w-0">
        <p className="text-sm font-semibold text-slate-900">{weekdayShort(s.shift_date)} {dayMonth(s.shift_date)} · {s.start_time}–{s.end_time}</p>
        <p className="truncate text-xs text-slate-500">{s.shift_type}{s.ward ? ` · ${s.ward}` : ''}</p>
      </div>
    </div>
  )
}

function MyShifts() {
  const { user } = useAuth()
  const { data, error, loading, reload } = useApi(getMyRota, 'mine')
  const staff = useStaff()
  const [swapFor, setSwapFor] = useState(null)
  const [swap, setSwap] = useState({ colleague_id: '', reason: '' })
  const [actionError, setActionError] = useState('')
  if (loading) return <PageLoader />
  const act = async (fn) => { if (await attempt(fn, setActionError)) reload() }
  const incoming = (data?.swaps || []).filter(w => w.colleague_id === user?.user_id && w.status === 'Waiting for colleague')
  const outgoing = (data?.swaps || []).filter(w => w.requester_id === user?.user_id)

  return (
    <div className="space-y-4">
      <LoadError error={error} onRetry={reload} />
      <FormError error={actionError} />
      {incoming.length > 0 && (
        <div className="card border-amber-200 bg-amber-50/50 p-4">
          <SectionTitle>Asked to take a shift</SectionTitle>
          <ul className="space-y-3">
            {incoming.map(w => (
              <li key={w.swap_id} className="flex flex-wrap items-center justify-between gap-2">
                <div><ShiftLine s={w.shift} /><p className="mt-1 text-xs text-slate-600">From {w.requester_name}{w.reason ? `: “${w.reason}”` : ''}</p></div>
                <div className="flex gap-2">
                  <button type="button" className="btn-primary" onClick={() => act(() => respondSwap(w.swap_id, true))}>Accept</button>
                  <button type="button" className="btn-secondary" onClick={() => act(() => respondSwap(w.swap_id, false))}>Decline</button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <SectionTitle hint="Clock in up to an hour before your shift starts.">My shifts</SectionTitle>
        <Paged as="ul" step={7} className="card divide-y divide-slate-100">
          {(data?.shifts || []).length === 0 && <li className="px-4 py-10 text-center text-sm text-slate-500">No shifts on the rota for you yet.</li>}
          {(data?.shifts || []).map(s => (
            <li key={s.shift_id} className="space-y-2 px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <ShiftLine s={s} />
                <div className="flex flex-wrap items-center gap-2">
                  {s.status !== 'Scheduled' && <Pill tone={STATUS_TONE[s.status]}>{s.status}</Pill>}
                  {s.in_progress && s.status === 'Scheduled' && <Pill tone="green">Now</Pill>}
                  {s.clock_in_at && <Pill tone={s.late ? 'amber' : 'green'}>In {fmtTime(s.clock_in_at)}{s.late ? ' (late)' : ''}</Pill>}
                  {s.clock_out_at && <Pill>Out {fmtTime(s.clock_out_at)}</Pill>}
                  {s.can_clock_in && <button type="button" className="btn-primary" onClick={() => act(() => clockIn(s.shift_id))}><LogIn className="h-4 w-4" aria-hidden="true" />Clock in</button>}
                  {s.can_clock_out && <button type="button" className="btn-secondary" onClick={() => act(() => clockOut(s.shift_id))}><LogOut className="h-4 w-4" aria-hidden="true" />Clock out</button>}
                  {s.status === 'Scheduled' && !s.clock_in_at && s.shift_date >= todayISO() && swapFor !== s.shift_id && (
                    <button type="button" className="btn-ghost" onClick={() => { setSwapFor(s.shift_id); setSwap({ colleague_id: '', reason: '' }) }}>
                      <ArrowLeftRight className="h-4 w-4" aria-hidden="true" />Swap
                    </button>
                  )}
                </div>
              </div>
              {swapFor === s.shift_id && (
                <form className="grid grid-cols-1 gap-2 rounded-xl bg-slate-50 p-3 sm:grid-cols-3" onSubmit={async e => {
                  e.preventDefault()
                  if (await attempt(() => requestSwap(s.shift_id, swap), setActionError)) { setSwapFor(null); reload() }
                }}>
                  <select className="input" value={swap.colleague_id} onChange={e => setSwap(x => ({ ...x, colleague_id: e.target.value }))} required aria-label="Colleague">
                    <option value="">Choose a colleague</option>
                    {staff.filter(p => p.user_id !== user?.user_id).map(p => <option key={p.user_id} value={p.user_id}>{p.name} · {p.role.replace('_', ' ').toLowerCase()}</option>)}
                  </select>
                  <input className="input" placeholder="Reason (optional)" value={swap.reason} onChange={e => setSwap(x => ({ ...x, reason: e.target.value }))} aria-label="Reason" />
                  <div className="flex gap-2"><button type="submit" className="btn-primary flex-1 justify-center">Ask</button><button type="button" className="btn-secondary" onClick={() => setSwapFor(null)}>Cancel</button></div>
                </form>
              )}
            </li>
          ))}
        </Paged>
      </div>

      {outgoing.length > 0 && (
        <div>
          <SectionTitle>My swap requests</SectionTitle>
          <Table head={['Shift', 'Colleague', 'Status', '']}>
            {outgoing.map(w => (
              <tr key={w.swap_id}>
                <td className="table-td">{w.shift ? `${dayMonth(w.shift.shift_date)} ${w.shift.shift_type}` : w.shift_id}</td>
                <td className="table-td">{w.colleague_name}</td>
                <td className="table-td"><Pill tone={SWAP_TONE[w.status]}>{w.status}</Pill></td>
                <td className="table-td text-right">{w.status.startsWith('Waiting') && <button type="button" className="btn-ghost px-2 text-red-600" onClick={() => act(() => cancelSwap(w.swap_id))}>Cancel</button>}</td>
              </tr>
            ))}
          </Table>
        </div>
      )}
    </div>
  )
}

function WeekRota() {
  const [start, setStart] = useState(() => monday(todayISO()))
  const { data, error, loading, reload } = useApi(() => getRota(start, 7), start)
  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDaysISO(start, i)), [start])
  const people = useMemo(() => {
    const map = new Map()
    for (const s of data?.shifts || []) {
      if (!map.has(s.user_id)) map.set(s.user_id, { name: s.staff_name, role: s.staff_role, days: {} })
      ;(map.get(s.user_id).days[s.shift_date] ||= []).push(s)
    }
    return [...map.values()].sort((a, b) => (a.role || '').localeCompare(b.role || '') || a.name.localeCompare(b.name))
  }, [data])

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <button type="button" className="btn-secondary px-3" onClick={() => setStart(addDaysISO(start, -7))} aria-label="Previous week"><ChevronLeft className="h-4 w-4" aria-hidden="true" /></button>
        <p className="text-sm font-semibold text-slate-800">{dayMonth(days[0])} – {dayMonth(days[6])}</p>
        <button type="button" className="btn-secondary px-3" onClick={() => setStart(addDaysISO(start, 7))} aria-label="Next week"><ChevronRight className="h-4 w-4" aria-hidden="true" /></button>
      </div>
      <LoadError error={error} onRetry={reload} />
      {loading ? <PageLoader /> : (
        <Table step={20} caption="Week rota" head={[['Staff', 'min-w-[96px]'], ...days.map(d => [<span key={d} className={d === todayISO() ? 'text-primary-700' : ''}>{weekdayShort(d)}<span className="block font-normal normal-case">{d.slice(8)}</span></span>, 'text-center px-1 sm:px-2'])]}
          empty={people.length ? null : 'Nobody is on the rota this week.'}>
          {people.map(p => (
            <tr key={p.name + p.role}>
              <td className="table-td"><span className="block max-w-[110px] truncate font-medium text-slate-900 sm:max-w-none">{p.name}</span><span className="text-[10px] text-slate-400">{(p.role || '').replace('_', ' ').toLowerCase()}</span></td>
              {days.map(d => (
                <td key={d} className={`px-0.5 py-1.5 text-center sm:px-1 ${d === todayISO() ? 'bg-primary-50/50' : ''}`}>
                  <div className="flex flex-col items-center gap-0.5">
                    {(p.days[d] || []).map(s => {
                      const [code, cls] = TYPE_STYLE[s.shift_type] || TYPE_STYLE.Custom
                      const leave = s.status === 'On Leave'
                      return <span key={s.shift_id} title={`${s.shift_type} ${s.start_time}–${s.end_time}${s.ward ? ` · ${s.ward}` : ''}${leave ? ' (on leave)' : ''}`}
                        className={`inline-flex h-7 w-7 items-center justify-center rounded-md text-[11px] font-bold ${leave ? 'bg-purple-100 text-purple-700 line-through' : cls}`}>{leave ? 'L' : code}</span>
                    })}
                  </div>
                </td>
              ))}
            </tr>
          ))}
        </Table>
      )}
      <p className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500">
        {Object.entries(TYPE_STYLE).map(([name, [code, cls]]) => <span key={name} className="inline-flex items-center gap-1"><span className={`inline-flex h-5 w-5 items-center justify-center rounded text-[10px] font-bold ${cls}`}>{code}</span>{name}</span>)}
        <span className="inline-flex items-center gap-1"><span className="inline-flex h-5 w-5 items-center justify-center rounded bg-purple-100 text-[10px] font-bold text-purple-700">L</span>On leave</span>
      </p>
    </div>
  )
}

function BuildRota() {
  const staff = useStaff()
  const [start, setStart] = useState(() => monday(todayISO()))
  const [form, setForm] = useState({ user_id: '', shift_type: 'Morning', start_time: '', end_time: '', ward: '', dates: [] })
  const [error, setError] = useState('')
  const [done, setDone] = useState('')
  const days = Array.from({ length: 14 }, (_, i) => addDaysISO(start, i))
  const toggle = d => setForm(f => ({ ...f, dates: f.dates.includes(d) ? f.dates.filter(x => x !== d) : [...f.dates, d] }))

  const submit = async (e) => {
    e.preventDefault()
    setDone('')
    if (!form.dates.length) { setError('Choose at least one day'); return }
    const body = { ...form, start_time: form.shift_type === 'Custom' ? form.start_time : undefined, end_time: form.shift_type === 'Custom' ? form.end_time : undefined, ward: form.ward || undefined }
    const r = await attempt(() => addShifts(body), setError, 'Could not add the shifts')
    if (r) { setDone(`${r.data.shifts.length} shift(s) added for ${r.data.shifts[0].staff_name}.`); setForm(f => ({ ...f, dates: [] })) }
  }

  return (
    <form onSubmit={submit} className="card max-w-2xl space-y-4 p-4">
      <FormError error={error} />
      {done && <p role="status" className="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">{done}</p>}
      <div><label className="label" htmlFor="b-staff">Staff member</label>
        <select id="b-staff" className="input" value={form.user_id} onChange={e => setForm(f => ({ ...f, user_id: e.target.value }))} required>
          <option value="">Choose</option>
          {staff.map(s => <option key={s.user_id} value={s.user_id}>{s.name} · {s.role.replace('_', ' ').toLowerCase()}</option>)}
        </select></div>
      <div><p className="label">Shift</p>
        <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-5">
          {['Morning', 'Afternoon', 'Night', 'Day', 'Custom'].map(t => (
            <button key={t} type="button" aria-pressed={form.shift_type === t} onClick={() => setForm(f => ({ ...f, shift_type: t }))}
              className={`min-h-[44px] rounded-lg border text-sm font-medium ${form.shift_type === t ? 'border-primary-600 bg-primary-600 text-white' : 'border-slate-200 bg-white text-slate-600'}`}>{t}</button>
          ))}
        </div>
        <p className="mt-1 text-xs text-slate-500">Morning 08–14 · Afternoon 14–20 · Night 20–08 · Day 08–20</p></div>
      {form.shift_type === 'Custom' && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div><label className="label" htmlFor="b-from">Starts</label><input id="b-from" type="time" className="input" value={form.start_time} onChange={e => setForm(f => ({ ...f, start_time: e.target.value }))} required /></div>
          <div><label className="label" htmlFor="b-to">Ends</label><input id="b-to" type="time" className="input" value={form.end_time} onChange={e => setForm(f => ({ ...f, end_time: e.target.value }))} required /></div>
        </div>
      )}
      <div><label className="label" htmlFor="b-ward">Ward or unit (optional)</label><input id="b-ward" className="input" value={form.ward} onChange={e => setForm(f => ({ ...f, ward: e.target.value }))} /></div>
      <div>
        <div className="mb-1.5 flex items-center justify-between"><p className="label mb-0">Days</p>
          <div className="flex gap-1">
            <button type="button" className="btn-ghost px-2" onClick={() => setStart(addDaysISO(start, -7))} aria-label="Earlier"><ChevronLeft className="h-4 w-4" aria-hidden="true" /></button>
            <button type="button" className="btn-ghost px-2" onClick={() => setStart(addDaysISO(start, 7))} aria-label="Later"><ChevronRight className="h-4 w-4" aria-hidden="true" /></button>
          </div></div>
        <div className="grid grid-cols-7 gap-1">
          {days.map(d => {
            const on = form.dates.includes(d)
            return (
              <button key={d} type="button" aria-pressed={on} onClick={() => toggle(d)} disabled={d < todayISO()}
                className={`flex min-h-[52px] flex-col items-center justify-center rounded-lg border text-xs disabled:opacity-40 ${on ? 'border-primary-600 bg-primary-600 text-white' : 'border-slate-200 bg-white text-slate-600'}`}>
                <span className="font-medium">{weekdayShort(d)}</span><span className="text-[11px]">{dayMonth(d)}</span>
              </button>
            )
          })}
        </div>
      </div>
      <button type="submit" className="btn-primary w-full justify-center sm:w-auto"><Plus className="h-4 w-4" aria-hidden="true" />Add {form.dates.length || ''} shift{form.dates.length === 1 ? '' : 's'}</button>
    </form>
  )
}

function Attendance() {
  const [date, setDate] = useState(todayISO)
  const { data, error, loading, reload } = useApi(() => getAttendance(date), date)
  const [actionError, setActionError] = useState('')
  const s = data?.summary || {}
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2"><label className="label mb-0" htmlFor="att-date">Day</label>
        <input id="att-date" type="date" className="input w-auto" value={date} onChange={e => setDate(e.target.value)} /></div>
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="On duty" value={s.scheduled ?? '—'} /><Stat label="Clocked in" value={s.clocked_in ?? '—'} tone="green" />
        <Stat label="Late" value={s.late ?? '—'} tone="amber" /><Stat label="Not in yet" value={s.not_clocked_in ?? '—'} tone="red" />
      </div>
      {loading ? <PageLoader /> : (
        <Table head={['Staff', 'Shift', 'In', ['Out', 'hidden sm:table-cell'], '']} empty={data?.shifts?.length ? null : 'Nobody on the rota this day.'}>
          {(data?.shifts || []).map(x => (
            <tr key={x.shift_id}>
              <td className="table-td"><span className="font-medium text-slate-900">{x.staff_name}</span>{x.status === 'On Leave' && <Pill tone="purple" className="ml-1">On leave</Pill>}</td>
              <td className="table-td whitespace-nowrap">{x.start_time}–{x.end_time}<span className="hidden text-slate-400 sm:inline"> · {x.shift_type}</span></td>
              <td className="table-td">{x.clock_in_at ? <span className={x.late ? 'font-semibold text-amber-700' : 'text-green-700'}>{fmtTime(x.clock_in_at)}</span> : x.not_clocked_in ? <Pill tone="red">Missing</Pill> : '—'}</td>
              <td className="table-td hidden sm:table-cell">{x.clock_out_at ? fmtTime(x.clock_out_at) : '—'}</td>
              <td className="table-td text-right">{x.status === 'Scheduled' && !x.clock_in_at && (
                <button type="button" className="btn-ghost px-2 text-red-600" onClick={async () => {
                  if (window.confirm(`Cancel ${x.staff_name}'s shift?`) && await attempt(() => updateShift(x.shift_id, { status: 'Cancelled' }), setActionError)) reload()
                }}>Cancel</button>)}</td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  )
}

function SwapApprovals() {
  const { data, error, loading, reload } = useApi(getSwaps, 'swaps')
  const [actionError, setActionError] = useState('')
  if (loading) return <PageLoader />
  const act = async (id, ok) => { if (await attempt(() => decideSwap(id, ok), setActionError)) reload() }
  return (
    <div className="space-y-3">
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      <Table head={['Shift', 'From → to', 'Status', '']} empty={data?.swaps?.length ? null : 'No swap requests.'}>
        {(data?.swaps || []).map(w => (
          <tr key={w.swap_id}>
            <td className="table-td whitespace-nowrap">{w.shift ? `${dayMonth(w.shift.shift_date)} · ${w.shift.shift_type}` : '—'}</td>
            <td className="table-td">{w.requester_name} → {w.colleague_name}{w.reason && <span className="block text-[11px] text-slate-400">{w.reason}</span>}</td>
            <td className="table-td"><Pill tone={SWAP_TONE[w.status]}>{w.status}</Pill></td>
            <td className="table-td text-right">{w.status === 'Waiting for approval' && (
              <div className="flex justify-end gap-1">
                <button type="button" className="btn-primary px-3" onClick={() => act(w.swap_id, true)}>Approve</button>
                <button type="button" className="btn-secondary px-3" onClick={() => act(w.swap_id, false)}>Reject</button>
              </div>)}</td>
          </tr>
        ))}
      </Table>
    </div>
  )
}

export default function Rota() {
  const { can } = useAuth()
  const admin = can('rota.manage')
  const [tab, setTab] = useState(admin ? 'week' : 'mine')
  const tabs = [
    ...(can('rota.clock') ? [{ value: 'mine', label: 'My shifts', icon: UserCheck }] : []),
    { value: 'week', label: 'Week', icon: CalendarDays },
    ...(admin ? [{ value: 'build', label: 'Add shifts', icon: Plus }, { value: 'attendance', label: 'Attendance', icon: ClipboardCheck }, { value: 'swaps', label: 'Swaps', icon: ArrowLeftRight }] : []),
  ]
  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <Tabs tabs={tabs} value={tab} onChange={setTab} label="Rota views" />
      {tab === 'mine' && <MyShifts />}
      {tab === 'week' && <WeekRota />}
      {tab === 'build' && <BuildRota />}
      {tab === 'attendance' && <Attendance />}
      {tab === 'swaps' && <SwapApprovals />}
    </div>
  )
}
