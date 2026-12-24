// Course details, who gets it, its timeline, and the rules for working through and completing it.
import { useState } from 'react'
import Modal from '../../components/Modal'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { attempt, useApi } from '../../utils/useApi'
import { trainingOptions } from '../../api/training'
import { ROLE_NAMES } from './labels'

const blank = (v) => (v === null || v === undefined ? '' : v)
const num = (v) => (v === '' || v === null ? null : Number(v))

function Check({ label, hint, checked, onChange }) {
  return (
    <label className="flex min-h-[2.75rem] cursor-pointer items-start gap-2 rounded-lg px-1 py-2 text-sm hover:bg-slate-50">
      <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0" checked={checked} onChange={e => onChange(e.target.checked)} />
      <span>{label}{hint && <span className="block text-xs text-slate-500">{hint}</span>}</span>
    </label>
  )
}

function Section({ title, children }) {
  return (
    <fieldset className="space-y-3 border-t border-slate-100 pt-4 first:border-0 first:pt-0">
      <legend className="text-sm font-semibold text-slate-900">{title}</legend>
      {children}
    </fieldset>
  )
}

export default function CourseForm({ initial = {}, title, save, onClose, onSaved }) {
  const { data: opts } = useApi(trainingOptions, 'training-options')
  const [form, setForm] = useState(() => ({
    title: initial.title || '', code: blank(initial.code), category: blank(initial.category), level: blank(initial.level),
    course_type: blank(initial.course_type), description: blank(initial.description), objectives: blank(initial.objectives),
    outcomes: blank(initial.outcomes), tags: (initial.tags || []).join(', '), duration_hours: blank(initial.duration_hours),
    all_staff: initial.all_staff ?? false, audience: initial.audience || [], departments: initial.departments || [],
    mandatory: initial.mandatory ?? false, starts_on: blank(initial.starts_on), ends_on: blank(initial.ends_on),
    due_days: blank(initial.due_days), enrol_by: blank(initial.enrol_by), grace_days: initial.grace_days ?? 0,
    prerequisites: initial.prerequisites || [], strict_order: initial.strict_order ?? true,
    completion_percent: initial.completion_percent ?? 100, require_all_modules: initial.require_all_modules ?? true,
    require_assessments: initial.require_assessments ?? true, require_practical: initial.require_practical ?? false,
    practical_notes: blank(initial.practical_notes), require_approval: initial.require_approval ?? false,
    certificate: initial.certificate ?? true, validity_months: blank(initial.validity_months),
    signatory_name: blank(initial.signatory_name), signatory_title: blank(initial.signatory_title),
  }))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const bind = (k) => ({ value: form[k], onChange: e => set(k, e.target.value) })
  const toggle = (k, v) => set(k, form[k].includes(v) ? form[k].filter(x => x !== v) : [...form[k], v])
  const others = (opts?.courses || []).filter(c => c.course_id !== initial.course_id)

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    const body = {
      ...form, duration_hours: num(form.duration_hours), due_days: num(form.due_days), grace_days: Number(form.grace_days) || 0,
      completion_percent: Number(form.completion_percent) || 100, validity_months: num(form.validity_months),
      tags: form.tags.split(',').map(t => t.trim()).filter(Boolean),
      starts_on: form.starts_on || null, ends_on: form.ends_on || null, enrol_by: form.enrol_by || null,
      category: form.category || null, level: form.level || null, course_type: form.course_type || null,
    }
    const r = await attempt(() => save(body), setError, 'Could not save the course')
    setSaving(false)
    if (r) onSaved(r.data)
  }

  return (
    <Modal open onClose={onClose} title={title} size="lg">
      <form className="space-y-5" onSubmit={submit}>
        <FormError error={error} />

        <Section title="About the course">
          <FormGrid>
            <Field label="Course title" required full>
              <input className="input" {...bind('title')} required minLength={3} placeholder="e.g. Infection prevention and control" />
            </Field>
            <Field label="Course code" hint="Starts each certificate number, e.g. IPC.">
              <input className="input uppercase" {...bind('code')} maxLength={30} />
            </Field>
            <Field label="Category">
              <select className="input" {...bind('category')}>
                <option value="">—</option>{(opts?.categories || []).map(c => <option key={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Level">
              <select className="input" {...bind('level')}>
                <option value="">—</option>{(opts?.levels || []).map(c => <option key={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Type">
              <select className="input" {...bind('course_type')}>
                <option value="">—</option>{(opts?.course_types || []).map(c => <option key={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Description" full>
              <textarea className="input min-h-[4rem]" {...bind('description')} />
            </Field>
            <Field label="Objectives" full hint="What the course sets out to teach.">
              <textarea className="input min-h-[3rem]" {...bind('objectives')} />
            </Field>
            <Field label="Learning outcomes" full hint="What staff will be able to do afterwards.">
              <textarea className="input min-h-[3rem]" {...bind('outcomes')} />
            </Field>
            <Field label="Hours of learning"><input type="number" min={1} max={1000} className="input" {...bind('duration_hours')} /></Field>
            <Field label="Tags" hint="Separated by commas."><input className="input" {...bind('tags')} /></Field>
          </FormGrid>
        </Section>

        <Section title="Who gets it">
          <Check label="All staff" checked={form.all_staff} onChange={v => set('all_staff', v)} />
          {!form.all_staff && (
            <>
              <p className="text-xs text-slate-500">Everyone in these roles or departments, including people who join later. You can also give it to named people after publishing.</p>
              <div className="grid grid-cols-2 gap-1 sm:grid-cols-3">
                {Object.entries(ROLE_NAMES).map(([r, name]) => (
                  <label key={r} className="flex min-h-[2.75rem] cursor-pointer items-center gap-2 rounded-lg px-2 text-sm hover:bg-slate-50">
                    <input type="checkbox" className="h-4 w-4" checked={form.audience.includes(r)} onChange={() => toggle('audience', r)} />{name}
                  </label>
                ))}
              </div>
              {(opts?.departments || []).length > 0 && (
                <div className="grid grid-cols-2 gap-1 sm:grid-cols-3">
                  {opts.departments.map(d => (
                    <label key={d.department_id} className="flex min-h-[2.75rem] cursor-pointer items-center gap-2 rounded-lg px-2 text-sm hover:bg-slate-50">
                      <input type="checkbox" className="h-4 w-4" checked={form.departments.includes(d.department_id)} onChange={() => toggle('departments', d.department_id)} />{d.name}
                    </label>
                  ))}
                </div>
              )}
            </>
          )}
          <Check label="Required" hint="Shown as required training, with reminders until it is done." checked={form.mandatory} onChange={v => set('mandatory', v)} />
        </Section>

        <Section title="Timeline">
          <FormGrid cols={3}>
            <Field label="Starts on" hint="Cannot be opened before."><input type="date" className="input" {...bind('starts_on')} /></Field>
            <Field label="Ends on" hint="The latest deadline."><input type="date" className="input" {...bind('ends_on')} /></Field>
            <Field label="Enrol by" hint="Nobody is added after."><input type="date" className="input" {...bind('enrol_by')} /></Field>
            <Field label="Days to finish" hint="From when it is given. Empty: no deadline.">
              <input type="number" min={1} max={365} className="input" {...bind('due_days')} />
            </Field>
            <Field label="Grace days" hint="Before it counts as overdue.">
              <input type="number" min={0} max={90} className="input" {...bind('grace_days')} />
            </Field>
          </FormGrid>
          {others.length > 0 && (
            <div>
              <p className="label">Must be completed first</p>
              <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                {others.map(c => (
                  <label key={c.course_id} className="flex min-h-[2.75rem] cursor-pointer items-center gap-2 rounded-lg px-2 text-sm hover:bg-slate-50">
                    <input type="checkbox" className="h-4 w-4" checked={form.prerequisites.includes(c.course_id)} onChange={() => toggle('prerequisites', c.course_id)} />{c.title}
                  </label>
                ))}
              </div>
            </div>
          )}
        </Section>

        <Section title="Progression and completion rules">
          <Check label="Parts in order" hint="Inside each module, a part opens when the required parts before it are done."
            checked={form.strict_order} onChange={v => set('strict_order', v)} />
          <FormGrid>
            <Field label="Share of required parts to finish (%)">
              <input type="number" min={1} max={100} className="input" {...bind('completion_percent')} required />
            </Field>
          </FormGrid>
          <Check label="Every required module must be finished" checked={form.require_all_modules} onChange={v => set('require_all_modules', v)} />
          <Check label="Every required quiz and the final assessment must be passed" checked={form.require_assessments} onChange={v => set('require_assessments', v)} />
          <Check label="Practical skills must be signed off by a supervisor" checked={form.require_practical} onChange={v => set('require_practical', v)} />
          {form.require_practical && (
            <Field label="What the supervisor checks">
              <textarea className="input min-h-[3rem]" {...bind('practical_notes')} placeholder="e.g. hand rub technique, donning and doffing PPE" />
            </Field>
          )}
          <Check label="The administrator approves each completion" hint="The certificate is issued after approval."
            checked={form.require_approval} onChange={v => set('require_approval', v)} />
        </Section>

        <Section title="Certificate and record">
          <Check label="Issue a certificate" hint="Numbered, with a QR code anyone can scan to check it." checked={form.certificate} onChange={v => set('certificate', v)} />
          <FormGrid cols={3}>
            <Field label="Valid for (months)" hint="Then it shows as expired and needs a refresher. Empty: no expiry.">
              <input type="number" min={1} max={120} className="input" {...bind('validity_months')} />
            </Field>
            {form.certificate && <Field label="Signed by"><input className="input" {...bind('signatory_name')} placeholder="e.g. Dr A. Kamara" /></Field>}
            {form.certificate && <Field label="Their position"><input className="input" {...bind('signatory_title')} placeholder="e.g. Medical Superintendent" /></Field>}
          </FormGrid>
        </Section>

        <FormActions saving={saving} onCancel={onClose} />
      </form>
    </Modal>
  )
}
