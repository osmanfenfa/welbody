// A staff member works through a course: modules open in turn, each part is opened then marked done,
// quizzes are taken, and the course is completed once every rule is met. The server checks every step.
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Award, CheckCircle2, ChevronDown, ChevronUp, Circle, ClipboardCheck, Download, ExternalLink, Lock, ShieldCheck } from 'lucide-react'
import { completeCourse, markDone, myCourse, openPart } from '../../api/training'
import { FormError } from '../../components/form'
import { LoadError, Pill } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate } from '../../utils/dates'
import { CERT_TONE, KIND_NAMES, STATE_TONE, minutes, sizeText } from './labels'
import { KIND_ICON, downloadCertificate, openDocument } from './helpers'
import { Requirements } from './People'
import { QuizRunner } from './Quiz'

// Slow or metered connection: start with the small copy of videos and pictures.
function prefersSmall() {
  const c = navigator.connection
  return !!(c && (c.saveData || /(^|-)2g|3g/.test(c.effectiveType || '')))
}

const DONE_LABEL = { video: 'I have watched it', audio: 'I have listened to it', image: 'I have looked at it' }

export default function CoursePlayer() {
  const { courseId } = useParams()
  const { data, error, loading, reload } = useApi(() => myCourse(courseId), courseId)
  const [actionError, setActionError] = useState('')
  const [small, setSmall] = useState(prefersSmall)
  const [finishing, setFinishing] = useState(false)
  const [quiz, setQuiz] = useState(null)
  if (loading) return <PageLoader />
  if (!data) return <div className="mx-auto max-w-3xl space-y-3"><BackToMine /><LoadError error={error} onRetry={reload} /></div>

  const finished = data.status === 'Completed'
  const waiting = data.status === 'Awaiting approval'
  const working = !finished && !waiting && !data.locked
  const hasMedia = data.modules.some(m => m.parts.some(p => ['video', 'audio', 'image'].includes(p.kind)))
  const cert = data.certificate

  const open = async (p) => {
    if (!working || p.opened || p.done) return true
    const r = await attempt(() => openPart(data.enrolment_id, p.material_id), setActionError)
    if (r) reload()
    return !!r
  }
  const done = async (p) => {
    if (!working || p.done) return
    setActionError('')
    if (!p.opened && !(await open(p))) return
    if (await attempt(() => markDone(data.enrolment_id, p.material_id), setActionError)) reload()
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <BackToMine />
      <div>
        <h2 className="text-lg font-bold text-slate-900">{data.course.title}</h2>
        <p className="text-sm text-slate-500">
          <Pill tone={STATE_TONE[data.state]}>{data.state}</Pill>
          {data.course.mandatory ? ' · required' : ''}{data.due_on ? ` · due ${fmtDate(data.due_on)}` : ''}
          {data.course.duration_hours ? ` · about ${data.course.duration_hours} h` : ''}
        </p>
        {data.course.description && <p className="mt-2 whitespace-pre-line text-sm text-slate-700">{data.course.description}</p>}
        {data.course.outcomes && <p className="mt-2 whitespace-pre-line text-sm text-slate-600"><span className="font-semibold">You will be able to: </span>{data.course.outcomes}</p>}
      </div>
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {data.locked && <p className="flex items-center gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-800"><Lock className="h-4 w-4 shrink-0" aria-hidden="true" />{data.locked}</p>}

      <div>
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>{finished ? 'Completed' : `${data.percent}% of the required parts done`}</span>
          {hasMedia && (
            <label className="flex cursor-pointer items-center gap-2">
              <input type="checkbox" className="h-4 w-4" checked={small} onChange={e => setSmall(e.target.checked)} />Save data (smaller videos)
            </label>
          )}
        </div>
        <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={data.percent} aria-label="Progress">
          <div className="h-full bg-green-600 transition-all" style={{ width: `${data.percent}%` }} />
        </div>
      </div>

      <ol className="space-y-4">
        {data.modules.map((m, i) => (
          <li key={m.module_id} className="space-y-2">
            <div className="flex items-start gap-2">
              {m.complete ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-green-600" aria-label="Finished" />
                : m.locked ? <Lock className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" aria-label="Locked" />
                  : <Circle className="mt-0.5 h-5 w-5 shrink-0 text-slate-300" aria-label="Not finished" />}
              <div className="min-w-0">
                <h3 className="font-semibold text-slate-900">{/^module\b/i.test(m.title) ? m.title : `Module ${i + 1}: ${m.title}`}{!m.mandatory && <span className="ml-1 text-xs font-normal text-slate-400">(optional)</span>}</h3>
                {m.locked ? <p className="text-sm text-amber-700">{m.locked}</p> : m.description && <p className="text-sm text-slate-600">{m.description}</p>}
              </div>
            </div>
            {!m.locked && (
              <ol className="space-y-2 sm:ml-7">
                {m.parts.map((p, j) => <Part key={p.material_id} p={p} n={j + 1} small={small} working={working} onOpen={open} onDone={done} onError={setActionError} />)}
                {m.quizzes.map(q => <QuizCard key={q.assessment_id} q={q} working={working} onStart={() => setQuiz(q)} />)}
              </ol>
            )}
          </li>
        ))}
      </ol>

      {data.final.length > 0 && (
        <section className="space-y-2">
          <h3 className="font-semibold text-slate-900">Final assessment</h3>
          {data.final.map(q => <QuizCard key={q.assessment_id} q={q} working={working} onStart={() => setQuiz(q)} />)}
        </section>
      )}

      {data.course.require_practical && !finished && (
        <section className="card p-3 text-sm">
          <p className="font-semibold text-slate-900">Practical skills</p>
          {data.course.practical_notes && <p className="mt-1 whitespace-pre-line text-slate-600">{data.course.practical_notes}</p>}
          <p className={`mt-1 ${data.practical_signed_at ? 'text-green-700' : 'text-slate-600'}`}>
            {data.practical_signed_at ? `Signed off by ${data.practical_signed_by} on ${fmtDate(data.practical_signed_at)}.`
              : data.practical_result ? `Not yet passed: ${data.practical_result}` : 'A supervisor checks these in person and signs them off here.'}
          </p>
        </section>
      )}

      {finished ? (
        <div className="card space-y-2 p-4">
          <p className="text-sm font-semibold text-green-700">Completed on {fmtDate(data.completed_at)}{data.final_score !== null && data.final_score !== undefined ? ` with ${data.final_score}%` : ''}. It is now in your licences and training.</p>
          {cert && (
            <p className="text-sm text-slate-600">
              <Pill tone={CERT_TONE[cert.status]}>{cert.status}</Pill> Certificate no. {cert.number}
              {cert.expires_on ? ` · valid until ${fmtDate(cert.expires_on)}` : ''}
              {' · '}<a className="text-primary-700 underline" href={cert.verify_url} target="_blank" rel="noopener noreferrer">check it online</a>
            </p>
          )}
          {data.credential_id && (
            <button type="button" className="btn-primary" onClick={() => downloadCertificate(data.credential_id, data.course.title, setActionError)}>
              <Award className="h-4 w-4" aria-hidden="true" />Certificate (PDF)
            </button>
          )}
        </div>
      ) : waiting ? (
        <p role="status" className="card flex items-center gap-2 p-4 text-sm font-semibold text-amber-800">
          <ShieldCheck className="h-5 w-5" aria-hidden="true" />Finished. Waiting for the administrator to approve it; you will be told when the certificate is ready.
        </p>
      ) : (
        <section className="card space-y-3 p-4">
          <h3 className="text-sm font-semibold text-slate-900">To complete the course</h3>
          <Requirements list={data.requirements} />
          <div className="flex justify-end">
            <button type="button" className="btn-primary" disabled={!data.ready || finishing} onClick={async () => {
              setFinishing(true)
              if (await attempt(() => completeCourse(data.enrolment_id), setActionError)) reload()
              setFinishing(false)
            }}>
              <Award className="h-4 w-4" aria-hidden="true" />{data.ready ? 'Complete the course' : 'Not finished yet'}
            </button>
          </div>
        </section>
      )}

      {quiz && <QuizRunner enrolmentId={data.enrolment_id} quiz={quiz} onClose={() => setQuiz(null)} onFinished={reload} />}
    </div>
  )
}

function BackToMine() {
  return <Link to="/training" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" aria-hidden="true" />My training</Link>
}

function Part({ p, n, small, working, onOpen, onDone, onError }) {
  const [expanded, setExpanded] = useState(false)
  const Icon = KIND_ICON[p.kind] || KIND_ICON.link
  const meta = [KIND_NAMES[p.kind], p.duration_seconds && minutes(p.duration_seconds), p.size && sizeText(p.size),
    p.est_minutes && `about ${p.est_minutes} min`, !p.mandatory && 'optional'].filter(Boolean).join(' · ')

  return (
    <li className={`card space-y-2 p-3 ${p.locked ? 'opacity-70' : ''}`}>
      <div className="flex items-start gap-2">
        {p.done ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-green-600" aria-label="Done" />
          : p.locked ? <Lock className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" aria-label="Locked" />
            : <Icon className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" aria-hidden="true" />}
        <div className="min-w-0 flex-1">
          <p className="font-medium text-slate-900">{n}. {p.title}</p>
          <p className="text-[11px] text-slate-400">{meta}</p>
          {p.locked ? <p className="mt-1 text-sm text-amber-700">{p.locked}</p> : p.description && <p className="mt-1 text-sm text-slate-600">{p.description}</p>}
        </div>
      </div>
      {!p.locked && (
        <>
          {p.kind === 'video' && p.url && (
            <video key={small ? 'low' : 'high'} className="aspect-video w-full rounded-lg bg-black" controls preload="none" playsInline
              controlsList={p.allow_download ? undefined : 'nodownload'} poster={p.poster || undefined}
              src={small ? p.url_low : p.url} onPlay={() => onOpen(p)} onEnded={() => onDone(p)} />
          )}
          {p.kind === 'audio' && p.url && (
            <audio className="w-full" controls preload="none" controlsList={p.allow_download ? undefined : 'nodownload'}
              src={small ? p.url_low || p.url : p.url} onPlay={() => onOpen(p)} onEnded={() => onDone(p)} />
          )}
          {p.kind === 'image' && p.url && expanded && <img className="max-h-[60vh] w-full rounded-lg object-contain" src={small ? p.url_low : p.url} alt={p.title} loading="lazy" />}
          {p.kind === 'text' && expanded && <div className="whitespace-pre-line rounded-lg bg-slate-50 p-3 text-sm leading-relaxed text-slate-800">{p.body}</div>}
          <div className="flex flex-wrap gap-2">
            {p.kind === 'link' && (
              <a className="btn-secondary" href={p.url} target="_blank" rel="noopener noreferrer" onClick={() => onOpen(p)}>
                <ExternalLink className="h-4 w-4" aria-hidden="true" />Open link
              </a>
            )}
            {(p.kind === 'pdf' || p.kind === 'ppt') && (
              <button type="button" className="btn-secondary" onClick={async () => { if (await onOpen(p)) openDocument(p, onError) }}>
                {p.kind === 'pdf' ? <><ExternalLink className="h-4 w-4" aria-hidden="true" />Open PDF</> : <><Download className="h-4 w-4" aria-hidden="true" />Download slides</>}
              </button>
            )}
            {(p.kind === 'text' || p.kind === 'image') && (
              <button type="button" className="btn-secondary" aria-expanded={expanded} onClick={() => { setExpanded(x => !x); onOpen(p) }}>
                {expanded ? <ChevronUp className="h-4 w-4" aria-hidden="true" /> : <ChevronDown className="h-4 w-4" aria-hidden="true" />}
                {expanded ? 'Hide' : p.kind === 'text' ? 'Read' : 'Show picture'}
              </button>
            )}
            {working && !p.done && (
              <button type="button" className="btn-secondary" onClick={() => onDone(p)}>
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />{DONE_LABEL[p.kind] || 'I have read it'}
              </button>
            )}
          </div>
        </>
      )}
    </li>
  )
}

function QuizCard({ q, working, onStart }) {
  const status = q.passed ? `Passed (${q.best}%)` : q.best !== null && q.best !== undefined ? `Best so far ${q.best}%` : 'Not taken yet'
  const limits = [`pass mark ${q.pass_mark}%`, `${q.questions} question${q.questions === 1 ? '' : 's'}`,
    q.time_limit_minutes && `${q.time_limit_minutes} min`, q.attempts_left !== null && q.attempts_left !== undefined && `${q.attempts_left} attempt${q.attempts_left === 1 ? '' : 's'} left`,
    !q.mandatory && 'optional'].filter(Boolean).join(' · ')
  return (
    <li className="card flex flex-wrap items-center justify-between gap-2 p-3">
      <div className="flex min-w-0 items-start gap-2">
        {q.passed ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-green-600" aria-label="Passed" /> : <ClipboardCheck className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" aria-hidden="true" />}
        <div>
          <p className="font-medium text-slate-900">{q.title}</p>
          <p className="text-[11px] text-slate-400">{limits}</p>
          <p className={`text-sm ${q.passed ? 'text-green-700' : 'text-slate-600'}`}>{status}</p>
          {q.blocked && !q.passed && !q.open_attempt_id && <p className="text-sm text-amber-700">{q.blocked}</p>}
        </div>
      </div>
      {working && (q.open_attempt_id || !q.blocked) && (
        <button type="button" className="btn-primary" onClick={onStart}>{q.open_attempt_id ? 'Carry on' : q.attempts_used ? 'Try again' : 'Start'}</button>
      )}
    </li>
  )
}
