import { useEffect, useState } from 'react'
import { listStaff } from '../api/directory'
import PatientPicker from './PatientPicker'
import { Field, FormActions, FormError, FormGrid, Segmented } from './form'

// Assign a nurse or surgeon to a patient. Pass patientId to fix the patient (patient page);
// leave it out to pick one (admin assignments page).
export default function AssignmentForm({ patientId, onSave, onCancel, saving, error }) {
  const [role, setRole] = useState('NURSE')
  const [staff, setStaff] = useState([])
  const [f, setF] = useState({ patient_id: patientId || '', staff_id: '', task_description: '', care_instructions: '', special_notes: '', start_date: '', end_date: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))

  useEffect(() => {
    listStaff({ role }).then(r => setStaff(r.data.staff || [])).catch(() => setStaff([]))
  }, [role])
  const pickRole = (r) => { setRole(r); setStaff([]); setF(p => ({ ...p, staff_id: '' })) }

  const submit = (e) => {
    e.preventDefault()
    const toIso = (v) => (v ? new Date(v).toISOString() : null)
    onSave({ ...f, start_date: toIso(f.start_date), end_date: toIso(f.end_date) })
  }
  const who = role === 'NURSE' ? 'nurse' : 'surgeon'

  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError error={error} />
      <FormGrid>
        {!patientId && (
          <Field label="Patient" required full><PatientPicker value={f.patient_id} onChange={v => setF(p => ({ ...p, patient_id: v }))} /></Field>
        )}
        <Field label="Role">
          <Segmented options={[{ value: 'NURSE', label: 'Nurse' }, { value: 'SURGEON', label: 'Surgeon' }]} value={role} onChange={pickRole} size="sm" />
        </Field>
        <Field label={who === 'nurse' ? 'Nurse' : 'Surgeon'} required>
          <select className="input" value={f.staff_id} onChange={set('staff_id')} required>
            <option value="">{staff.length ? `Select ${who}` : `No ${who}s yet`}</option>
            {staff.map(s => <option key={s.user_id} value={s.user_id}>{s.name}{s.department_name ? ` · ${s.department_name}` : ''}</option>)}
          </select>
        </Field>
        <Field label="Task" full><input className="input" value={f.task_description} onChange={set('task_description')} placeholder={who === 'nurse' ? 'Vitals every 4 hours' : 'Appendectomy'} /></Field>
        <Field label="Start"><input className="input" type="datetime-local" value={f.start_date} onChange={set('start_date')} /></Field>
        <Field label="End"><input className="input" type="datetime-local" value={f.end_date} onChange={set('end_date')} /></Field>
        <Field label="Instructions"><textarea className="input" rows={2} value={f.care_instructions} onChange={set('care_instructions')} /></Field>
        <Field label="Notes"><textarea className="input" rows={2} value={f.special_notes} onChange={set('special_notes')} /></Field>
      </FormGrid>
      <FormActions saving={saving} onCancel={onCancel} label="Assign" savingLabel="Assigning…" />
    </form>
  )
}
