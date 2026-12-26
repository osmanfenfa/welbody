// My tasks: quick reminders ("Reassess in 30 minutes"), for me or a colleague, about a
// patient or not. When one falls due, its owner gets a notification.
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Check, Clock, ListTodo, Plus, X } from 'lucide-react'
import { addTask, getTasks, taskCancel, taskDone, taskAssignees } from '../../api/ops'
import { FormError } from '../../components/form'
import { LoadError, MyPatientSelect, Pill, SectionTitle, Tabs, Paged } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDateTime, fmtTime } from '../../utils/dates'
import { useAuth } from '../../contexts/AuthContext'

const TEMPLATES = ['Reassess the patient', 'Check vital signs', 'Give medication', 'Follow up lab result', 'Review with doctor']
const DUE = [[15, '15 min'], [30, '30 min'], [60, '1 hour'], [120, '2 hours'], [240, '4 hours']]

function dueText(t) {
  if (t.status !== 'Open') return `${t.status} ${fmtTime(t.done_at)}`
  if (t.overdue) return `Overdue · was due ${fmtTime(t.due_at)}`
  if (t.minutes_left < 60) return `In ${t.minutes_left} min · ${fmtTime(t.due_at)}`
  return `Due ${fmtDateTime(t.due_at)}`
}

function NewTask({ onDone, presetPatient }) {
  const { can } = useAuth()
  const canAssign = can('task.assign')
  const [form, setForm] = useState({ title: '', minutes: 30, assignee_id: '', patient_id: presetPatient || '', aboutPatient: !!presetPatient })
  const [staff, setStaff] = useState([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  // Only roles that may give work to colleagues get the "For" list.
  useEffect(() => {
    if (!canAssign) return undefined
    let live = true
    taskAssignees().then(r => { if (live) setStaff(r.data.staff || []) }).catch(() => {})
    return () => { live = false }
  }, [canAssign])
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    const ok = await attempt(() => addTask({
      title: form.title, kind: /reassess/i.test(form.title) ? 'reassess' : 'general', due_in_minutes: Number(form.minutes),
      assignee_id: form.assignee_id || undefined, patient_id: form.aboutPatient && form.patient_id ? form.patient_id : undefined,
    }), setError, 'Could not add the task')
    setSaving(false)
    if (ok) { setForm(f => ({ ...f, title: '' })); onDone() }
  }

  return (
    <form onSubmit={submit} className="card space-y-3 p-4">
      <SectionTitle>New task</SectionTitle>
      <FormError error={error} />
      <div>
        <label className="label" htmlFor="task-title">What</label>
        <input id="task-title" className="input" value={form.title} onChange={e => set('title', e.target.value)} required minLength={3} maxLength={200}
          list="task-templates" placeholder="e.g. Reassess the patient" />
        <datalist id="task-templates">{TEMPLATES.map(t => <option key={t} value={t} />)}</datalist>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {TEMPLATES.slice(0, 3).map(t => (
            <button key={t} type="button" onClick={() => set('title', t)} className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600 active:bg-slate-200">{t}</button>
          ))}
        </div>
      </div>
      <div>
        <p className="label">When</p>
        <div role="radiogroup" aria-label="When" className="grid grid-cols-3 gap-1.5 sm:grid-cols-5">
          {DUE.map(([m, label]) => (
            <button key={m} type="button" role="radio" aria-checked={Number(form.minutes) === m} onClick={() => set('minutes', m)}
              className={`min-h-[44px] rounded-lg border text-sm font-medium ${Number(form.minutes) === m ? 'border-primary-600 bg-primary-600 text-white' : 'border-slate-200 bg-white text-slate-600'}`}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {canAssign && <div>
        <label className="label" htmlFor="task-who">For</label>
        <select id="task-who" className="input" value={form.assignee_id} onChange={e => set('assignee_id', e.target.value)}>
          <option value="">Me</option>
          {staff.map(s => <option key={s.user_id} value={s.user_id}>{s.name} · {s.role.replace('_', ' ').toLowerCase()}</option>)}
        </select>
      </div>}
      <label className="flex min-h-[44px] items-center gap-2 text-sm text-slate-700">
        <input type="checkbox" checked={form.aboutPatient} onChange={e => set('aboutPatient', e.target.checked)} /> About a patient
      </label>
      {form.aboutPatient && <MyPatientSelect value={form.patient_id} onChange={v => set('patient_id', v)} />}
      <button type="submit" disabled={saving} className="btn-primary w-full justify-center sm:w-auto">
        <Plus className="h-4 w-4" aria-hidden="true" />{saving ? 'Adding…' : 'Add task'}
      </button>
    </form>
  )
}

function TaskRow({ t, onChange, mine = true }) {
  const [error, setError] = useState('')
  const act = async (fn) => { if (await attempt(() => fn(t.task_id), setError)) onChange() }
  return (
    <li className="flex items-start gap-3 px-4 py-3">
      <span className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${t.overdue ? 'bg-red-100 text-red-600' : t.status === 'Open' ? 'bg-primary-50 text-primary-600' : 'bg-slate-100 text-slate-400'}`}>
        {t.status === 'Done' ? <Check className="h-4 w-4" aria-hidden="true" /> : <Clock className="h-4 w-4" aria-hidden="true" />}
      </span>
      <div className="min-w-0 flex-1">
        <p className={`text-sm font-medium ${t.status === 'Open' ? 'text-slate-900' : 'text-slate-400 line-through'}`}>{t.title}</p>
        <p className={`text-xs ${t.overdue ? 'font-semibold text-red-600' : 'text-slate-500'}`}>{dueText(t)}</p>
        <p className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-slate-500">
          {t.patient_id && <Link to={`/patients/${t.patient_id}`} className="font-medium text-primary-700 underline-offset-2 hover:underline">{t.patient_name}</Link>}
          {mine
            ? t.created_by_name && t.created_by_name !== t.assignee_name && <span>from {t.created_by_name}</span>
            : t.assignee_name && t.created_by_name !== t.assignee_name && <span>for {t.assignee_name}</span>}
          {t.kind === 'reassess' && <Pill tone="orange">Reassess</Pill>}
        </p>
        {error && <p className="text-xs text-red-600">{error}</p>}
      </div>
      {t.status === 'Open' && (
        <div className="flex shrink-0 gap-1">
          <button type="button" onClick={() => act(taskDone)} className="btn-primary px-3" aria-label={`Done: ${t.title}`}><Check className="h-4 w-4" aria-hidden="true" /><span className="hidden sm:inline">Done</span></button>
          <button type="button" onClick={() => act(taskCancel)} className="btn-ghost px-2.5" aria-label={`Cancel: ${t.title}`}><X className="h-4 w-4" aria-hidden="true" /></button>
        </div>
      )}
    </li>
  )
}

export default function Tasks() {
  const [params] = useSearchParams()
  const [scope, setScope] = useState('mine')
  const { data, error, loading, reload } = useApi(() => getTasks(scope), scope)
  if (loading) return <PageLoader />
  const open = data?.open || []
  return (
    <div className="mx-auto grid max-w-5xl grid-cols-1 gap-4 lg:grid-cols-5">
      <div className="space-y-3 lg:col-span-3">
        <Tabs value={scope} onChange={setScope} tabs={[
          { value: 'mine', label: 'For me', icon: ListTodo, count: scope === 'mine' ? open.filter(t => t.overdue).length : 0 },
          { value: 'created', label: 'I asked for' },
        ]} />
        <LoadError error={error} onRetry={reload} />
        <Paged as="ul" key={scope} className="card divide-y divide-slate-100" aria-label="Open tasks">
          {open.length === 0 && <li className="px-4 py-10 text-center text-sm text-slate-500">Nothing to do. New tasks appear here.</li>}
          {open.map(t => <TaskRow key={t.task_id} t={t} onChange={reload} mine={scope === 'mine'} />)}
        </Paged>
        {data?.recent?.length > 0 && (
          <>
            <SectionTitle>Finished today</SectionTitle>
            <Paged as="ul" step={5} className="card divide-y divide-slate-100">{data.recent.map(t => <TaskRow key={t.task_id} t={t} onChange={reload} mine={scope === 'mine'} />)}</Paged>
          </>
        )}
      </div>
      <div className="lg:col-span-2"><NewTask onDone={reload} presetPatient={params.get('patient') || ''} /></div>
    </div>
  )
}
