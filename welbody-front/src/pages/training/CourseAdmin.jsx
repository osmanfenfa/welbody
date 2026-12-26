// The admin's course page: its modules, their parts and quizzes, the final assessment, publishing, and who has it.
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Archive, ArrowDown, ArrowLeft, ArrowUp, Award, ClipboardCheck, EyeOff, FolderPlus, Pencil, Plus, Send, Trash2, UserPlus,
} from 'lucide-react'
import {
  addAssessment, addModule, archiveCourse, assignCourse, deleteCourse, deleteMaterial, deleteModule, getCourse,
  publishCourse, reorderMaterials, reorderModules, unpublishCourse, updateCourse, updateModule,
} from '../../api/training'
import { listStaff } from '../../api/directory'
import Modal from '../../components/Modal'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { LoadError, Pill, SectionTitle, Stat, Table } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate } from '../../utils/dates'
import CourseForm from './CourseForm'
import PersonModal from './People'
import { AssessmentEditor } from './Quiz'
import { AddPart, EditPart, OpenButton } from './parts'
import { ADD_KINDS, KIND_ICON } from './helpers'
import { CERT_TONE, KIND_NAMES, STATE_TONE, STATUS_TONE, UNLOCK_NAMES, audienceText, minutes, sizeText } from './labels'

const swap = (list, i, d) => { const ids = [...list]; [ids[i], ids[i + d]] = [ids[i + d], ids[i]]; return ids }

export default function CourseAdmin() {
  const { courseId } = useParams()
  const navigate = useNavigate()
  const { data, error, loading, reload } = useApi(() => getCourse(courseId), courseId)
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(null)         // { kind, moduleId }
  const [part, setPart] = useState(null)
  const [module, setModule] = useState(null)         // {} = new module
  const [quiz, setQuiz] = useState(null)
  const [person, setPerson] = useState(null)
  const [assigning, setAssigning] = useState(false)
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')
  if (loading) return <PageLoader />
  if (!data) return <LoadError error={error} onRetry={reload} />

  const modules = data.modules || []
  const enrolments = data.enrolments || []
  const act = async (fn, after) => {
    setActionError(''); setNotice('')
    const r = await attempt(fn, setActionError)
    if (r) { after?.(r); reload() }
  }
  const newQuiz = (moduleId, title) => act(() => addAssessment(courseId, { title, module_id: moduleId }), (r) => setQuiz(r.data.assessment_id))
  const count = (s) => enrolments.filter(e => e.state === s).length

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <Link to="/training" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" aria-hidden="true" />All courses</Link>
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {notice && <p role="status" className="text-sm font-medium text-green-700">{notice}</p>}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-bold text-slate-900">{data.title}{data.code && <span className="ml-2 text-sm font-medium text-slate-400">{data.code}</span>}</h2>
          <p className="text-sm text-slate-500">
            <Pill tone={STATUS_TONE[data.status]}>{data.status}</Pill>
            {' · '}{audienceText(data)}{data.mandatory ? ' · required' : ''}
            {data.category ? ` · ${data.category}` : ''}{data.level ? ` · ${data.level}` : ''}
            {data.due_days ? ` · ${data.due_days} days to finish` : ''}{data.validity_months ? ` · valid ${data.validity_months} months` : ''}
          </p>
          {data.description && <p className="mt-1 max-w-2xl whitespace-pre-line text-sm text-slate-700">{data.description}</p>}
          <Rules c={data} />
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary" onClick={() => setEditing(true)}><Pencil className="h-4 w-4" aria-hidden="true" />Edit</button>
          {data.status !== 'Published' && (
            <button type="button" className="btn-primary" onClick={() => act(() => publishCourse(courseId),
              (r) => setNotice(`Published. Given to ${r.data.newly_enrolled} staff member${r.data.newly_enrolled === 1 ? '' : 's'}.`))}>
              <Send className="h-4 w-4" aria-hidden="true" />Publish
            </button>
          )}
          {data.status === 'Published' && (
            <>
              <button type="button" className="btn-secondary" onClick={() => setAssigning(true)}><UserPlus className="h-4 w-4" aria-hidden="true" />Give to people</button>
              <button type="button" className="btn-secondary" title="Hide it for corrections; progress is kept"
                onClick={() => act(() => unpublishCourse(courseId), () => setNotice('Unpublished. Staff cannot open it until you publish it again.'))}>
                <EyeOff className="h-4 w-4" aria-hidden="true" />Unpublish
              </button>
            </>
          )}
          {data.status !== 'Archived' && data.status !== 'Draft' && (
            <button type="button" className="btn-secondary" onClick={() => window.confirm('Archive this course? Staff who have not finished will no longer see it. Finished records and certificates stay.') && act(() => archiveCourse(courseId))}>
              <Archive className="h-4 w-4" aria-hidden="true" />Archive
            </button>
          )}
          <button type="button" className="btn-ghost text-red-600" onClick={async () => {
            if (window.confirm(`Delete "${data.title}" with its modules, files, quizzes and everyone's progress?`) && await attempt(() => deleteCourse(courseId), setActionError)) navigate('/training')
          }}><Trash2 className="h-4 w-4" aria-hidden="true" />Delete</button>
        </div>
      </div>

      {!data.cloudinary && (
        <p className="text-xs text-amber-700">Video, audio and picture uploads need Cloudinary set up on the server (CLOUDINARY_URL). Until then, add videos as links.</p>
      )}

      <section className="space-y-3">
        <SectionTitle hint="Staff work through the modules in order. Each module opens as set below; a module is finished when its required parts are done and its required quiz is passed."
          action={<button type="button" className="btn-secondary" onClick={() => setModule({})}><FolderPlus className="h-4 w-4" aria-hidden="true" />Add module</button>}>
          Modules
        </SectionTitle>
        {modules.map((m, i) => (
          <div key={m.module_id} className="card space-y-2 p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <h3 className="font-semibold text-slate-900">{i + 1}. {m.title}{m.status === 'Draft' && <Pill tone="slate" className="ml-2">Draft (hidden)</Pill>}</h3>
                <p className="text-[11px] text-slate-500">
                  {UNLOCK_NAMES[m.unlock]}{m.unlock === 'scheduled' && m.opens_on ? ` (${fmtDate(m.opens_on)})` : ''}
                  {m.mandatory ? ' · required' : ' · optional'}{m.est_minutes ? ` · about ${m.est_minutes} min` : ''}
                </p>
                {m.description && <p className="mt-1 text-sm text-slate-600">{m.description}</p>}
              </div>
              <div className="flex shrink-0">
                <button type="button" className="btn-ghost px-2" disabled={i === 0} aria-label={`Move module ${m.title} up`}
                  onClick={() => act(() => reorderModules(courseId, swap(modules.map(x => x.module_id), i, -1)))}><ArrowUp className="h-4 w-4" aria-hidden="true" /></button>
                <button type="button" className="btn-ghost px-2" disabled={i === modules.length - 1} aria-label={`Move module ${m.title} down`}
                  onClick={() => act(() => reorderModules(courseId, swap(modules.map(x => x.module_id), i, 1)))}><ArrowDown className="h-4 w-4" aria-hidden="true" /></button>
                <button type="button" className="btn-ghost px-2" aria-label={`Edit module ${m.title}`} onClick={() => setModule(m)}><Pencil className="h-4 w-4" aria-hidden="true" /></button>
                <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Delete module ${m.title}`} disabled={modules.length < 2}
                  onClick={() => window.confirm(`Delete module "${m.title}" with its parts and quiz?`) && act(() => deleteModule(m.module_id))}><Trash2 className="h-4 w-4" aria-hidden="true" /></button>
              </div>
            </div>

            <Table step={Infinity} head={['#', 'Part', 'Type', '']} empty={m.materials.length ? null : 'Nothing in this module yet.'}>
              {m.materials.map((x, j) => {
                const Icon = KIND_ICON[x.kind] || KIND_ICON.link
                return (
                  <tr key={x.material_id}>
                    <td className="table-td w-8 text-slate-400">{j + 1}</td>
                    <td className="table-td">
                      <span className="font-medium text-slate-900">{x.title}</span>
                      <span className="block text-[11px] text-slate-500">
                        {x.mandatory ? 'Required' : 'Optional'}{x.allow_download ? '' : ' · no download'}{x.est_minutes ? ` · ${x.est_minutes} min` : ''}
                      </span>
                    </td>
                    <td className="table-td whitespace-nowrap text-xs text-slate-600">
                      <Icon className="mr-1 inline h-4 w-4 align-[-3px] text-slate-400" aria-hidden="true" />{KIND_NAMES[x.kind]}
                      <span className="block text-[11px] text-slate-400">{sizeText(x.size) || minutes(x.duration_seconds)}</span>
                    </td>
                    <td className="table-td whitespace-nowrap text-right">
                      <button type="button" className="btn-ghost px-2" disabled={j === 0} aria-label={`Move ${x.title} up`}
                        onClick={() => act(() => reorderMaterials(m.module_id, swap(m.materials.map(y => y.material_id), j, -1)))}><ArrowUp className="h-4 w-4" aria-hidden="true" /></button>
                      <button type="button" className="btn-ghost px-2" disabled={j === m.materials.length - 1} aria-label={`Move ${x.title} down`}
                        onClick={() => act(() => reorderMaterials(m.module_id, swap(m.materials.map(y => y.material_id), j, 1)))}><ArrowDown className="h-4 w-4" aria-hidden="true" /></button>
                      <OpenButton m={x} onError={setActionError} />
                      <button type="button" className="btn-ghost px-2" aria-label={`Edit ${x.title}`} onClick={() => setPart(x)}><Pencil className="h-4 w-4" aria-hidden="true" /></button>
                      <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Delete ${x.title}`} onClick={() => window.confirm(`Delete "${x.title}"?`) && act(() => deleteMaterial(x.material_id))}>
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                )
              })}
            </Table>

            <div className="flex flex-wrap gap-2">
              {ADD_KINDS.map(k => (
                <button key={k.kind} type="button" className="btn-secondary" onClick={() => setAdding({ kind: k.kind, moduleId: m.module_id })}>
                  <k.icon className="h-4 w-4" aria-hidden="true" />{k.label}
                </button>
              ))}
            </div>
            <QuizList list={m.assessments} onOpen={setQuiz} onAdd={() => newQuiz(m.module_id, `${m.title} quiz`)} addLabel="Add module quiz" />
          </div>
        ))}
      </section>

      <section className="card space-y-2 p-3">
        <SectionTitle hint="Opens once every required module is finished.">Final assessment</SectionTitle>
        <QuizList list={data.final_assessments} onOpen={setQuiz} onAdd={() => newQuiz(null, 'Final assessment')} addLabel="Add final assessment" />
      </section>

      <section>
        <SectionTitle hint={data.status === 'Draft' ? 'Publish the course to give it to staff.' : 'Open a person to see their progress, sign off the practical or approve.'}>Who has it</SectionTitle>
        <div className="mb-2 grid grid-cols-2 gap-2 sm:grid-cols-5">
          <Stat label="Given to" value={enrolments.filter(e => e.state !== 'Withdrawn').length} />
          <Stat label="Completed" value={count('Completed')} tone="green" />
          <Stat label="In progress" value={count('In progress')} tone="blue" />
          <Stat label="To approve" value={count('Awaiting approval')} tone={count('Awaiting approval') ? 'amber' : 'slate'} />
          <Stat label="Overdue" value={count('Overdue')} tone={count('Overdue') ? 'red' : 'slate'} />
        </div>
        <Table head={['Staff', 'Progress', 'Due', 'Status', '']} empty={enrolments.length ? null : 'Nobody yet.'}>
          {enrolments.map(e => (
            <tr key={e.enrolment_id} className="cursor-pointer hover:bg-slate-50" onClick={() => setPerson(e.enrolment_id)}>
              <td className="table-td">
                <span className="font-medium text-slate-900">{e.staff_name}</span>
                <span className="block text-[11px] text-slate-400">{(e.staff_role || '').replace('_', ' ').toLowerCase()}{e.enrol_type === 'Manual' ? ' · given by name' : ''}</span>
              </td>
              <td className="table-td whitespace-nowrap">
                {e.state === 'Completed' ? fmtDate(e.completed_at) : `${e.percent}%`}
                {e.final_score !== null && e.final_score !== undefined && <span className="block text-[11px] text-slate-400">score {e.final_score}%</span>}
              </td>
              <td className="table-td whitespace-nowrap">{e.due_on ? fmtDate(e.due_on) : '—'}</td>
              <td className="table-td">
                <Pill tone={STATE_TONE[e.state]}>{e.state}</Pill>
                {e.certificate && <span className="mt-0.5 block"><Pill tone={CERT_TONE[e.certificate.status]}><Award className="mr-0.5 inline h-3 w-3" aria-hidden="true" />{e.certificate.status}</Pill></span>}
              </td>
              <td className="table-td text-right">
                <button type="button" className="btn-ghost px-2" onClick={(ev) => { ev.stopPropagation(); setPerson(e.enrolment_id) }}>Open</button>
              </td>
            </tr>
          ))}
        </Table>
      </section>

      {editing && <CourseForm initial={data} title="Edit course" save={(body) => updateCourse(courseId, body)}
        onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload() }} />}
      {adding && <AddPart kind={adding.kind} moduleId={adding.moduleId} courseId={courseId} cloudinary={data.cloudinary}
        onClose={() => setAdding(null)} onSaved={() => { setAdding(null); reload() }} />}
      {part && <EditPart part={part} modules={modules} onClose={() => setPart(null)} onSaved={() => { setPart(null); reload() }} />}
      {module && <ModuleForm courseId={courseId} m={module} onClose={() => setModule(null)} onSaved={() => { setModule(null); reload() }} />}
      {quiz && <AssessmentEditor assessmentId={quiz} onClose={() => setQuiz(null)} onChanged={reload} />}
      {person && <PersonModal enrolmentId={person} onClose={() => setPerson(null)} onChanged={reload} />}
      {assigning && <AssignPeople courseId={courseId} taken={new Set(enrolments.map(e => e.user_id))}
        onClose={() => setAssigning(false)} onSaved={(n) => { setAssigning(false); setNotice(`Given to ${n} more staff member${n === 1 ? '' : 's'}.`); reload() }} />}
    </div>
  )
}

function Rules({ c }) {
  const rules = [
    c.strict_order && 'parts in order',
    c.completion_percent < 100 ? `${c.completion_percent}% of required parts` : 'every required part',
    c.require_all_modules && 'every required module',
    c.require_assessments && 'pass the required quizzes',
    c.require_practical && 'practical signed off',
    c.require_approval && 'admin approval',
    c.prerequisite_titles?.length && `after ${c.prerequisite_titles.join(', ')}`,
    c.starts_on && `opens ${fmtDate(c.starts_on)}`,
  ].filter(Boolean)
  return <p className="mt-1 text-xs text-slate-500"><span className="font-semibold text-slate-600">To finish:</span> {rules.join(' · ')}</p>
}

function QuizList({ list, onOpen, onAdd, addLabel }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {list.map(a => (
        <button key={a.assessment_id} type="button" className="btn-secondary" onClick={() => onOpen(a.assessment_id)}>
          <ClipboardCheck className="h-4 w-4" aria-hidden="true" />{a.title}
          <span className={`text-[11px] ${a.questions ? 'text-slate-400' : 'text-amber-700'}`}>
            {a.questions} question{a.questions === 1 ? '' : 's'} · pass {a.pass_mark}%{a.mandatory ? '' : ' · optional'}
          </span>
        </button>
      ))}
      <button type="button" className="btn-ghost" onClick={onAdd}><Plus className="h-4 w-4" aria-hidden="true" />{addLabel}</button>
    </div>
  )
}

function ModuleForm({ courseId, m, onClose, onSaved }) {
  const editing = !!m.module_id
  const [f, setF] = useState({
    title: m.title || '', description: m.description || '', objectives: m.objectives || '', est_minutes: m.est_minutes ?? '',
    mandatory: m.mandatory ?? true, unlock: m.unlock || 'after_previous', opens_on: m.opens_on || '', status: m.status || 'Published',
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const bind = (k) => ({ value: f[k], onChange: e => setF(x => ({ ...x, [k]: e.target.value })) })
  return (
    <Modal open onClose={onClose} title={editing ? 'Edit module' : 'Add module'}>
      <form className="space-y-4" onSubmit={async (e) => {
        e.preventDefault()
        setSaving(true)
        const body = { ...f, description: f.description || null, objectives: f.objectives || null,
          est_minutes: f.est_minutes === '' ? null : Number(f.est_minutes), opens_on: f.unlock === 'scheduled' ? f.opens_on || null : null }
        const r = await attempt(() => (editing ? updateModule(m.module_id, body) : addModule(courseId, body)), setError, 'Could not save')
        setSaving(false)
        if (r) onSaved()
      }}>
        <FormError error={error} />
        <FormGrid>
          <Field label="Module title" required full><input className="input" {...bind('title')} required minLength={2} /></Field>
          <Field label="Opens">
            <select className="input" {...bind('unlock')}>
              {Object.entries(UNLOCK_NAMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </Field>
          {f.unlock === 'scheduled' && <Field label="Opens on" required><input type="date" className="input" {...bind('opens_on')} required /></Field>}
          <Field label="Minutes it takes"><input type="number" min={1} max={10000} className="input" {...bind('est_minutes')} /></Field>
          <Field label="Shown to staff">
            <select className="input" {...bind('status')}><option value="Published">Yes</option><option value="Draft">No (draft)</option></select>
          </Field>
          <Field label="Description" full><textarea className="input min-h-[3rem]" {...bind('description')} /></Field>
          <Field label="Objectives" full><textarea className="input min-h-[3rem]" {...bind('objectives')} /></Field>
        </FormGrid>
        <label className="flex min-h-[2.75rem] items-center gap-2 text-sm">
          <input type="checkbox" className="h-4 w-4" checked={f.mandatory} onChange={e => setF(x => ({ ...x, mandatory: e.target.checked }))} />
          Required (the next module waits for it, and it counts towards finishing the course)
        </label>
        <FormActions saving={saving} onCancel={onClose} />
      </form>
    </Modal>
  )
}

function AssignPeople({ courseId, taken, onClose, onSaved }) {
  const { data } = useApi(() => listStaff(), 'staff')
  const [chosen, setChosen] = useState([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const staff = (data?.staff || []).filter(s => s.role !== 'ADMIN' && !taken.has(s.user_id))
  const toggle = (id) => setChosen(c => (c.includes(id) ? c.filter(x => x !== id) : [...c, id]))
  return (
    <Modal open onClose={onClose} title="Give the course to people">
      <form className="space-y-3" onSubmit={async e => {
        e.preventDefault()
        setSaving(true)
        const r = await attempt(() => assignCourse(courseId, chosen), setError)
        setSaving(false)
        if (r) onSaved(r.data.newly_enrolled)
      }}>
        <FormError error={error} />
        {!staff.length && <p className="text-sm text-slate-500">Everyone already has this course.</p>}
        <div className="max-h-[50vh] space-y-0.5 overflow-y-auto">
          {staff.map(s => (
            <label key={s.user_id} className="flex min-h-[2.75rem] cursor-pointer items-center gap-3 rounded-lg px-2 hover:bg-slate-50">
              <input type="checkbox" className="h-4 w-4" checked={chosen.includes(s.user_id)} onChange={() => toggle(s.user_id)} />
              <span className="text-sm">{s.name}<span className="block text-[11px] text-slate-400">{s.role.replace('_', ' ').toLowerCase()}</span></span>
            </label>
          ))}
        </div>
        <FormActions saving={saving} label={`Give to ${chosen.length || ''}`.trim()} disabled={!chosen.length} onCancel={onClose} />
      </form>
    </Modal>
  )
}
