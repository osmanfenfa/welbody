import { useState, useEffect, useCallback } from 'react'
import { Plus, Edit, Trash2, Building2 } from 'lucide-react'
import { listDepartments, createDepartment, updateDepartment, deleteDepartment } from '../../api/departments'
import Modal from '../../components/Modal'
import Badge from '../../components/Badge'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { errorMessage } from '../../utils/files'

function DeptForm({ initial, onSave, onCancel, loading, error }) {
  const [f, setF] = useState(() => ({ name: '', code: '', description: '', location: '', phone: '',
    ...Object.fromEntries(Object.entries(initial || {}).map(([k, v]) => [k, v ?? ''])) }))
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <FormError error={error} />
      <FormGrid>
        <Field label="Name" required><input className="input" value={f.name} onChange={set('name')} required autoFocus /></Field>
        <Field label="Code" required><input className="input" value={f.code} onChange={set('code')} required placeholder="CARD" disabled={!!initial} /></Field>
        <Field label="Location"><input className="input" value={f.location} onChange={set('location')} /></Field>
        <Field label="Phone"><input className="input" type="tel" value={f.phone} onChange={set('phone')} /></Field>
        <Field label="Description" full><input className="input" value={f.description} onChange={set('description')} /></Field>
      </FormGrid>
      <FormActions saving={loading} onCancel={onCancel} />
    </form>
  )
}

export default function AdminDepartments() {
  const [departments, setDepartments] = useState([])
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    listDepartments({ active_only: false }).then(r => setDepartments(r.data.departments)).finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const openModal = (m) => { setError(''); setModal(m) }

  const handleSave = async (data) => {
    setSaving(true); setError('')
    try {
      if (modal.mode === 'create') await createDepartment(data)
      else await updateDepartment(modal.dept.department_id, data)
      setModal(null); load()
    } catch (e) {
      setError(errorMessage(e, 'Could not save'))
    } finally { setSaving(false) }
  }

  const handleDelete = async (id) => {
    if (!confirm('Deactivate this department?')) return
    await deleteDepartment(id); load()
  }

  return (
    <div>
      <div className="flex justify-end mb-6">
        <button onClick={() => openModal({ mode: 'create' })} className="btn-primary">
          <Plus className="h-4 w-4" /> Add Department
        </button>
      </div>

      {loading ? <PageLoader /> : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {departments.length === 0 && <EmptyState title="No departments yet" />}
          {departments.map(d => (
            <div key={d.department_id} className="card p-5">
              <div className="flex items-start justify-between mb-3">
                <div className="p-2.5 bg-primary-50 rounded-xl">
                  <Building2 className="h-5 w-5 text-primary-600" />
                </div>
                <div className="flex gap-1">
                  <button onClick={() => openModal({ mode: 'edit', dept: d })} className="btn-ghost p-1.5 rounded-lg"><Edit className="h-4 w-4" /></button>
                  <button onClick={() => handleDelete(d.department_id)} className="btn-ghost p-1.5 rounded-lg text-red-500 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button>
                </div>
              </div>
              <h3 className="font-semibold text-slate-900">{d.name}</h3>
              <p className="text-xs text-slate-500 font-mono mt-0.5">{d.code}</p>
              {d.location && <p className="text-xs text-slate-400 mt-1">{d.location}</p>}
              <div className="mt-3">
                <Badge label={d.is_active ? 'Active' : 'Inactive'} color={d.is_active ? 'green' : 'gray'} />
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={!!modal} onClose={() => setModal(null)} title={modal?.mode === 'create' ? 'New department' : 'Edit department'}>
        {modal && <DeptForm initial={modal.dept} onSave={handleSave} onCancel={() => setModal(null)} loading={saving} error={error} />}
      </Modal>
    </div>
  )
}
