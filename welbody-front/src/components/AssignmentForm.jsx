import { useEffect, useState } from 'react'
import { listStaff } from '../api/directory'
import PatientPicker from './PatientPicker'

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

  return (
    <form onSubmit={submit} className="space-y-4">
      {error && <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}
      {!patientId && (
        <div><label className="label">Patient *</label><PatientPicker value={f.patient_id} onChange={v => setF(p => ({ ...p, patient_id: v }))} /></div>
      )}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label className="label">Assign a</label>
          <div className="flex gap-2">
            {['NURSE', 'SURGEON'].map(r => (
              <button type="button" key={r} onClick={() => pickRole(r)}
                className={`flex-1 px-3 py-2 rounded-lg text-sm font-medium border transition-colors ${role === r ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'}`}>
                {r === 'NURSE' ? 'Nurse' : 'Surgeon'}
              </button>
            ))}
          </div>
        </div>
        <div>
          <label className="label">{role === 'NURSE' ? 'Nurse' : 'Surgeon'} *</label>
          <select className="input" value={f.staff_id} onChange={set('staff_id')} required>
            <option value="">{staff.length ? `Select ${role.toLowerCase()}` : `No active ${role.toLowerCase()}s — add one in Staff Users`}</option>
            {staff.map(s => <option key={s.user_id} value={s.user_id}>{s.name}{s.department_name ? ` · ${s.department_name}` : ''}</option>)}
          </select>
        </div>
      </div>
      <div><label className="label">Task</label><input className="input" value={f.task_description} onChange={set('task_description')} placeholder={role === 'NURSE' ? 'e.g. Monitor vitals every 4 hours' : 'e.g. Appendectomy'} /></div>
      <div><label className="label">Care instructions</label><textarea className="input" rows={2} value={f.care_instructions} onChange={set('care_instructions')} /></div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div><label className="label">Start</label><input className="input" type="datetime-local" value={f.start_date} onChange={set('start_date')} /></div>
        <div><label className="label">End</label><input className="input" type="datetime-local" value={f.end_date} onChange={set('end_date')} /></div>
      </div>
      <div><label className="label">Notes</label><textarea className="input" rows={2} value={f.special_notes} onChange={set('special_notes')} /></div>
      <div className="flex gap-3 pt-2">
        <button type="submit" disabled={saving} className="btn-primary">{saving ? 'Assigning…' : 'Assign'}</button>
        <button type="button" onClick={onCancel} className="btn-secondary">Cancel</button>
      </div>
    </form>
  )
}
