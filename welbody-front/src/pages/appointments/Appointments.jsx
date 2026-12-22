import { useState, useEffect, useCallback } from 'react'
import { Plus, Calendar, Clock, User } from 'lucide-react'
import { listAppointments, createAppointment, updateStatus } from '../../api/appointments'
import { listStaff } from '../../api/directory'
import PatientPicker from '../../components/PatientPicker'
import { fmtDate, fmtTime } from '../../utils/dates'
import { errorMessage } from '../../utils/files'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { useAuth } from '../../contexts/AuthContext'

const STATUS_ACTIONS = {
  scheduled:   ['confirmed', 'cancelled'],
  confirmed:   ['in_progress', 'cancelled', 'no_show'],
  in_progress: ['completed'],
}

const APPT_TYPES = ['consultation','follow_up','procedure','emergency','lab','imaging']

function localInputValue(date) {
  const d = new Date(date.getTime() - date.getTimezoneOffset() * 60000)
  return d.toISOString().slice(0, 16)
}

function AppointmentForm({ onSave, onCancel, saving, error }) {
  const { user } = useAuth()
  const [doctors, setDoctors] = useState([])
  const [minDate] = useState(() => localInputValue(new Date(Date.now() + 60000)))
  const [f, setF] = useState({ patient_id:'', doctor_id:'', appointment_type:'consultation', scheduled_date:'', duration_minutes:30, reason:'' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))

  useEffect(() => {
    listStaff({ role: 'DOCTOR,ATTENDING_DOCTOR' }).then(r => {
      const list = r.data.staff || []
      setDoctors(list)
      // A doctor booking usually books with themselves.
      if (list.some(d => d.user_id === user?.user_id)) setF(p => ({ ...p, doctor_id: user.user_id }))
    })
  }, [user])

  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      {error && <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}
      <div>
        <label className="label">Patient *</label>
        <PatientPicker value={f.patient_id} onChange={v => setF(p => ({ ...p, patient_id: v }))} />
      </div>
      <div>
        <label className="label">Doctor *</label>
        <select className="input" value={f.doctor_id} onChange={set('doctor_id')} required>
          <option value="">{doctors.length ? 'Select doctor' : 'No active doctors — the admin must add one'}</option>
          {doctors.map(d => <option key={d.user_id} value={d.user_id}>{d.name}{d.department_name ? ` · ${d.department_name}` : ''}</option>)}
        </select>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="label">Type</label>
          <select className="input" value={f.appointment_type} onChange={set('appointment_type')}>
            {APPT_TYPES.map(t => <option key={t} value={t}>{t.replace('_',' ')}</option>)}
          </select>
        </div>
        <div>
          <label className="label">Duration (min)</label>
          <input className="input" type="number" min="5" max="480" value={f.duration_minutes} onChange={set('duration_minutes')} />
        </div>
      </div>
      <div>
        <label className="label">Date & Time *</label>
        <input className="input" type="datetime-local" value={f.scheduled_date} onChange={set('scheduled_date')} required min={minDate} />
      </div>
      <div>
        <label className="label">Reason</label>
        <textarea className="input" rows={2} value={f.reason} onChange={set('reason')} placeholder="Reason for appointment…" />
      </div>
      <div className="flex gap-3 pt-2">
        <button type="submit" disabled={saving} className="btn-primary">{saving?'Booking…':'Book Appointment'}</button>
        <button type="button" onClick={onCancel} className="btn-secondary">Cancel</button>
      </div>
    </form>
  )
}

export default function Appointments() {
  const [appointments, setAppointments] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  const [saving, setSaving] = useState(false)
  const [filter, setFilter] = useState('all')
  const [formError, setFormError] = useState('')
  const { can } = useAuth()

  const canBook = can('appointment.manage')

  const load = useCallback(() => {
    setLoading(true)
    const params = filter !== 'all' ? { status: filter } : {}
    listAppointments({ ...params, limit: 100 })
      .then(r => { setAppointments(r.data.appointments || []); setTotal(r.data.total || 0) })
      .finally(() => setLoading(false))
  }, [filter])

  useEffect(() => { load() }, [load])

  const handleCreate = async (data) => {
    setSaving(true); setFormError('')
    try {
      await createAppointment({ ...data, scheduled_date: new Date(data.scheduled_date).toISOString(), duration_minutes: parseInt(data.duration_minutes) })
      setModal(false); load()
    } catch(e) { setFormError(errorMessage(e, 'Booking failed')) }
    finally { setSaving(false) }
  }

  const handleStatus = async (id, newStatus) => {
    const cancellation_reason = newStatus === 'cancelled' ? prompt('Reason for cancellation:') : undefined
    if (newStatus === 'cancelled' && !cancellation_reason) return
    try { await updateStatus(id, { status: newStatus, cancellation_reason }); load() }
    catch (e) { alert(errorMessage(e, 'Update failed')) }
  }

  const FILTERS = ['all','scheduled','confirmed','in_progress','completed','cancelled']

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="flex gap-2 flex-wrap flex-1">
          {FILTERS.map(f => (
            <button key={f} onClick={() => setFilter(f)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors capitalize ${filter === f ? 'bg-primary-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'}`}>
              {f}
            </button>
          ))}
        </div>
        {canBook && (
          <button onClick={() => { setFormError(''); setModal(true) }} className="btn-primary shrink-0">
            <Plus className="h-4 w-4" /> Book Appointment
          </button>
        )}
      </div>

      {loading ? <PageLoader /> : appointments.length === 0 ? (
        <div className="card"><EmptyState title="No appointments" description={filter !== 'all' ? `No ${filter} appointments` : 'No appointments booked yet'} /></div>
      ) : (
        <div className="card overflow-hidden divide-y divide-slate-100">
          {appointments.map(a => (
            <div key={a.appointment_id} className="px-5 py-4 flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-4">
              <div className="flex items-center gap-3 min-w-0 flex-1">
                <div className="p-2.5 bg-blue-50 rounded-xl shrink-0">
                  <Calendar className="h-5 w-5 text-blue-600" />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-medium text-slate-900 text-sm">{a.patient_name || a.patient_id}</p>
                    <span className="text-xs text-slate-400 font-mono">{a.patient_id}</span>
                    <Badge status={a.appointment_type} label={a.appointment_type?.replace('_',' ')} color="blue" />
                  </div>
                  <div className="flex items-center gap-3 mt-0.5 text-xs text-slate-500">
                    <span className="flex items-center gap-1"><Calendar className="h-3 w-3" />{fmtDate(a.scheduled_date)}</span>
                    <span className="flex items-center gap-1"><Clock className="h-3 w-3" />{fmtTime(a.scheduled_date)} · {a.duration_minutes} min</span>
                    {a.doctor_id && <span className="flex items-center gap-1"><User className="h-3 w-3" />{a.doctor_name || a.doctor_id}</span>}
                  </div>
                  {a.reason && <p className="text-xs text-slate-400 mt-0.5 truncate">{a.reason}</p>}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0 flex-wrap justify-end">
                <Badge status={a.status} />
                {canBook && STATUS_ACTIONS[a.status]?.map(next => (
                  <button key={next} onClick={() => handleStatus(a.appointment_id, next)}
                    className={`text-xs py-1.5 px-2.5 rounded-lg font-medium capitalize transition-colors ${next === 'cancelled' || next === 'no_show' ? 'text-red-600 bg-red-50 hover:bg-red-100' : 'text-primary-600 bg-primary-50 hover:bg-primary-100'}`}>
                    {next.replace('_',' ')}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={modal} onClose={() => setModal(false)} title="Book Appointment" size="lg">
        <AppointmentForm onSave={handleCreate} onCancel={() => setModal(false)} saving={saving} error={formError} />
      </Modal>
    </div>
  )
}
