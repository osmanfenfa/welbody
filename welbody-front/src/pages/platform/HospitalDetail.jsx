// One hospital: approve, reject, suspend, deactivate, reactivate; correct its details; switch
// features on and off; see its admins and what Super Admins did to it.
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Pencil } from 'lucide-react'
import { editHospital, platformFeatures, platformHospital, setHospitalFeatures, setHospitalStatus } from '../../api/platform'
import { LoadError, Pill, SectionTitle, Table } from '../../components/ui'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { PageLoader } from '../../components/LoadingSpinner'
import Modal from '../../components/Modal'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate, fmtDateTime } from '../../utils/dates'
import { ACTIONS, STATUS, eventLabel, roleLabel } from './shared'

function StatusForm({ action, hospital, onDone, onCancel }) {
  const a = ACTIONS[action]
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    const ok = await attempt(() => setHospitalStatus(hospital.hospital_id, action, reason.trim()), setError)
    setSaving(false)
    if (ok) onDone()
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError error={error} />
      <p className="text-sm text-slate-700">{a.label} <strong>{hospital.name}</strong>?{a.note ? ` ${a.note}` : ''}</p>
      {a.warning && (
        <p className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" /><span>{a.warning}</span>
        </p>
      )}
      <Field label="Reason" required={a.reason} hint={a.reason ? 'The hospital’s staff see this when they try to sign in.' : 'Optional. Kept in the history.'}>
        <textarea className="input" rows={3} maxLength={500} value={reason} onChange={e => setReason(e.target.value)} required={a.reason} />
      </Field>
      <FormActions saving={saving} onCancel={onCancel} label={a.label} disabled={a.reason && !reason.trim()} />
    </form>
  )
}

function EditForm({ hospital, onDone, onCancel }) {
  const [f, setF] = useState({ name: hospital.name, phone: hospital.phone || '', email: hospital.email || '', address: hospital.address || '' })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    const ok = await attempt(() => editHospital(hospital.hospital_id, f), setError)
    setSaving(false)
    if (ok) onDone()
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError error={error} />
      <FormGrid>
        <Field label="Hospital name" required full><input className="input" value={f.name} onChange={set('name')} required minLength={2} maxLength={200} /></Field>
        <Field label="Phone"><input className="input" type="tel" value={f.phone} onChange={set('phone')} maxLength={50} /></Field>
        <Field label="Email"><input className="input" type="email" value={f.email} onChange={set('email')} /></Field>
        <Field label="Address" full><input className="input" value={f.address} onChange={set('address')} maxLength={500} /></Field>
      </FormGrid>
      <FormActions saving={saving} onCancel={onCancel} />
    </form>
  )
}

// Switches change the draft only; nothing happens until "Save features".
function Features({ hospital, onSaved }) {
  const { data, error: loadError, reload } = useApi(platformFeatures)
  const [off, setOff] = useState(() => new Set(hospital.disabled_features))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const before = hospital.disabled_features
  const changed = off.size !== before.length || before.some(k => !off.has(k))
  const toggle = (key) => setOff(s => { const n = new Set(s); if (!n.delete(key)) n.add(key); return n })
  const save = async () => {
    setSaving(true)
    const ok = await attempt(() => setHospitalFeatures(hospital.hospital_id, [...off]), setError)
    setSaving(false)
    if (ok) onSaved()
  }
  return (
    <section>
      <SectionTitle hint="Switched off: staff cannot open it. Its data is kept and comes back when you switch it on."
        action={<button type="button" className="btn-primary" disabled={!changed || saving} onClick={save}>{saving ? 'Saving…' : 'Save features'}</button>}>
        Features
      </SectionTitle>
      <LoadError error={loadError} onRetry={reload} />
      <FormError error={error} />
      <ul className="card divide-y divide-slate-100">
        {(data?.features || []).map(f => {
          const on = !off.has(f.key)
          return (
            <li key={f.key} className="flex items-center justify-between gap-4 px-4 py-3">
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-900">{f.name}</p>
                <p className="text-xs text-slate-500">{f.description}</p>
              </div>
              <button type="button" role="switch" aria-checked={on} aria-label={f.name} onClick={() => toggle(f.key)}
                className="flex shrink-0 items-center gap-2 rounded-full p-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary-500">
                <span className={`w-6 text-right text-xs font-semibold ${on ? 'text-green-700' : 'text-slate-500'}`}>{on ? 'On' : 'Off'}</span>
                <span className={`flex h-6 w-11 items-center rounded-full px-0.5 transition-colors ${on ? 'bg-green-600' : 'bg-slate-300'}`} aria-hidden="true">
                  <span className={`h-5 w-5 rounded-full bg-white shadow transition-transform ${on ? 'translate-x-5' : ''}`} />
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export default function HospitalDetail() {
  const { id } = useParams()
  const { data: h, error, loading, reload } = useApi(() => platformHospital(id), id)
  const [modal, setModal] = useState(null) // 'edit' or a status action
  if (loading) return <PageLoader />
  const done = () => { setModal(null); reload() }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link to="/platform" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" aria-hidden="true" />All hospitals</Link>
      <LoadError error={error} onRetry={reload} />
      {h && (
        <>
          <section className="card p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 className="text-lg font-bold text-slate-900">{h.name}</h2>
                <p className="text-sm text-slate-500">{h.hospital_id} · signed up {fmtDate(h.created_at)}</p>
              </div>
              <Pill tone={STATUS[h.status]?.tone} className="text-sm">{STATUS[h.status]?.label || h.status}</Pill>
            </div>
            {h.status_changed_at && (
              <p className="mt-2 text-sm text-slate-600">Since {fmtDateTime(h.status_changed_at)}, by {h.status_changed_by}{h.status_reason ? `: ${h.status_reason}` : ''}</p>
            )}
            <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-sm sm:grid-cols-4">
              {[['Phone', h.phone], ['Email', h.email], ['Address', h.address], ['Last sign-in', h.last_sign_in ? fmtDateTime(h.last_sign_in) : 'Never']].map(([k, v]) => (
                <div key={k} className="min-w-0"><dt className="text-xs text-slate-500">{k}</dt><dd className="break-words text-slate-900">{v || '—'}</dd></div>
              ))}
            </dl>
            <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
              {h.actions.map(a => {
                const { label, icon: Icon, button } = ACTIONS[a]
                return <button key={a} type="button" className={button} onClick={() => setModal(a)}><Icon className="h-4 w-4" aria-hidden="true" />{label}</button>
              })}
              <button type="button" className="btn-secondary" onClick={() => setModal('edit')}><Pencil className="h-4 w-4" aria-hidden="true" />Edit details</button>
            </div>
          </section>

          <Features key={h.disabled_features.join()} hospital={h} onSaved={reload} />

          <section>
            <SectionTitle hint={`${h.accounts} active account${h.accounts === 1 ? '' : 's'}: ${Object.entries(h.accounts_by_role).map(([r, n]) => `${roleLabel(r)} ${n}`).join(', ') || 'none'}`}>Administrators</SectionTitle>
            <Table caption="Administrators" empty={!h.admins.length && 'No administrator.'}
              head={['Name', 'Contact', ['Two-step sign-in', 'hidden sm:table-cell'], ['Account', 'hidden sm:table-cell']]}>
              {h.admins.map(a => (
                <tr key={a.user_id}>
                  <td className="table-td"><p className="font-medium">{a.full_name || a.username}</p><p className="text-xs text-slate-500">{a.username}</p></td>
                  <td className="table-td">{[a.phone, a.email].filter(Boolean).join(' · ') || '—'}</td>
                  <td className="table-td hidden sm:table-cell">{a.two_step ? 'On' : 'Not set up'}</td>
                  <td className="table-td hidden sm:table-cell">{a.is_active ? 'Active' : 'Deactivated'}</td>
                </tr>
              ))}
            </Table>
          </section>

          <section>
            <SectionTitle hint="The hospital's administrator sees these in their audit log too.">History</SectionTitle>
            <Table caption="History" empty={!h.history.length && 'Nothing yet.'} head={['When', 'What', 'By']}>
              {h.history.map(e => (
                <tr key={e.id}>
                  <td className="table-td whitespace-nowrap">{fmtDateTime(e.created_at)}</td>
                  <td className="table-td"><p className="font-medium">{eventLabel(e.event_type)}</p><p className="break-words text-xs text-slate-500">{e.details}</p></td>
                  <td className="table-td">{e.username}</td>
                </tr>
              ))}
            </Table>
          </section>

          <Modal open={!!modal} onClose={() => setModal(null)} title={modal === 'edit' ? 'Edit details' : ACTIONS[modal]?.label || ''}>
            {modal === 'edit' && <EditForm hospital={h} onDone={done} onCancel={() => setModal(null)} />}
            {modal && modal !== 'edit' && <StatusForm key={modal} action={modal} hospital={h} onDone={done} onCancel={() => setModal(null)} />}
          </Modal>
        </>
      )}
    </div>
  )
}
