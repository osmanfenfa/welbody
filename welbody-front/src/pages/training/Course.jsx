// One course. The admin adds and orders its parts and follows who has finished; a staff
// member works through the parts and completes the course (certificate included).
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Archive, ArrowDown, ArrowLeft, ArrowUp, Award, CheckCircle2, Circle, Download, ExternalLink, FileText, Film,
  Image as ImageIcon, Link2, Pencil, Presentation, Send, Trash2, Upload, UserPlus,
} from 'lucide-react'
import {
  addDocument, addLink, addMedia, archiveCourse, assignCourse, completeCourse, deleteCourse, deleteMaterial,
  getCourse, markDone, materialFile, myCourse, publishCourse, removeEnrolment, reorderMaterials, updateCourse,
  uploadToCloudinary,
} from '../../api/training'
import { credentialPdf } from '../../api/ops'
import { listStaff } from '../../api/directory'
import { useAuth } from '../../contexts/AuthContext'
import Modal from '../../components/Modal'
import { Field, FormActions, FormError } from '../../components/form'
import { LoadError, Pill, SectionTitle, Stat, Table } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate } from '../../utils/dates'
import { blobErrorMessage, downloadBlob, openBlob } from '../../utils/files'
import CourseForm from './CourseForm'
import { ROLE_NAMES, STATE_TONE, STATUS_TONE } from './labels'

const KIND = {
  pdf: { icon: FileText, label: 'PDF' }, ppt: { icon: Presentation, label: 'PowerPoint' },
  video: { icon: Film, label: 'Video' }, image: { icon: ImageIcon, label: 'Picture' }, link: { icon: Link2, label: 'Link' },
}

const minutes = (s) => (s ? `${Math.max(1, Math.round(s / 60))} min` : '')
const sizeText = (n) => (n ? (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.ceil(n / 1024)} KB`) : '')

// Slow or metered connection: start with the small copy of videos and pictures.
function prefersSmall() {
  const c = navigator.connection
  return !!(c && (c.saveData || /(^|-)2g|3g/.test(c.effectiveType || '')))
}

export default function Course() {
  const { can } = useAuth()
  return can('training.manage') ? <CourseAdmin /> : <CoursePlayer />
}

// ─────────────────────────────────────────────────────────────── admin

function CourseAdmin() {
  const { courseId } = useParams()
  const navigate = useNavigate()
  const { data, error, loading, reload } = useApi(() => getCourse(courseId), courseId)
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(null)
  const [assigning, setAssigning] = useState(false)
  const [actionError, setActionError] = useState('')
  const [notice, setNotice] = useState('')
  if (loading) return <PageLoader />
  if (!data) return <LoadError error={error} onRetry={reload} />

  const materials = data.material_list || []
  const enrolments = data.enrolments || []
  const act = async (fn, after) => { const r = await attempt(fn, setActionError); if (r) { after?.(r); reload() } }
  const move = (i, d) => {
    const ids = materials.map(m => m.material_id)
    ;[ids[i], ids[i + d]] = [ids[i + d], ids[i]]
    act(() => reorderMaterials(courseId, ids))
  }

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <Link to="/training" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" aria-hidden="true" />All courses</Link>
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {notice && <p role="status" className="text-sm font-medium text-green-700">{notice}</p>}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-bold text-slate-900">{data.title}</h2>
          <p className="text-sm text-slate-500">
            <Pill tone={STATUS_TONE[data.status]}>{data.status}</Pill>
            {' · '}{data.audience.length ? data.audience.map(r => ROLE_NAMES[r] || r).join(', ') : 'Named people only'}
            {data.mandatory ? ' · required' : ''}{data.due_days ? ` · ${data.due_days} days to finish` : ''}
            {data.validity_months ? ` · valid ${data.validity_months} months` : ''}
          </p>
          {data.description && <p className="mt-1 max-w-2xl whitespace-pre-line text-sm text-slate-700">{data.description}</p>}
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
              <button type="button" className="btn-secondary" onClick={() => window.confirm('Archive this course? Staff who have not started will no longer see it. Finished records stay.') && act(() => archiveCourse(courseId))}>
                <Archive className="h-4 w-4" aria-hidden="true" />Archive
              </button>
            </>
          )}
          <button type="button" className="btn-ghost text-red-600" onClick={async () => {
            if (window.confirm(`Delete "${data.title}" with its documents and videos?`) && await attempt(() => deleteCourse(courseId), setActionError)) navigate('/training')
          }}><Trash2 className="h-4 w-4" aria-hidden="true" />Delete</button>
        </div>
      </div>

      <section>
        <SectionTitle hint="Staff go through these in order and tick each one off.">Course content</SectionTitle>
        <div className="mb-2 flex flex-wrap gap-2">
          <button type="button" className="btn-secondary" onClick={() => setAdding('document')}><FileText className="h-4 w-4" aria-hidden="true" />PDF or PowerPoint</button>
          <button type="button" className="btn-secondary" onClick={() => setAdding('video')}><Film className="h-4 w-4" aria-hidden="true" />Video</button>
          <button type="button" className="btn-secondary" onClick={() => setAdding('image')}><ImageIcon className="h-4 w-4" aria-hidden="true" />Picture</button>
          <button type="button" className="btn-secondary" onClick={() => setAdding('link')}><Link2 className="h-4 w-4" aria-hidden="true" />Link</button>
        </div>
        {!data.cloudinary && (
          <p className="mb-2 text-xs text-amber-700">Video and picture uploads need Cloudinary set up on the server (CLOUDINARY_URL). Until then, add videos as links.</p>
        )}
        <Table head={['#', 'Part', 'Type', '']} empty={materials.length ? null : 'Nothing added yet.'}>
          {materials.map((m, i) => {
            const K = KIND[m.kind] || KIND.link
            return (
              <tr key={m.material_id}>
                <td className="table-td w-8 text-slate-400">{i + 1}</td>
                <td className="table-td">
                  <span className="font-medium text-slate-900">{m.title}</span>
                  {m.description && <span className="block text-[11px] text-slate-500">{m.description}</span>}
                </td>
                <td className="table-td whitespace-nowrap text-xs text-slate-600">
                  <K.icon className="mr-1 inline h-4 w-4 align-[-3px] text-slate-400" aria-hidden="true" />{K.label}
                  <span className="block text-[11px] text-slate-400">{sizeText(m.size) || minutes(m.duration_seconds)}</span>
                </td>
                <td className="table-td whitespace-nowrap text-right">
                  <button type="button" className="btn-ghost px-2" disabled={i === 0} aria-label={`Move ${m.title} up`} onClick={() => move(i, -1)}><ArrowUp className="h-4 w-4" aria-hidden="true" /></button>
                  <button type="button" className="btn-ghost px-2" disabled={i === materials.length - 1} aria-label={`Move ${m.title} down`} onClick={() => move(i, 1)}><ArrowDown className="h-4 w-4" aria-hidden="true" /></button>
                  <MaterialOpen m={m} onError={setActionError} />
                  <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Delete ${m.title}`} onClick={() => window.confirm(`Delete "${m.title}"?`) && act(() => deleteMaterial(m.material_id))}>
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </td>
              </tr>
            )
          })}
        </Table>
      </section>

      <section>
        <SectionTitle hint={data.status === 'Draft' ? 'Publish the course to give it to staff.' : undefined}>Who has it</SectionTitle>
        <div className="mb-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Stat label="Given to" value={enrolments.length} />
          <Stat label="Completed" value={enrolments.filter(e => e.state === 'Completed').length} tone="green" />
          <Stat label="In progress" value={enrolments.filter(e => e.state === 'In progress').length} tone="blue" />
          <Stat label="Overdue" value={enrolments.filter(e => e.state === 'Overdue').length} tone="red" />
        </div>
        <Table head={['Staff', 'Progress', 'Due', 'Status', '']} empty={enrolments.length ? null : 'Nobody yet.'}>
          {enrolments.map(e => (
            <tr key={e.enrolment_id}>
              <td className="table-td"><span className="font-medium text-slate-900">{e.staff_name}</span><span className="block text-[11px] text-slate-400">{(e.staff_role || '').replace('_', ' ').toLowerCase()}</span></td>
              <td className="table-td whitespace-nowrap">{e.state === 'Completed' ? fmtDate(e.completed_at) : `${e.materials_done} of ${e.materials_total}`}</td>
              <td className="table-td whitespace-nowrap">{e.due_on ? fmtDate(e.due_on) : '—'}</td>
              <td className="table-td"><Pill tone={STATE_TONE[e.state]}>{e.state}</Pill></td>
              <td className="table-td whitespace-nowrap text-right">
                {e.credential_id ? (
                  <button type="button" className="btn-ghost px-2" aria-label={`Certificate for ${e.staff_name}`} title="Certificate"
                    onClick={async () => { try { downloadBlob(await credentialPdf(e.credential_id), `${e.credential_id}.pdf`) } catch (err) { setActionError(await blobErrorMessage(err, 'Download failed')) } }}>
                    <Award className="h-4 w-4" aria-hidden="true" />
                  </button>
                ) : (
                  <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Take the course away from ${e.staff_name}`}
                    onClick={() => window.confirm(`Take this course away from ${e.staff_name}?`) && act(() => removeEnrolment(e.enrolment_id))}>
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                )}
              </td>
            </tr>
          ))}
        </Table>
      </section>

      {editing && <CourseForm initial={data} title="Edit course" save={(body) => updateCourse(courseId, body)}
        onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload() }} />}
      {adding && <AddMaterial kind={adding} courseId={courseId} cloudinary={data.cloudinary}
        onClose={() => setAdding(null)} onSaved={() => { setAdding(null); reload() }} />}
      {assigning && <AssignPeople courseId={courseId} taken={new Set(enrolments.map(e => e.user_id))}
        onClose={() => setAssigning(false)} onSaved={(n) => { setAssigning(false); setNotice(`Given to ${n} more staff member${n === 1 ? '' : 's'}.`); reload() }} />}
    </div>
  )
}

function MaterialOpen({ m, onError }) {
  if (m.kind === 'pdf' || m.kind === 'ppt') {
    return (
      <button type="button" className="btn-ghost px-2" aria-label={`Open ${m.title}`} onClick={async () => {
        try {
          const r = await materialFile(m.material_id)
          if (m.kind === 'pdf') openBlob(r)
          else downloadBlob(r, m.filename || 'slides.pptx')
        } catch (err) { onError(await blobErrorMessage(err, 'Could not open the file')) }
      }}>{m.kind === 'pdf' ? <ExternalLink className="h-4 w-4" aria-hidden="true" /> : <Download className="h-4 w-4" aria-hidden="true" />}</button>
    )
  }
  if (!m.url) return null
  return <a className="btn-ghost px-2" href={m.url} target="_blank" rel="noopener noreferrer" aria-label={`Open ${m.title}`}><ExternalLink className="h-4 w-4" aria-hidden="true" /></a>
}

const ACCEPT = {
  document: '.pdf,.ppt,.pptx,application/pdf,application/vnd.ms-powerpoint,application/vnd.openxmlformats-officedocument.presentationml.presentation',
  video: 'video/mp4,video/quicktime,video/webm,video/3gpp,.mp4,.mov,.webm,.m4v,.3gp',
  image: 'image/jpeg,image/png,image/webp',
}
const TITLES = { document: 'Add a PDF or PowerPoint', video: 'Add a video', image: 'Add a picture', link: 'Add a link' }

function AddMaterial({ kind, courseId, cloudinary, onClose, onSaved }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [file, setFile] = useState(null)
  const [url, setUrl] = useState('')
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState('')
  const needsCloud = (kind === 'video' || kind === 'image') && !cloudinary

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (kind !== 'link' && !file) { setError('Choose a file.'); return }
    setProgress(0)
    try {
      const name = title.trim() || (file ? file.name.replace(/\.[^.]+$/, '') : '')
      if (kind === 'document') await addDocument(courseId, file, name, description, setProgress)
      else if (kind === 'link') await addLink(courseId, { title: name, url: url.trim(), description: description || null })
      else {
        const media = await uploadToCloudinary(file, kind, setProgress)
        await addMedia(courseId, { ...media, kind, title: name, description: description || null })
      }
      onSaved()
    } catch (err) {
      setError(err?.response ? (await blobErrorMessage(err, 'Could not add it')) : (err?.message || 'Could not add it'))
      setProgress(null)
    }
  }

  return (
    <Modal open onClose={onClose} title={TITLES[kind]}>
      <form className="space-y-4" onSubmit={submit}>
        <FormError error={error} />
        {needsCloud ? (
          <p className="text-sm text-amber-700">Uploads of videos and pictures are not set up on this server yet (Cloudinary). Add the video as a link instead, for example a YouTube address.</p>
        ) : (
          <>
            {kind === 'link' ? (
              <Field label="Address" required hint="Starts with https://">
                <input className="input" type="url" value={url} onChange={e => setUrl(e.target.value)} required placeholder="https://" />
              </Field>
            ) : (
              <Field label="File" required hint={kind === 'document' ? 'PDF, PPT or PPTX, up to 20 MB.' : kind === 'video' ? 'MP4, MOV or WebM, up to 100 MB. Short videos (under 10 minutes) play best on phones.' : 'JPEG, PNG or WebP.'}>
                <input className="input" type="file" accept={ACCEPT[kind]} onChange={e => setFile(e.target.files?.[0] || null)} required />
              </Field>
            )}
            <Field label="Title" required={kind === 'link'} hint={kind === 'link' ? undefined : 'Empty: the file name.'}>
              <input className="input" value={title} onChange={e => setTitle(e.target.value)} required={kind === 'link'} minLength={2} />
            </Field>
            <Field label="Note for staff (optional)">
              <textarea className="input min-h-[4rem]" value={description} onChange={e => setDescription(e.target.value)} />
            </Field>
            {progress !== null && (
              <div aria-live="polite">
                <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full bg-primary-600 transition-all" style={{ width: `${Math.round(progress * 100)}%` }} /></div>
                <p className="mt-1 text-xs text-slate-500">{progress < 1 ? `Uploading… ${Math.round(progress * 100)}%` : 'Saving…'}</p>
              </div>
            )}
          </>
        )}
        <FormActions saving={progress !== null} savingLabel="Adding…" label="Add" icon={Upload} onCancel={onClose} disabled={needsCloud} />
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

// ─────────────────────────────────────────────────────────────── staff

function CoursePlayer() {
  const { courseId } = useParams()
  const { data, error, loading, reload } = useApi(() => myCourse(courseId), courseId)
  const [actionError, setActionError] = useState('')
  const [small, setSmall] = useState(prefersSmall)
  const [finishing, setFinishing] = useState(false)
  if (loading) return <PageLoader />
  if (!data) return <div className="mx-auto max-w-3xl space-y-3"><BackToMine /><LoadError error={error} onRetry={reload} /></div>

  const materials = data.materials || []
  const done = materials.filter(m => m.done).length
  const finished = data.state === 'Completed'
  const tick = async (m) => { if (!m.done && !finished && await attempt(() => markDone(data.enrolment_id, m.material_id), setActionError)) reload() }
  const certificate = async () => {
    try { downloadBlob(await credentialPdf(data.credential_id), `certificate-${data.course.title}.pdf`) }
    catch (err) { setActionError(await blobErrorMessage(err, 'Download failed')) }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <BackToMine />
      <div>
        <h2 className="text-lg font-bold text-slate-900">{data.course.title}</h2>
        <p className="text-sm text-slate-500">
          <Pill tone={STATE_TONE[data.state]}>{data.state}</Pill>
          {data.course.mandatory ? ' · required' : ''}{data.due_on ? ` · due ${fmtDate(data.due_on)}` : ''}
        </p>
        {data.course.description && <p className="mt-2 whitespace-pre-line text-sm text-slate-700">{data.course.description}</p>}
      </div>
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />

      <div>
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>{done} of {materials.length} done</span>
          {materials.some(m => m.kind === 'video' || m.kind === 'image') && (
            <label className="flex cursor-pointer items-center gap-2">
              <input type="checkbox" className="h-4 w-4" checked={small} onChange={e => setSmall(e.target.checked)} />Save data (smaller videos)
            </label>
          )}
        </div>
        <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuemin={0} aria-valuemax={materials.length} aria-valuenow={done}>
          <div className="h-full bg-green-600 transition-all" style={{ width: `${materials.length ? (done / materials.length) * 100 : 0}%` }} />
        </div>
      </div>

      <ol className="space-y-3">
        {materials.map((m, i) => (
          <li key={m.material_id} className="card space-y-2 p-3">
            <div className="flex items-start gap-2">
              {m.done ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-green-600" aria-label="Done" /> : <Circle className="mt-0.5 h-5 w-5 shrink-0 text-slate-300" aria-label="Not done" />}
              <div className="min-w-0 flex-1">
                <p className="font-medium text-slate-900">{i + 1}. {m.title}</p>
                <p className="text-[11px] text-slate-400">{(KIND[m.kind] || KIND.link).label}{m.duration_seconds ? ` · ${minutes(m.duration_seconds)}` : ''}{m.size ? ` · ${sizeText(m.size)}` : ''}</p>
                {m.description && <p className="mt-1 text-sm text-slate-600">{m.description}</p>}
              </div>
            </div>
            {m.kind === 'video' && m.url && (
              <video key={small ? 'low' : 'high'} className="aspect-video w-full rounded-lg bg-black" controls preload="none" playsInline
                poster={m.poster || undefined} src={small ? m.url_low : m.url} onEnded={() => tick(m)} />
            )}
            {m.kind === 'image' && m.url && <img className="max-h-[60vh] w-full rounded-lg object-contain" src={small ? m.url_low : m.url} alt={m.title} loading="lazy" />}
            <div className="flex flex-wrap gap-2">
              {(m.kind === 'pdf' || m.kind === 'ppt' || m.kind === 'link') && <MaterialButton m={m} onError={setActionError} />}
              {!m.done && !finished && (
                <button type="button" className="btn-secondary" onClick={() => tick(m)}>
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />{m.kind === 'video' ? 'I have watched it' : m.kind === 'image' ? 'I have looked at it' : 'I have read it'}
                </button>
              )}
            </div>
          </li>
        ))}
      </ol>

      {finished ? (
        <div className="card flex flex-wrap items-center justify-between gap-3 p-4">
          <p className="text-sm font-semibold text-green-700">Completed on {fmtDate(data.completed_at)}. It is now in your licences and training.</p>
          {data.credential_id && <button type="button" className="btn-primary" onClick={certificate}><Award className="h-4 w-4" aria-hidden="true" />Certificate (PDF)</button>}
        </div>
      ) : (
        <div className="flex justify-end">
          <button type="button" className="btn-primary" disabled={done < materials.length || finishing} onClick={async () => {
            setFinishing(true)
            if (await attempt(() => completeCourse(data.enrolment_id), setActionError)) reload()
            setFinishing(false)
          }}>
            <Award className="h-4 w-4" aria-hidden="true" />{done < materials.length ? `Finish every part (${materials.length - done} left)` : 'Complete the course'}
          </button>
        </div>
      )}
    </div>
  )
}

function BackToMine() {
  return <Link to="/training" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" aria-hidden="true" />My training</Link>
}

function MaterialButton({ m, onError }) {
  if (m.kind === 'link') {
    return <a className="btn-secondary" href={m.url} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-4 w-4" aria-hidden="true" />Open link</a>
  }
  return (
    <button type="button" className="btn-secondary" onClick={async () => {
      try {
        const r = await materialFile(m.material_id)
        if (m.kind === 'pdf') openBlob(r)
        else downloadBlob(r, m.filename || 'slides.pptx')
      } catch (err) { onError(await blobErrorMessage(err, 'Could not open the file')) }
    }}>
      {m.kind === 'pdf' ? <><ExternalLink className="h-4 w-4" aria-hidden="true" />Open PDF</> : <><Download className="h-4 w-4" aria-hidden="true" />Download slides</>}
    </button>
  )
}
