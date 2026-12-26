import { useState, useEffect, useCallback } from 'react'
import { Plus, Edit, Trash2, Building2, Hospital } from 'lucide-react'
import { listDepartments, createDepartment, updateDepartment, deleteDepartment } from '../../api/departments'
import { getHospital, updateHospital } from '../../api/admin'
import Modal from '../../components/Modal'
import Badge from '../../components/Badge'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { errorMessage } from '../../utils/files'
import { Paged } from '../../components/ui'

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

// Name and contact details printed on patient reports, ID cards and certificates.
function HospitalDetails() {
  const [f, setF] = useState(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    getHospital().then(r => setF(Object.fromEntries(Object.entries(r.data).map(([k, v]) => [k, v ?? '']))))
      .catch(e => setError(errorMessage(e, 'Could not load the hospital details')))
  }, [])
  const set = k => e => { setSaved(false); setF(p => ({ ...p, [k]: e.target.value })) }
  const save = async (e) => {
    e.preventDefault()
    setSaving(true); setError(''); setSaved(false)
    try {
      const r = await updateHospital({ name: f.name, address: f.address, phone: f.phone, email: f.email || null })
      setF(Object.fromEntries(Object.entries(r.data).map(([k, v]) => [k, v ?? ''])))
      setSaved(true)
    } catch (err) {
      setError(errorMessage(err, 'Could not save'))
    } finally { setSaving(false) }
  }
  return (
    <section className="card p-5 mb-6" aria-labelledby="hospital-details">
      <div className="flex items-center gap-2 mb-1">
        <Hospital className="h-5 w-5 text-primary-600" aria-hidden="true" />
        <h2 id="hospital-details" className="font-semibold text-slate-900">Hospital details</h2>
      </div>
      <p className="text-sm text-slate-500 mb-4">Printed on patient reports, ID cards and certificates.</p>
      {!f ? (error ? <FormError error={error} /> : <PageLoader />) : (
        <form onSubmit={save} className="space-y-4">
          <FormError error={error} />
          <FormGrid>
            <Field label="Hospital name" required><input className="input" value={f.name} onChange={set('name')} required minLength={2} maxLength={200} /></Field>
            <Field label="Phone"><input className="input" type="tel" value={f.phone} onChange={set('phone')} maxLength={50} placeholder="+232 76 000 000" /></Field>
            <Field label="Email"><input className="input" type="email" value={f.email} onChange={set('email')} /></Field>
            <Field label="Address" full><input className="input" value={f.address} onChange={set('address')} maxLength={500} placeholder="Street, town, district" /></Field>
          </FormGrid>
          <div className="flex items-center justify-end gap-3">
            {saved && <span className="text-sm font-medium text-green-700" role="status">Saved</span>}
            <button type="submit" className="btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save details'}</button>
          </div>
        </form>
      )}
    </section>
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
    listDepartments({ active_only: false, limit: 500 }).then(r => setDepartments(r.data.departments)).finally(() => setLoading(false))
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
      <HospitalDetails />
      <div className="flex justify-end mb-6">
        <button onClick={() => openModal({ mode: 'create' })} className="btn-primary">
          <Plus className="h-4 w-4" /> Add Department
        </button>
      </div>

      {loading ? <PageLoader /> : (
        <Paged step={9} className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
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
        </Paged>
      )}

      <Modal open={!!modal} onClose={() => setModal(null)} title={modal?.mode === 'create' ? 'New department' : 'Edit department'}>
        {modal && <DeptForm initial={modal.dept} onSave={handleSave} onCancel={() => setModal(null)} loading={saving} error={error} />}
      </Modal>
    </div>
  )
}
