import { useState, useEffect, useCallback } from 'react'
import { Plus, Trash2, Edit, Search } from 'lucide-react'
import { listUsers, createUser, updateUser, deleteUser } from '../../api/admin'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'

const ROLES = ['DOCTOR','NURSE','SURGEON','TRIAGE','LAB_TECHNICIAN','PHARMACIST']

function UserForm({ initial, onSave, onCancel, loading }) {
  const [f, setF] = useState(initial || { username:'', email:'', full_name:'', role:'DOCTOR', password:'', is_active: true })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div><label className="label">Full Name</label><input className="input" value={f.full_name} onChange={set('full_name')} required /></div>
        <div><label className="label">Username</label><input className="input" value={f.username} onChange={set('username')} required disabled={!!initial} /></div>
        <div><label className="label">Email</label><input className="input" type="email" value={f.email} onChange={set('email')} /></div>
        <div>
          <label className="label">Role</label>
          <select className="input" value={f.role} onChange={set('role')}>
            {ROLES.map(r => <option key={r} value={r}>{r.replace('_',' ')}</option>)}
          </select>
        </div>
        {!initial && <div className="md:col-span-2"><label className="label">Password</label><input className="input" type="password" minLength={8} value={f.password} onChange={set('password')} required={!initial} /></div>}
      </div>
      <div className="flex gap-3 pt-2">
        <button type="submit" disabled={loading} className="btn-primary">{loading ? 'Saving…' : 'Save'}</button>
        <button type="button" onClick={onCancel} className="btn-secondary">Cancel</button>
      </div>
    </form>
  )
}

export default function AdminUsers() {
  const [users, setUsers] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [modal, setModal] = useState(null) // null | { mode: 'create'|'edit', user? }
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    listUsers({ limit: 100 })
      .then(r => { setUsers(r.data.users); setTotal(r.data.total) })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const filtered = users.filter(u =>
    u.username.toLowerCase().includes(search.toLowerCase()) ||
    (u.full_name || '').toLowerCase().includes(search.toLowerCase()) ||
    (u.role || '').toLowerCase().includes(search.toLowerCase())
  )

  const handleSave = async (data) => {
    setSaving(true)
    try {
      if (modal.mode === 'create') await createUser(data)
      else await updateUser(modal.user.user_id, data)
      setModal(null); load()
    } finally { setSaving(false) }
  }

  const handleDelete = async (userId) => {
    if (!confirm('Delete this user? This cannot be undone.')) return
    setDeleting(userId)
    try { await deleteUser(userId); load() } finally { setDeleting(null) }
  }

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search staff…" value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <button onClick={() => setModal({ mode: 'create' })} className="btn-primary shrink-0">
          <Plus className="h-4 w-4" /> Add Staff
        </button>
      </div>

      {loading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 text-xs text-slate-500">{total} staff members</div>
          {filtered.length === 0 ? <EmptyState title="No staff found" /> : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-slate-50 border-b border-slate-100">
                  <tr>
                    <th className="table-th">Name</th>
                    <th className="table-th">Username</th>
                    <th className="table-th">Email</th>
                    <th className="table-th">Role</th>
                    <th className="table-th">Status</th>
                    <th className="table-th w-24">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map(u => (
                    <tr key={u.user_id} className="hover:bg-slate-50 transition-colors">
                      <td className="table-td font-medium text-slate-900">{u.full_name || '—'}</td>
                      <td className="table-td text-slate-500">@{u.username}</td>
                      <td className="table-td text-slate-500">{u.email || '—'}</td>
                      <td className="table-td"><Badge label={u.role} status={u.role} /></td>
                      <td className="table-td"><Badge label={u.is_active ? 'Active' : 'Inactive'} color={u.is_active ? 'green' : 'gray'} /></td>
                      <td className="table-td">
                        <div className="flex gap-1">
                          <button onClick={() => setModal({ mode: 'edit', user: u })} className="btn-ghost p-1.5 rounded-lg"><Edit className="h-4 w-4" /></button>
                          <button onClick={() => handleDelete(u.user_id)} disabled={deleting === u.user_id} className="btn-ghost p-1.5 rounded-lg text-red-500 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      <Modal open={!!modal} onClose={() => setModal(null)} title={modal?.mode === 'create' ? 'Add Staff Member' : 'Edit Staff Member'} size="lg">
        {modal && <UserForm initial={modal.user} onSave={handleSave} onCancel={() => setModal(null)} loading={saving} />}
      </Modal>
    </div>
  )
}
