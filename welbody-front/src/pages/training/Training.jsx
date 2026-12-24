// Training: the admin's list of courses, or a staff member's own courses.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronRight, GraduationCap, Plus } from 'lucide-react'
import { createCourse, listCourses, myTraining, trainingOptions } from '../../api/training'
import { useAuth } from '../../contexts/AuthContext'
import { LoadError, Pill, Stat, Table } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { useApi } from '../../utils/useApi'
import { fmtDate } from '../../utils/dates'
import CourseForm from './CourseForm'
import { STATE_TONE, STATUS_TONE, audienceText } from './labels'

export default function Training() {
  const { can } = useAuth()
  return can('training.manage') ? <Courses /> : <MyTraining />
}

function Courses() {
  const navigate = useNavigate()
  const { data, error, loading, reload } = useApi(listCourses, 'courses')
  const { data: options } = useApi(trainingOptions, 'training-options')
  const [creating, setCreating] = useState(false)
  if (loading) return <PageLoader />
  const courses = data?.courses || []
  const total = (k) => courses.reduce((n, c) => n + (c[k] || 0), 0)
  const departments = Object.fromEntries((options?.departments || []).map(d => [d.department_id, d.name]))

  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <LoadError error={error} onRetry={reload} />
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Courses" value={courses.filter(c => c.status === 'Published').length} />
        <Stat label="Given to staff" value={total('enrolled')} tone="blue" />
        <Stat label="Completed" value={total('completed')} tone="green" />
        <Stat label="Overdue" value={total('overdue')} tone={total('overdue') ? 'red' : 'slate'} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-500">Build a course in modules from documents, videos, recordings, readings and links, add quizzes, set the rules for finishing it, then give it to staff.</p>
        <button type="button" className="btn-primary" onClick={() => setCreating(true)}><Plus className="h-4 w-4" aria-hidden="true" />New course</button>
      </div>
      <Table head={['Course', 'For', 'Status', 'Completed', '']} empty={courses.length ? null : 'No courses yet. Start with "New course".'}>
        {courses.map(c => (
          <tr key={c.course_id} className="cursor-pointer hover:bg-slate-50" onClick={() => navigate(`/training/${c.course_id}`)}>
            <td className="table-td">
              <span className="font-medium text-slate-900">{c.title}</span>
              <span className="block text-[11px] text-slate-400">
                {[c.code, c.category].filter(Boolean).join(' · ')}{c.code || c.category ? ' · ' : ''}
                {c.modules} module{c.modules === 1 ? '' : 's'} · {c.materials} part{c.materials === 1 ? '' : 's'}{c.mandatory ? ' · required' : ''}{c.due_days ? ` · ${c.due_days} days to finish` : ''}
              </span>
            </td>
            <td className="table-td text-xs text-slate-600">{audienceText(c, departments)}</td>
            <td className="table-td"><Pill tone={STATUS_TONE[c.status]}>{c.status}</Pill></td>
            <td className="table-td whitespace-nowrap">
              {c.completed} of {c.enrolled}
              {c.awaiting > 0 && <span className="block text-[11px] font-semibold text-amber-700">{c.awaiting} to approve</span>}
              {c.overdue > 0 && <span className="block text-[11px] font-semibold text-red-600">{c.overdue} overdue</span>}
            </td>
            <td className="table-td text-right">
              <button type="button" className="btn-ghost px-2" aria-label={`Open ${c.title}`} onClick={(e) => { e.stopPropagation(); navigate(`/training/${c.course_id}`) }}>
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </td>
          </tr>
        ))}
      </Table>
      {creating && (
        <CourseForm onClose={() => setCreating(false)} title="New course"
          save={(body) => createCourse(body)} onSaved={(c) => navigate(`/training/${c.course_id}`)} />
      )}
    </div>
  )
}

function MyTraining() {
  const navigate = useNavigate()
  const { data, error, loading, reload } = useApi(myTraining, 'mine')
  if (loading) return <PageLoader />
  const rows = data?.training || []
  const count = (s) => rows.filter(r => r.state === s).length

  return (
    <div className="mx-auto max-w-4xl space-y-3">
      <LoadError error={error} onRetry={reload} />
      <div className="grid grid-cols-3 gap-2">
        <Stat label="To do" value={count('Not started') + count('In progress')} tone="blue" />
        <Stat label="Overdue" value={count('Overdue')} tone={count('Overdue') ? 'red' : 'slate'} />
        <Stat label="Completed" value={count('Completed') + count('Awaiting approval')} tone="green" />
      </div>
      {!rows.length && !error && (
        <div className="card flex flex-col items-center gap-2 px-4 py-10 text-center text-sm text-slate-500">
          <GraduationCap className="h-8 w-8 text-slate-300" aria-hidden="true" />
          No training has been given to you yet.
        </div>
      )}
      {rows.length > 0 && (
        <Table head={['Course', 'Due', 'Progress', '']}>
          {rows.map(r => (
            <tr key={r.enrolment_id} className="cursor-pointer hover:bg-slate-50" onClick={() => navigate(`/training/${r.course_id}`)}>
              <td className="table-td">
                <span className="font-medium text-slate-900">{r.course.title}</span>
                {r.course.mandatory && <span className="block text-[11px] font-semibold text-red-600">Required</span>}
              </td>
              <td className="table-td whitespace-nowrap">{r.due_on ? fmtDate(r.due_on) : '—'}</td>
              <td className="table-td">
                <Pill tone={STATE_TONE[r.state]}>{r.state}</Pill>
                {!['Completed', 'Awaiting approval'].includes(r.state) && <span className="block text-[11px] text-slate-400">{r.percent}% done</span>}
              </td>
              <td className="table-td text-right">
                <button type="button" className="btn-ghost px-2" aria-label={`Open ${r.course.title}`} onClick={(e) => { e.stopPropagation(); navigate(`/training/${r.course_id}`) }}>
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  )
}
