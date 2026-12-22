import { useState, useEffect, useCallback, useMemo } from 'react'
import { Plus, Trash2, Edit, Search, Camera, X, AlertCircle } from 'lucide-react'
import { listUsers, createUser, updateUser, deleteUser, uploadStaffPhoto, getStaffPhoto, deleteStaffPhoto } from '../../api/admin'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { errorMessage } from '../../utils/files'

const ROLES = ['DOCTOR', 'ATTENDING_DOCTOR', 'NURSE', 'SURGEON', 'TRIAGE', 'LAB_TECHNICIAN', 'PHARMACIST']
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const MAX_PHOTO_MB = 8

function initials(name) {
  return (name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0]).join('').toUpperCase()
}

// Loads the stored photo (an authenticated request, so not a plain <img src>).
function useStaffPhoto(userId, version) {
  const [url, setUrl] = useState(null)
  useEffect(() => {
    if (!userId || !version) return undefined
    let objectUrl
    let cancelled = false
    getStaffPhoto(userId)
      .then(r => { if (!cancelled) { objectUrl = URL.createObjectURL(r.data); setUrl(objectUrl) } })
      .catch(() => {})
    return () => { cancelled = true; if (objectUrl) URL.revokeObjectURL(objectUrl); setUrl(null) }
  }, [userId, version])
  return version ? url : null
}

function StaffAvatar({ user, size = 'h-9 w-9 text-xs' }) {
  const url = useStaffPhoto(user.user_id, user.photo_updated_at)
  return url
    ? <img src={url} alt="" className={`${size} rounded-full object-cover bg-slate-100 shrink-0`} />
    : <div className={`${size} rounded-full bg-primary-50 text-primary-700 font-semibold flex items-center justify-center shrink-0`}>{initials(user.full_name || user.username)}</div>
}

function PhotoPicker({ user, file, onFile, removed, onRemove }) {
  const stored = useStaffPhoto(user?.user_id, removed ? null : user?.photo_updated_at)
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  const [error, setError] = useState('')

  const pick = (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    if (!PHOTO_TYPES.includes(f.type)) { setError('Choose a JPEG, PNG or WebP photo.'); return }
    if (f.size > MAX_PHOTO_MB * 1024 * 1024) { setError(`The photo must be under ${MAX_PHOTO_MB} MB.`); return }
    setError(''); onFile(f)
  }
  const shown = preview || stored

  return (
    <div className="flex items-center gap-4">
      <div className="h-24 w-[4.8rem] rounded-lg overflow-hidden bg-slate-100 border border-slate-200 flex items-center justify-center shrink-0">
        {shown
          ? <img src={shown} alt="Staff photo" className="h-full w-full object-cover" />
          : <Camera className="h-6 w-6 text-slate-400" />}
      </div>
      <div className="space-y-2">
        <label className="btn-secondary cursor-pointer text-xs py-1.5">
          <Camera className="h-3.5 w-3.5" />{shown ? 'Change photo' : 'Add photo'}
          <input type="file" accept={PHOTO_TYPES.join(',')} capture="user" className="sr-only" onChange={pick} />
        </label>
        {shown && (
          <button type="button" onClick={() => { onFile(null); if (stored) onRemove() }} className="btn-ghost text-xs py-1 px-2 text-red-600 hover:bg-red-50">
            <X className="h-3.5 w-3.5" />Remove
          </button>
        )}
        <p className="text-xs text-slate-400">Passport-style, face centred. Printed on the ID card.</p>
        {error && <p className="text-xs text-red-600">{error}</p>}
      </div>
    </div>
  )
}

function UserForm({ initial, onSave, onCancel, loading, error }) {
  const [f, setF] = useState(() => ({
    username: '', email: '', full_name: '', role: 'DOCTOR', password: '', phone: '', address: '', is_active: true,
    ...Object.fromEntries(Object.entries(initial || {}).map(([k, v]) => [k, v ?? ''])),
  }))
  const [photo, setPhoto] = useState(null)
  const [removePhoto, setRemovePhoto] = useState(false)
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  const isAdmin = initial?.role === 'ADMIN'

  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f, { photo, removePhoto }) }} className="space-y-5">
      {error && (
        <div className="flex items-start gap-2 p-3 rounded-lg border bg-red-50 border-red-200">
          <AlertCircle className="h-4 w-4 text-red-500 mt-0.5 shrink-0" /><p className="text-sm text-red-600">{error}</p>
        </div>
      )}
      <PhotoPicker user={initial} file={photo} onFile={(file) => { setPhoto(file); if (file) setRemovePhoto(false) }}
        removed={removePhoto} onRemove={() => setRemovePhoto(true)} />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div><label className="label">Full Name</label><input className="input" value={f.full_name} onChange={set('full_name')} required /></div>
        <div><label className="label">Username</label><input className="input" value={f.username} onChange={set('username')} required minLength={3} disabled={!!initial} /></div>
        <div><label className="label">Phone</label><input className="input" type="tel" value={f.phone} onChange={set('phone')} maxLength={50} placeholder="+232 76 123 456" /></div>
        <div><label className="label">Email</label><input className="input" type="email" value={f.email} onChange={set('email')} /></div>
        <div className="md:col-span-2">
          <label className="label">Address</label>
          <textarea className="input" rows={2} value={f.address} onChange={set('address')} maxLength={300} placeholder="House number, street, town" />
        </div>
        <div>
          <label className="label">Role</label>
          {isAdmin
            ? <input className="input" value="Admin" disabled />
            : (
              <select className="input" value={f.role} onChange={set('role')}>
                {ROLES.map(r => <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>)}
              </select>
            )}
        </div>
        {!initial && <div><label className="label">Password</label><input className="input" type="password" minLength={8} value={f.password} onChange={set('password')} required autoComplete="new-password" /></div>}
      </div>
      <div className="flex gap-3 pt-1">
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
  const [formError, setFormError] = useState('')
  const [deleting, setDeleting] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    listUsers({ limit: 500 })
      .then(r => { setUsers(r.data.users); setTotal(r.data.total) })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const q = search.toLowerCase()
  const filtered = users.filter(u =>
    u.username.toLowerCase().includes(q) ||
    (u.full_name || '').toLowerCase().includes(q) ||
    (u.role || '').toLowerCase().includes(q) ||
    (u.phone || '').toLowerCase().includes(q)
  )

  const openModal = (m) => { setFormError(''); setModal(m) }

  const handleSave = async (data, { photo, removePhoto }) => {
    setSaving(true); setFormError('')
    try {
      let userId
      const contact = { full_name: data.full_name, email: data.email, phone: data.phone, address: data.address }
      if (modal.mode === 'create') {
        const r = await createUser({ ...contact, username: data.username, password: data.password, role: data.role })
        userId = r.data.user_id
      } else {
        userId = modal.user.user_id
        const changes = { ...contact }
        if (data.role !== modal.user.role && modal.user.role !== 'ADMIN') changes.role = data.role
        await updateUser(userId, changes)
      }
      try {
        if (photo) await uploadStaffPhoto(userId, photo)
        else if (removePhoto) await deleteStaffPhoto(userId)
      } catch (e) {
        // The account itself was saved; keep the form open so the photo can be retried.
        setFormError(`Details saved, but the photo was not: ${errorMessage(e, 'upload failed')}`)
        setModal({ mode: 'edit', user: { ...data, user_id: userId, photo_updated_at: modal.user?.photo_updated_at } })
        load()
        return
      }
      setModal(null); load()
    } catch (e) {
      setFormError(errorMessage(e, 'Could not save'))
    } finally { setSaving(false) }
  }

  const handleDelete = async (userId) => {
    if (!confirm('Delete this user? This cannot be undone.')) return
    setDeleting(userId)
    try { await deleteUser(userId); load() } catch (e) { alert(errorMessage(e, 'Could not delete')) } finally { setDeleting(null) }
  }

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search staff…" value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <button onClick={() => openModal({ mode: 'create' })} className="btn-primary shrink-0">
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
                    <th className="table-th">Contact</th>
                    <th className="table-th">Role</th>
                    <th className="table-th">Status</th>
                    <th className="table-th w-24">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map(u => (
                    <tr key={u.user_id} className="hover:bg-slate-50 transition-colors">
                      <td className="table-td">
                        <div className="flex items-center gap-3">
                          <StaffAvatar user={u} />
                          <div className="min-w-0">
                            <p className="font-medium text-slate-900">{u.full_name || '—'}</p>
                            <p className="text-xs text-slate-500">@{u.username}</p>
                          </div>
                        </div>
                      </td>
                      <td className="table-td text-sm text-slate-500">
                        <p>{u.phone || '—'}</p>
                        {u.email && <p className="text-xs">{u.email}</p>}
                        {u.address && <p className="text-xs text-slate-400 truncate max-w-[16rem]" title={u.address}>{u.address}</p>}
                      </td>
                      <td className="table-td"><Badge label={u.role} status={u.role} /></td>
                      <td className="table-td"><Badge label={u.is_active ? 'Active' : 'Inactive'} color={u.is_active ? 'green' : 'gray'} /></td>
                      <td className="table-td">
                        <div className="flex gap-1">
                          <button onClick={() => openModal({ mode: 'edit', user: u })} className="btn-ghost p-1.5 rounded-lg" aria-label="Edit"><Edit className="h-4 w-4" /></button>
                          <button onClick={() => handleDelete(u.user_id)} disabled={deleting === u.user_id} className="btn-ghost p-1.5 rounded-lg text-red-500 hover:bg-red-50" aria-label="Delete"><Trash2 className="h-4 w-4" /></button>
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
        {modal && <UserForm key={`${modal.mode}-${modal.user?.user_id || 'new'}`} initial={modal.user} onSave={handleSave}
          onCancel={() => setModal(null)} loading={saving} error={formError} />}
      </Modal>
    </div>
  )
}
