// The admin's view of one person on a course: their progress, the practical sign-off, approval,
// withdrawing, fresh quiz attempts and the certificate.
import { useState } from 'react'
import { Award, Ban, CheckCircle2, Circle, Lock, RotateCcw, Trash2, Undo2 } from 'lucide-react'
import {
  approveEnrolment, enrolmentDetail, reinstateEnrolment, removeEnrolment, resetAttempts, returnEnrolment,
  revokeCertificate, signPractical, withdrawEnrolment,
} from '../../api/training'
import Modal from '../../components/Modal'
import { Field, FormError } from '../../components/form'
import { LoadError, Pill, Paged } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate } from '../../utils/dates'
import { CERT_TONE, STATE_TONE } from './labels'
import { downloadCertificate } from './helpers'

export function Requirements({ list }) {
  return (
    <ul className="space-y-1">
      {list.map(r => (
        <li key={r.key} className="flex items-start gap-2 text-sm">
          {r.met ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-green-600" aria-label="Met" /> : <Circle className="mt-0.5 h-4 w-4 shrink-0 text-slate-300" aria-label="Not yet" />}
          <span className={r.met ? 'text-slate-700' : 'text-slate-900'}>{r.label}{r.detail && <span className="text-slate-500"> ({r.detail})</span>}</span>
        </li>
      ))}
    </ul>
  )
}

export default function PersonModal({ enrolmentId, onClose, onChanged }) {
  const { data: p, error, loading, reload } = useApi(() => enrolmentDetail(enrolmentId), `enr-${enrolmentId}`)
  const [actionError, setActionError] = useState('')
  const [practical, setPractical] = useState('')
  const [busy, setBusy] = useState(false)
  const act = async (fn, close) => {
    setBusy(true)
    const r = await attempt(fn, setActionError)
    setBusy(false)
    if (r) { onChanged(); if (close) onClose(); else reload() }
  }
  const quizzes = p ? [...p.modules.flatMap(m => m.quizzes), ...p.final] : []

  return (
    <Modal open onClose={onClose} title={p ? p.staff_name : 'Progress'} size="lg">
      {loading ? <PageLoader /> : !p ? <LoadError error={error} onRetry={reload} /> : (
        <div className="space-y-5">
          <FormError error={actionError} />
          <p className="text-sm text-slate-600">
            <Pill tone={STATE_TONE[p.state]}>{p.state}</Pill>
            {' · '}{p.percent}% of the required parts{p.due_on ? ` · due ${fmtDate(p.due_on)}` : ''}
            {' · '}{p.enrol_type === 'Manual' ? `given by ${p.assigned_by || 'the admin'}` : 'given automatically'}
            {p.score !== null && p.score !== undefined ? ` · score ${p.score}%` : ''}
          </p>
          {p.locked && <p className="flex items-center gap-1 text-sm text-amber-700"><Lock className="h-4 w-4" aria-hidden="true" />{p.locked}</p>}

          <section>
            <h3 className="mb-1 text-sm font-semibold text-slate-900">Completion rules</h3>
            <Requirements list={p.requirements} />
          </section>

          <section>
            <h3 className="mb-1 text-sm font-semibold text-slate-900">Modules</h3>
            <ul className="space-y-1 text-sm">
              {p.modules.map(m => (
                <li key={m.module_id} className="flex flex-wrap items-center gap-2">
                  {m.complete ? <CheckCircle2 className="h-4 w-4 text-green-600" aria-label="Finished" /> : m.locked ? <Lock className="h-4 w-4 text-slate-400" aria-label="Locked" /> : <Circle className="h-4 w-4 text-slate-300" aria-label="Not finished" />}
                  <span className="font-medium">{m.title}</span>
                  <span className="text-xs text-slate-500">{m.parts.filter(x => x.done).length} of {m.parts.length} parts</span>
                  {m.quizzes.map(q => <span key={q.assessment_id} className="text-xs text-slate-500">· {q.title}: {q.passed ? `passed (${q.best}%)` : q.best !== null ? `best ${q.best}%` : 'not taken'}</span>)}
                </li>
              ))}
            </ul>
          </section>

          {p.attempts.length > 0 && (
            <section>
              <h3 className="mb-1 text-sm font-semibold text-slate-900">Quiz attempts</h3>
              <Paged as="ul" className="space-y-0.5 text-sm text-slate-700">
                {p.attempts.map(t => (
                  <li key={t.attempt_id}>{t.assessment} #{t.number}: {t.percent}% {t.passed ? '(passed)' : t.late ? '(late)' : '(not passed)'} · {fmtDate(t.submitted_at)}</li>
                ))}
              </Paged>
            </section>
          )}

          {quizzes.some(q => q.attempts_used > 0) && !['Completed', 'Withdrawn'].includes(p.status) && (
            <section className="flex flex-wrap gap-2">
              {quizzes.filter(q => q.attempts_used > 0).map(q => (
                <button key={q.assessment_id} type="button" className="btn-secondary" disabled={busy}
                  onClick={() => window.confirm(`Clear ${p.staff_name}'s attempts at "${q.title}" so they can take it again?`) && act(() => resetAttempts(enrolmentId, q.assessment_id))}>
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />Fresh attempts: {q.title}
                </button>
              ))}
            </section>
          )}

          {p.course.require_practical && (
            <section className="space-y-2">
              <h3 className="text-sm font-semibold text-slate-900">Practical skills</h3>
              {p.course.practical_notes && <p className="whitespace-pre-line text-sm text-slate-600">{p.course.practical_notes}</p>}
              {p.practical_signed_at
                ? <p className="text-sm text-green-700">Signed off by {p.practical_signed_by} on {fmtDate(p.practical_signed_at)}.{p.practical_result ? ` ${p.practical_result}` : ''}</p>
                : p.practical_result && <p className="text-sm text-amber-700">Not yet passed: {p.practical_result}</p>}
              {p.status !== 'Completed' && (
                <>
                  <Field label="What you observed">
                    <textarea className="input min-h-[3rem]" value={practical} onChange={e => setPractical(e.target.value)} />
                  </Field>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="btn-primary" disabled={busy || practical.trim().length < 3} onClick={() => act(() => signPractical(enrolmentId, { passed: true, result: practical }))}>
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />Sign off
                    </button>
                    <button type="button" className="btn-secondary" disabled={busy || practical.trim().length < 3} onClick={() => act(() => signPractical(enrolmentId, { passed: false, result: practical }))}>
                      Not yet
                    </button>
                  </div>
                </>
              )}
            </section>
          )}

          {p.status === 'Awaiting approval' && (
            <section className="flex flex-wrap gap-2 rounded-lg bg-amber-50 p-3">
              <p className="w-full text-sm text-amber-800">{p.staff_name} has met every rule and is waiting for your approval.</p>
              <button type="button" className="btn-primary" disabled={busy} onClick={() => act(() => approveEnrolment(enrolmentId))}>
                <Award className="h-4 w-4" aria-hidden="true" />Approve and issue
              </button>
              <button type="button" className="btn-secondary" disabled={busy} onClick={() => {
                const why = window.prompt('Why is it sent back? They will see this.')
                if (why !== null) act(() => returnEnrolment(enrolmentId, why))
              }}><Undo2 className="h-4 w-4" aria-hidden="true" />Send back</button>
            </section>
          )}

          {p.certificate && (
            <section className="space-y-1">
              <h3 className="text-sm font-semibold text-slate-900">Certificate</h3>
              <p className="text-sm text-slate-700">
                <Pill tone={CERT_TONE[p.certificate.status]}>{p.certificate.status}</Pill>{' '}
                No. {p.certificate.number} · issued {fmtDate(p.certificate.issued_on)}
                {p.certificate.expires_on ? ` · valid until ${fmtDate(p.certificate.expires_on)}` : ''}
              </p>
              {p.certificate.revoked_reason && <p className="text-sm text-red-700">Revoked: {p.certificate.revoked_reason}</p>}
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-secondary" onClick={() => downloadCertificate(p.credential_id, p.course.title, setActionError)}>
                  <Award className="h-4 w-4" aria-hidden="true" />Certificate (PDF)
                </button>
                {p.certificate.status !== 'Revoked' && (
                  <button type="button" className="btn-ghost text-red-600" disabled={busy} onClick={() => {
                    const why = window.prompt('Why is the certificate revoked? (at least 5 characters)')
                    if (why && why.trim().length >= 5) act(() => revokeCertificate(p.certificate.certificate_id, why.trim()))
                  }}><Ban className="h-4 w-4" aria-hidden="true" />Revoke</button>
                )}
              </div>
            </section>
          )}
          {!p.certificate && p.credential_id && (
            <button type="button" className="btn-secondary" onClick={() => downloadCertificate(p.credential_id, p.course.title, setActionError)}>
              <Award className="h-4 w-4" aria-hidden="true" />Record (PDF)
            </button>
          )}

          <section className="flex flex-wrap justify-between gap-2 border-t border-slate-100 pt-4">
            {p.status === 'Withdrawn' ? (
              <button type="button" className="btn-secondary" disabled={busy} onClick={() => act(() => reinstateEnrolment(enrolmentId))}>Give it back</button>
            ) : p.status !== 'Completed' && (
              <button type="button" className="btn-secondary" disabled={busy} onClick={() => {
                const why = window.prompt(`Withdraw ${p.staff_name} from the course? Their progress is kept. Reason (optional):`)
                if (why !== null) act(() => withdrawEnrolment(enrolmentId, why || null))
              }}>Withdraw</button>
            )}
            {p.status !== 'Completed' && (
              <button type="button" className="btn-ghost text-red-600" disabled={busy}
                onClick={() => window.confirm(`Take this course away from ${p.staff_name} and delete their progress?`) && act(() => removeEnrolment(enrolmentId), true)}>
                <Trash2 className="h-4 w-4" aria-hidden="true" />Remove
              </button>
            )}
          </section>
        </div>
      )}
    </Modal>
  )
}
