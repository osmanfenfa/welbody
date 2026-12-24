// Licences, professional registrations and training: the admin records them; everyone
// sees their own; alerts go out before anything expires.
import { useEffect, useState } from 'react'
import { Download, FileText, Pencil, Plus, Trash2 } from 'lucide-react'
import { addCredential, allCredentials, credentialPdf, deleteCredential, myCredentials, myCredentialsPdf,
  staffCredentialsPdf, updateCredential } from '../../api/ops'
import { listStaff } from '../../api/directory'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import Modal from '../../components/Modal'
import { LoadError, Pill, Stat, Table } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate } from '../../utils/dates'
import { blobErrorMessage, downloadBlob } from '../../utils/files'

const STATE_TONE = { Expired: 'red', 'Expires soon': 'amber', Valid: 'green', 'No expiry': 'slate' }
const KINDS = ['Licence', 'Registration', 'Training', 'Certificate']
const EMPTY = { user_id: '', kind: 'Registration', name: '', number: '', issuer: '', issued_on: '', expires_on: '', notes: '' }

function left(c) {
  if (c.days_left == null) return '—'
  if (c.days_left < 0) return `${-c.days_left} days ago`
  if (c.days_left === 0) return 'today'
  return `in ${c.days_left} days`
}

function Editor({ initial, onClose, onSaved }) {
  const [form, setForm] = useState(initial)
  const [staff, setStaff] = useState([])
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    listStaff().then(r => { if (live) setStaff((r.data.staff || []).filter(s => s.role !== 'ADMIN')) }).catch(() => {})
    return () => { live = false }
  }, [])
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const submit = async (e) => {
    e.preventDefault()
    const body = Object.fromEntries(Object.entries(form).filter(([k]) => k !== 'credential_id').map(([k, v]) => [k, v === '' ? null : v]))
    const ok = await attempt(() => (initial.credential_id ? updateCredential(initial.credential_id, body) : addCredential(body)), setError, 'Could not save')
    if (ok) onSaved()
  }
  return (
    <Modal open onClose={onClose} title={initial.credential_id ? 'Edit licence or training' : 'Add licence or training'}>
      <form onSubmit={submit} className="space-y-3">
        <FormError error={error} />
        <div><label className="label" htmlFor="cr-staff">Staff member</label>
          <select id="cr-staff" className="input" value={form.user_id} onChange={e => set('user_id', e.target.value)} required disabled={!!initial.credential_id}>
            <option value="">Choose</option>{staff.map(s => <option key={s.user_id} value={s.user_id}>{s.name} · {s.role.replace('_', ' ').toLowerCase()}</option>)}
          </select></div>
        <div><label className="label" htmlFor="cr-kind">Type</label><select id="cr-kind" className="input" value={form.kind} onChange={e => set('kind', e.target.value)}>{KINDS.map(k => <option key={k}>{k}</option>)}</select></div>
        <div><label className="label" htmlFor="cr-name">Name</label><input id="cr-name" className="input" value={form.name} onChange={e => set('name', e.target.value)} required placeholder="e.g. Nursing council registration" /></div>
        <div><label className="label" htmlFor="cr-no">Number (optional)</label><input id="cr-no" className="input" value={form.number || ''} onChange={e => set('number', e.target.value)} /></div>
        <div><label className="label" htmlFor="cr-by">Issued by (optional)</label><input id="cr-by" className="input" value={form.issuer || ''} onChange={e => set('issuer', e.target.value)} /></div>
        <div><label className="label" htmlFor="cr-on">Issued on</label><input id="cr-on" type="date" className="input" value={form.issued_on || ''} onChange={e => set('issued_on', e.target.value)} /></div>
        <div><label className="label" htmlFor="cr-exp">Expires on</label><input id="cr-exp" type="date" className="input" value={form.expires_on || ''} onChange={e => set('expires_on', e.target.value)} /></div>
        <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
          <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button><button type="submit" className="btn-primary">Save</button>
        </div>
      </form>
    </Modal>
  )
}

export default function Credentials() {
  const { can } = useAuth()
  const manage = can('credential.manage')
  const { data, error, loading, reload } = useApi(manage ? allCredentials : myCredentials, manage ? 'all' : 'mine')
  const [editing, setEditing] = useState(null)
  const [filter, setFilter] = useState('')
  const [actionError, setActionError] = useState('')
  const [person, setPerson] = useState('')
  const [busy, setBusy] = useState('')
  if (loading) return <PageLoader />
  const rows = (data?.credentials || []).filter(c => !filter || c.state === filter)
  const s = data?.summary
  const people = [...new Map((data?.credentials || []).map(c => [c.user_id, c.staff_name])).entries()]
    .sort((a, b) => a[1].localeCompare(b[1]))

  // PDFs download as files; errors in a blob response are read back out as text.
  const download = async (key, request, name) => {
    setBusy(key); setActionError('')
    try { downloadBlob(await request(), name) }
    catch (err) { setActionError(await blobErrorMessage(err, 'Download failed')) }
    finally { setBusy('') }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {manage && s && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {[['Expired', 'red'], ['Expires soon', 'amber'], ['Valid', 'green'], ['No expiry', 'slate']].map(([k, tone]) => (
            <button key={k} type="button" onClick={() => setFilter(filter === k ? '' : k)} aria-pressed={filter === k} className={`text-left ${filter === k ? 'ring-2 ring-primary-500 rounded-xl' : ''}`}>
              <Stat label={k} value={s[k]} tone={tone} />
            </button>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-end justify-end gap-2">
        {manage ? (
          <>
            <div className="min-w-[12rem] flex-1 sm:flex-none">
              <label className="label" htmlFor="cr-person">Staff record (PDF)</label>
              <select id="cr-person" className="input" value={person} onChange={e => setPerson(e.target.value)}>
                <option value="">Choose a staff member</option>
                {people.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select>
            </div>
            <button type="button" className="btn-secondary" disabled={!person || busy === 'person'}
              onClick={() => download('person', () => staffCredentialsPdf(person), `${person}-licences-and-training.pdf`)}>
              <Download className="h-4 w-4" aria-hidden="true" />Download PDF
            </button>
            <button type="button" className="btn-primary" onClick={() => setEditing(EMPTY)}><Plus className="h-4 w-4" aria-hidden="true" />Add</button>
          </>
        ) : (
          <button type="button" className="btn-secondary" disabled={busy === 'mine'}
            onClick={() => download('mine', myCredentialsPdf, 'my-licences-and-training.pdf')}>
            <Download className="h-4 w-4" aria-hidden="true" />Download my record (PDF)
          </button>
        )}
      </div>
      <Table head={[...(manage ? ['Staff'] : []), 'Licence / training', 'Expires', 'Status', '']}
        empty={rows.length ? null : manage ? 'Nothing recorded yet.' : 'The admin has not recorded any licences or training for you yet.'}>
        {rows.map(c => (
          <tr key={c.credential_id}>
            {manage && <td className="table-td font-medium text-slate-900">{c.staff_name}</td>}
            <td className="table-td">{c.name}<span className="block text-[11px] text-slate-400">{c.kind}{c.number ? ` · ${c.number}` : ''}</span></td>
            <td className="table-td whitespace-nowrap">{c.expires_on ? fmtDate(c.expires_on) : '—'}<span className="block text-[11px] text-slate-400">{left(c)}</span></td>
            <td className="table-td"><Pill tone={STATE_TONE[c.state]}>{c.state}</Pill></td>
            <td className="table-td whitespace-nowrap text-right">
                <button type="button" className="btn-ghost px-2" aria-label={`Download ${c.name} as PDF`} title="Download PDF"
                  disabled={busy === c.credential_id}
                  onClick={() => download(c.credential_id, () => credentialPdf(c.credential_id), `${c.credential_id}.pdf`)}>
                  <FileText className="h-4 w-4" aria-hidden="true" />
                </button>
                {manage && (<>
                <button type="button" className="btn-ghost px-2" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c)}><Pencil className="h-4 w-4" aria-hidden="true" /></button>
                <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Delete ${c.name}`} onClick={async () => {
                  if (window.confirm(`Delete ${c.name} for ${c.staff_name}?`) && await attempt(() => deleteCredential(c.credential_id), setActionError)) reload()
                }}><Trash2 className="h-4 w-4" aria-hidden="true" /></button>
                </>)}
            </td>
          </tr>
        ))}
      </Table>
      {manage && <p className="text-xs text-slate-500">The staff member and the admins are alerted {data?.alert_days} days before something expires, and again when it has expired.</p>}
      {editing && <Editor initial={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
    </div>
  )
}
