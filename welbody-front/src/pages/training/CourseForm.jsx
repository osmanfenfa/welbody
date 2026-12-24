// Course details: title, who it is for, deadline and how long the record stays valid.
import { useState } from 'react'
import Modal from '../../components/Modal'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { attempt } from '../../utils/useApi'

const ROLES = [
  ['DOCTOR', 'Doctors'], ['ATTENDING_DOCTOR', 'Attending doctors'], ['NURSE', 'Nurses'], ['SURGEON', 'Surgeons'],
  ['TRIAGE', 'Triage officers'], ['LAB_TECHNICIAN', 'Lab technicians'], ['PHARMACIST', 'Pharmacists'],
]

export default function CourseForm({ initial = {}, title, save, onClose, onSaved }) {
  const [form, setForm] = useState({
    title: initial.title || '', description: initial.description || '', audience: initial.audience || [],
    mandatory: initial.mandatory ?? false, due_days: initial.due_days ?? '', validity_months: initial.validity_months ?? '',
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const toggleRole = (r) => set('audience', form.audience.includes(r) ? form.audience.filter(x => x !== r) : [...form.audience, r])

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    const body = { ...form, due_days: form.due_days ? Number(form.due_days) : null,
      validity_months: form.validity_months ? Number(form.validity_months) : null }
    const r = await attempt(() => save(body), setError, 'Could not save the course')
    setSaving(false)
    if (r) onSaved(r.data)
  }

  return (
    <Modal open onClose={onClose} title={title} size="lg">
      <form className="space-y-4" onSubmit={submit}>
        <FormError error={error} />
        <FormGrid>
          <Field label="Course title" required full>
            <input className="input" value={form.title} onChange={e => set('title', e.target.value)} required minLength={3}
              placeholder="e.g. Infection prevention and control" />
          </Field>
          <Field label="What staff will learn" full>
            <textarea className="input min-h-[5rem]" value={form.description} onChange={e => set('description', e.target.value)} />
          </Field>
        </FormGrid>
        <fieldset>
          <legend className="label">Give it to every</legend>
          <div className="grid grid-cols-2 gap-1 sm:grid-cols-3">
            {ROLES.map(([r, name]) => (
              <label key={r} className="flex min-h-[2.75rem] cursor-pointer items-center gap-2 rounded-lg px-2 text-sm hover:bg-slate-50">
                <input type="checkbox" className="h-4 w-4" checked={form.audience.includes(r)} onChange={() => toggleRole(r)} />{name}
              </label>
            ))}
          </div>
          <p className="mt-1 text-xs text-slate-400">People who join later in these roles get it too. You can also give it to named people after publishing.</p>
        </fieldset>
        <FormGrid cols={3}>
          <Field label="Days to finish" hint="Counted from when it is given. Empty: no deadline.">
            <input type="number" min={1} max={365} className="input" value={form.due_days} onChange={e => set('due_days', e.target.value)} />
          </Field>
          <Field label="Valid for (months)" hint="Then it shows as expired and needs a refresher.">
            <input type="number" min={1} max={120} className="input" value={form.validity_months} onChange={e => set('validity_months', e.target.value)} />
          </Field>
          <div className="flex items-end pb-2">
            <label className="flex min-h-[2.75rem] cursor-pointer items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4" checked={form.mandatory} onChange={e => set('mandatory', e.target.checked)} />Required
            </label>
          </div>
        </FormGrid>
        <FormActions saving={saving} onCancel={onClose} />
      </form>
    </Modal>
  )
}
