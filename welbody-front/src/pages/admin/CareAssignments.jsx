import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus, ClipboardList } from 'lucide-react'
import { createCareAssignment, listCareAssignments, setAssignmentStatus } from '../../api/assignments'
import AssignmentForm from '../../components/AssignmentForm'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { useAuth } from '../../contexts/AuthContext'
import { fmtDate } from '../../utils/dates'
import { errorMessage } from '../../utils/files'

const STATUSES = ['active', 'completed', 'cancelled', 'all']

export default function CareAssignments() {
  const { can, hasRole } = useAuth()
  const navigate = useNavigate()
  const [status, setStatus] = useState('active')
  const [role, setRole] = useState('')
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    listCareAssignments({ status: status === 'all' ? undefined : status, staff_role: role || undefined, limit: 200 })
      .then(r => { setItems(r.data.assignments || []); setTotal(r.data.total || 0) })
      .finally(() => setLoading(false))
  }, [status, role])
  useEffect(() => { load() }, [load])

  const save = async (data) => {
    setSaving(true); setFormError('')
    try { await createCareAssignment(data); setModal(false); load() }
    catch (e) { setFormError(errorMessage(e, 'Could not assign')) }
    finally { setSaving(false) }
  }

  const change = async (id, next) => {
    if (next === 'cancelled' && !confirm('Cancel this assignment?')) return
    try { await setAssignmentStatus(id, next); load() } catch (e) { alert(errorMessage(e, 'Update failed')) }
  }

  const canOpenPatient = hasRole('DOCTOR', 'ATTENDING_DOCTOR')

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="flex gap-2 flex-wrap flex-1">
          {STATUSES.map(s => (
            <button key={s} onClick={() => setStatus(s)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize ${status === s ? 'bg-primary-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'}`}>{s}</button>
          ))}
          <select className="input w-auto text-xs py-1.5" value={role} onChange={e => setRole(e.target.value)}>
            <option value="">Nurses and surgeons</option><option value="nurse">Nurses</option><option value="surgeon">Surgeons</option>
          </select>
        </div>
        {can('assignment.create') && (
          <button onClick={() => { setFormError(''); setModal(true) }} className="btn-primary shrink-0"><Plus className="h-4 w-4" /> New assignment</button>
        )}
      </div>

      {loading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 text-xs text-slate-500">{total} assignment{total !== 1 ? 's' : ''}</div>
          {items.length === 0 ? <EmptyState title="No assignments" description="Assign a nurse or surgeon to a patient to get started." /> : (
            <div className="divide-y divide-slate-100">
              {items.map(a => (
                <div key={a.assignment_id} className="px-5 py-3 flex flex-col md:flex-row md:items-center gap-3">
                  <div className="flex items-center gap-3 flex-1 min-w-0">
                    <div className="p-2 bg-teal-50 rounded-lg shrink-0"><ClipboardList className="h-4 w-4 text-teal-600" /></div>
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-900">
                        {a.staff_name} <span className="text-xs text-slate-400 capitalize">({a.staff_role})</span>
                        <span className="text-slate-400 font-normal"> → </span>
                        {canOpenPatient
                          ? <button onClick={() => navigate(`/patients/${a.patient_id}`)} className="text-primary-600 hover:underline">{a.patient_name}</button>
                          : a.patient_name}
                        <span className="text-xs text-slate-400 font-mono ml-1">{a.patient_id}</span>
                      </p>
                      <p className="text-xs text-slate-500 truncate">{a.task_description || 'No task description'}</p>
                      <p className="text-xs text-slate-400">By {a.assigning_doctor} · {fmtDate(a.assigned_date)}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Badge status={a.status} />
                    {can('assignment.create') && a.status === 'active' && (
                      <>
                        <button onClick={() => change(a.assignment_id, 'completed')} className="text-xs py-1.5 px-2.5 rounded-lg font-medium text-primary-600 bg-primary-50 hover:bg-primary-100">Complete</button>
                        <button onClick={() => change(a.assignment_id, 'cancelled')} className="text-xs py-1.5 px-2.5 rounded-lg font-medium text-red-600 bg-red-50 hover:bg-red-100">Cancel</button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <Modal open={modal} onClose={() => setModal(false)} title="Assign Nurse or Surgeon" size="lg">
        <AssignmentForm onSave={save} onCancel={() => setModal(false)} saving={saving} error={formError} />
      </Modal>
    </div>
  )
}
