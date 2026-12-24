// Quizzes: the admin's editor (settings and questions) and the runner staff answer them in.
import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, Clock, Pencil, Plus, Trash2, XCircle } from 'lucide-react'
import {
  addQuestion, deleteAssessment, deleteQuestion, getAssessment, startAttempt, submitAttempt, updateAssessment, updateQuestion,
} from '../../api/training'
import Modal from '../../components/Modal'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { LoadError } from '../../components/ui'
import { attempt, useApi } from '../../utils/useApi'
import { QUESTION_KINDS } from './labels'

// ─────────────────────────────────────────────────────────────── admin

export function AssessmentEditor({ assessmentId, onClose, onChanged }) {
  const { data, error, loading, reload } = useApi(() => getAssessment(assessmentId), `asm-${assessmentId}`)
  const [question, setQuestion] = useState(null)   // {} = new, or the question being edited
  const [actionError, setActionError] = useState('')
  const changed = () => { reload(); onChanged() }

  return (
    <Modal open onClose={onClose} title={data ? data.title : 'Quiz'} size="lg">
      <div className="space-y-4">
        <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
        {!loading && data && (
          <>
            <QuizSettings a={data} onSaved={changed} />
            <section className="space-y-2 border-t border-slate-100 pt-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">Questions ({data.question_list.length})</h3>
                <button type="button" className="btn-secondary" onClick={() => setQuestion({})}><Plus className="h-4 w-4" aria-hidden="true" />Add question</button>
              </div>
              {!data.question_list.length && <p className="text-sm text-slate-500">No questions yet. A required quiz needs questions before the course can be published.</p>}
              <ol className="space-y-2">
                {data.question_list.map((q, i) => (
                  <li key={q.question_id} className="rounded-lg border border-slate-200 p-3 text-sm">
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-medium text-slate-900">{i + 1}. {q.text} <span className="text-xs font-normal text-slate-400">({QUESTION_KINDS[q.kind]}, {q.marks} mark{q.marks === 1 ? '' : 's'})</span></p>
                      <div className="flex shrink-0">
                        <button type="button" className="btn-ghost px-2" aria-label={`Edit question ${i + 1}`} onClick={() => setQuestion(q)}><Pencil className="h-4 w-4" aria-hidden="true" /></button>
                        <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Delete question ${i + 1}`}
                          onClick={async () => { if (window.confirm('Delete this question?') && await attempt(() => deleteQuestion(q.question_id), setActionError)) changed() }}>
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                    <ul className="mt-1 space-y-0.5">
                      {q.options.map((o, j) => (
                        <li key={j} className={q.correct.includes(j) ? 'font-medium text-green-700' : 'text-slate-600'}>
                          {q.correct.includes(j) ? '✓ ' : '· '}{o}
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ol>
            </section>
            <div className="flex justify-between border-t border-slate-100 pt-4">
              <button type="button" className="btn-ghost text-red-600" onClick={async () => {
                if (window.confirm(`Delete "${data.title}" with its questions and everyone's attempts?`) && await attempt(() => deleteAssessment(assessmentId), setActionError)) { onChanged(); onClose() }
              }}><Trash2 className="h-4 w-4" aria-hidden="true" />Delete quiz</button>
              <button type="button" className="btn-primary" onClick={onClose}>Done</button>
            </div>
          </>
        )}
      </div>
      {question && <QuestionForm assessmentId={assessmentId} q={question} onClose={() => setQuestion(null)} onSaved={() => { setQuestion(null); changed() }} />}
    </Modal>
  )
}

function QuizSettings({ a, onSaved }) {
  const [f, setF] = useState(() => ({
    title: a.title, instructions: a.instructions || '', pass_mark: a.pass_mark, max_attempts: a.max_attempts ?? '',
    time_limit_minutes: a.time_limit_minutes ?? '', shuffle_questions: a.shuffle_questions, shuffle_options: a.shuffle_options,
    show_answers: a.show_answers, mandatory: a.mandatory,
  }))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const bind = (k) => ({ value: f[k], onChange: e => { setSaved(false); setF(x => ({ ...x, [k]: e.target.value })) } })
  const check = (k, label) => (
    <label className="flex min-h-[2.5rem] items-center gap-2 text-sm">
      <input type="checkbox" className="h-4 w-4" checked={f[k]} onChange={e => { setSaved(false); setF(x => ({ ...x, [k]: e.target.checked })) }} />{label}
    </label>
  )
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault()
      setSaving(true)
      const r = await attempt(() => updateAssessment(a.assessment_id, {
        ...f, module_id: a.module_id, instructions: f.instructions || null, pass_mark: Number(f.pass_mark),
        max_attempts: f.max_attempts === '' ? null : Number(f.max_attempts),
        time_limit_minutes: f.time_limit_minutes === '' ? null : Number(f.time_limit_minutes),
      }), setError, 'Could not save')
      setSaving(false)
      if (r) { setSaved(true); onSaved() }
    }}>
      <FormError error={error} />
      <FormGrid cols={3}>
        <Field label="Quiz title" required full><input className="input" {...bind('title')} required minLength={2} /></Field>
        <Field label="Pass mark (%)" required><input type="number" min={1} max={100} className="input" {...bind('pass_mark')} required /></Field>
        <Field label="Attempts allowed" hint="Empty: no limit."><input type="number" min={1} max={20} className="input" {...bind('max_attempts')} /></Field>
        <Field label="Time limit (minutes)" hint="Empty: no limit."><input type="number" min={1} max={300} className="input" {...bind('time_limit_minutes')} /></Field>
        <Field label="Instructions" full><textarea className="input min-h-[3rem]" {...bind('instructions')} /></Field>
      </FormGrid>
      <div className="grid grid-cols-1 sm:grid-cols-2">
        {check('mandatory', 'Required to pass')}
        {check('show_answers', 'Show the right answers after sending')}
        {check('shuffle_questions', 'Shuffle the questions')}
        {check('shuffle_options', 'Shuffle the answers')}
      </div>
      <div className="flex items-center justify-end gap-3">
        {saved && <span role="status" className="text-sm text-green-700">Saved</span>}
        <button type="submit" className="btn-secondary" disabled={saving}>{saving ? 'Saving…' : 'Save settings'}</button>
      </div>
    </form>
  )
}

function QuestionForm({ assessmentId, q, onClose, onSaved }) {
  const editing = !!q.question_id
  const [kind, setKind] = useState(q.kind || 'single')
  const [text, setText] = useState(q.text || '')
  const [options, setOptions] = useState(q.kind && q.kind !== 'true_false' ? q.options : ['', '', '', ''])
  const [correct, setCorrect] = useState(q.correct || [])
  const [marks, setMarks] = useState(q.marks || 1)
  const [explanation, setExplanation] = useState(q.explanation || '')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const shown = kind === 'true_false' ? ['True', 'False'] : options
  const pick = (i) => setCorrect(c => (kind === 'multiple' ? (c.includes(i) ? c.filter(x => x !== i) : [...c, i]) : [i]))

  const submit = async (e) => {
    e.preventDefault()
    // Keep the right answers pointing at the same options once empty ones are dropped.
    const kept = shown.map((o, i) => [o.trim(), i]).filter(([o]) => o)
    const body = {
      kind, text, marks: Number(marks), explanation: explanation || null,
      options: kept.map(([o]) => o), correct: kept.map(([, i], j) => (correct.includes(i) ? j : -1)).filter(j => j >= 0),
    }
    if (!body.correct.length) { setError('Mark the right answer.'); return }
    setSaving(true)
    const r = await attempt(() => (editing ? updateQuestion(q.question_id, body) : addQuestion(assessmentId, body)), setError, 'Could not save')
    setSaving(false)
    if (r) onSaved()
  }

  return (
    <Modal open onClose={onClose} title={editing ? 'Edit question' : 'Add question'}>
      <form className="space-y-4" onSubmit={submit}>
        <FormError error={error} />
        <FormGrid>
          <Field label="Kind">
            <select className="input" value={kind} onChange={e => { setKind(e.target.value); setCorrect([]) }}>
              {Object.entries(QUESTION_KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </Field>
          <Field label="Marks"><input type="number" min={1} max={20} className="input" value={marks} onChange={e => setMarks(e.target.value)} /></Field>
          <Field label="Question" required full><textarea className="input min-h-[4rem]" value={text} onChange={e => setText(e.target.value)} required minLength={3} /></Field>
        </FormGrid>
        <fieldset className="space-y-2">
          <legend className="label">Answers <span className="font-normal text-slate-500">(tick the right {kind === 'multiple' ? 'ones' : 'one'})</span></legend>
          {shown.map((o, i) => (
            <div key={i} className="flex items-center gap-2">
              <input type={kind === 'multiple' ? 'checkbox' : 'radio'} name="correct" className="h-4 w-4 shrink-0" checked={correct.includes(i)}
                onChange={() => pick(i)} aria-label={`Answer ${i + 1} is right`} />
              {kind === 'true_false' ? <span className="text-sm">{o}</span> : (
                <input className="input" value={o} placeholder={`Answer ${i + 1}`} aria-label={`Answer ${i + 1}`}
                  onChange={e => setOptions(list => list.map((x, j) => (j === i ? e.target.value : x)))} />
              )}
            </div>
          ))}
          {kind !== 'true_false' && options.length < 8 && (
            <button type="button" className="btn-ghost" onClick={() => setOptions(list => [...list, ''])}><Plus className="h-4 w-4" aria-hidden="true" />Another answer</button>
          )}
        </fieldset>
        <Field label="Explanation" hint="Shown after sending, when answers are shown.">
          <textarea className="input min-h-[3rem]" value={explanation} onChange={e => setExplanation(e.target.value)} />
        </Field>
        <FormActions saving={saving} onCancel={onClose} />
      </form>
    </Modal>
  )
}

// ─────────────────────────────────────────────────────────────── staff

const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`

export function QuizRunner({ enrolmentId, quiz, onClose, onFinished }) {
  const [run, setRun] = useState(null)
  const [answers, setAnswers] = useState({})
  const [left, setLeft] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const sent = useRef(false)

  useEffect(() => {
    let live = true
    attempt(() => startAttempt(enrolmentId, quiz.assessment_id), setError, 'Could not start the quiz').then(r => {
      if (live && r) { setRun(r.data); setLeft(r.data.seconds_left) }
    })
    return () => { live = false }
  }, [enrolmentId, quiz.assessment_id])

  const send = useCallback(async () => {
    if (!run || sent.current) return
    sent.current = true
    setSending(true)
    const r = await attempt(() => submitAttempt(run.attempt_id, answers), setError, 'Could not send the answers')
    setSending(false)
    if (r) { setResult(r.data); onFinished() } else sent.current = false
  }, [run, answers, onFinished])

  // The countdown; at zero the answers go automatically.
  useEffect(() => {
    if (left === null || result) return undefined
    const t = setTimeout(() => { if (left <= 1) send(); else setLeft(left - 1) }, 1000)
    return () => clearTimeout(t)
  }, [left, result, send])

  const choose = (q, i) => setAnswers(a => {
    const now = a[q.question_id] || []
    return { ...a, [q.question_id]: q.kind === 'multiple' ? (now.includes(i) ? now.filter(x => x !== i) : [...now, i]) : [i] }
  })
  const unanswered = run ? run.questions.filter(q => !(answers[q.question_id] || []).length).length : 0

  return (
    <Modal open onClose={onClose} title={quiz.title} size="lg">
      <div className="space-y-4">
        <FormError error={error} />
        {result ? <Result result={result} onClose={onClose} /> : run && (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!unanswered || window.confirm(`${unanswered} question${unanswered === 1 ? ' is' : 's are'} not answered. Send anyway?`)) send() }}>
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-600">
              <span>Attempt {run.number} · pass mark {run.pass_mark}%</span>
              {left !== null && (
                <span className={`inline-flex items-center gap-1 font-semibold ${left < 60 ? 'text-red-600' : 'text-slate-900'}`} role="timer" aria-live="off">
                  <Clock className="h-4 w-4" aria-hidden="true" />{clock(Math.max(0, left))} left
                </span>
              )}
            </div>
            {run.instructions && <p className="whitespace-pre-line text-sm text-slate-700">{run.instructions}</p>}
            <ol className="space-y-4">
              {run.questions.map((q, n) => (
                <li key={q.question_id}>
                  <fieldset>
                    <legend className="text-sm font-medium text-slate-900">{n + 1}. {q.text}{q.kind === 'multiple' && <span className="font-normal text-slate-500"> (choose all that apply)</span>}</legend>
                    <div className="mt-1 space-y-1">
                      {q.options.map(o => (
                        <label key={o.index} className="flex min-h-[2.75rem] cursor-pointer items-center gap-2 rounded-lg px-2 text-sm hover:bg-slate-50">
                          <input type={q.kind === 'multiple' ? 'checkbox' : 'radio'} name={q.question_id} className="h-4 w-4"
                            checked={(answers[q.question_id] || []).includes(o.index)} onChange={() => choose(q, o.index)} />{o.text}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                </li>
              ))}
            </ol>
            <FormActions saving={sending} label="Send answers" savingLabel="Sending…" onCancel={onClose} />
          </form>
        )}
      </div>
    </Modal>
  )
}

function Result({ result, onClose }) {
  return (
    <div className="space-y-4">
      <div className={`rounded-lg p-4 ${result.passed ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'}`} role="status">
        <p className="text-lg font-bold">{result.passed ? 'Passed' : 'Not passed'}: {result.percent}%</p>
        <p className="text-sm">
          {result.score} of {result.total} marks. Pass mark {result.pass_mark}%.
          {result.late && ' The answers came after the time limit, so this attempt cannot pass.'}
          {!result.passed && result.attempts_left !== null && ` ${result.attempts_left} attempt${result.attempts_left === 1 ? '' : 's'} left.`}
        </p>
      </div>
      {result.review && (
        <ol className="space-y-3">
          {result.review.map((q, n) => (
            <li key={q.question_id} className="text-sm">
              <p className="flex items-start gap-1 font-medium text-slate-900">
                {q.right ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-green-600" aria-label="Right" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" aria-label="Wrong" />}
                {n + 1}. {q.text}
              </p>
              <ul className="ml-5 mt-1 space-y-0.5">
                {q.options.map((o, i) => (
                  <li key={i} className={q.correct.includes(i) ? 'font-medium text-green-700' : q.chosen.includes(i) ? 'text-red-700 line-through' : 'text-slate-500'}>
                    {o}{q.chosen.includes(i) ? ' (your answer)' : ''}
                  </li>
                ))}
              </ul>
              {q.explanation && <p className="ml-5 mt-1 text-slate-600">{q.explanation}</p>}
            </li>
          ))}
        </ol>
      )}
      <div className="flex justify-end"><button type="button" className="btn-primary" onClick={onClose}>Back to the course</button></div>
    </div>
  )
}
