// Announcements with read receipts: "New malaria protocol: 12 of 30 nurses have read it".
import { useState } from 'react'
import { CheckCircle2, Eye, Megaphone, Send, Trash2 } from 'lucide-react'
import { deleteAnnouncement, getAnnouncements, getReceipts, markAnnouncementRead, sendAnnouncement } from '../../api/ops'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import Modal from '../../components/Modal'
import { LoadError, Pill, SectionTitle, Paged } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDateTime } from '../../utils/dates'

const ROLES = [['DOCTOR', 'Doctors'], ['ATTENDING_DOCTOR', 'Attending doctors'], ['NURSE', 'Nurses'], ['SURGEON', 'Surgeons'],
  ['TRIAGE', 'Triage'], ['LAB_TECHNICIAN', 'Lab'], ['PHARMACIST', 'Pharmacy']]
const PRIORITY_TONE = { Normal: 'slate', Important: 'amber', Urgent: 'red' }

function Compose({ onSent }) {
  const [form, setForm] = useState({ title: '', body: '', audience: [], priority: 'Normal', expires_on: '' })
  const [error, setError] = useState('')
  const toggle = r => setForm(f => ({ ...f, audience: f.audience.includes(r) ? f.audience.filter(x => x !== r) : [...f.audience, r] }))
  const submit = async (e) => {
    e.preventDefault()
    if (await attempt(() => sendAnnouncement({ ...form, expires_on: form.expires_on || undefined }), setError, 'Could not send')) {
      setForm({ title: '', body: '', audience: [], priority: 'Normal', expires_on: '' }); onSent()
    }
  }
  return (
    <form onSubmit={submit} className="card h-fit space-y-3 p-4">
      <SectionTitle>New announcement</SectionTitle>
      <FormError error={error} />
      <div><label className="label" htmlFor="an-title">Title</label><input id="an-title" className="input" value={form.title} onChange={e => setForm(f => ({ ...f, title: e.target.value }))} required minLength={3} maxLength={200} /></div>
      <div><label className="label" htmlFor="an-body">Message</label><textarea id="an-body" rows={5} className="input" value={form.body} onChange={e => setForm(f => ({ ...f, body: e.target.value }))} required minLength={3} /></div>
      <fieldset><legend className="label">Who should read it</legend>
        <div className="flex flex-wrap gap-1.5">
          <button type="button" aria-pressed={!form.audience.length} onClick={() => setForm(f => ({ ...f, audience: [] }))}
            className={`min-h-[40px] rounded-full px-3 text-sm font-medium ${!form.audience.length ? 'bg-primary-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>All staff</button>
          {ROLES.map(([r, label]) => (
            <button key={r} type="button" aria-pressed={form.audience.includes(r)} onClick={() => toggle(r)}
              className={`min-h-[40px] rounded-full px-3 text-sm font-medium ${form.audience.includes(r) ? 'bg-primary-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{label}</button>
          ))}
        </div></fieldset>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div><label className="label" htmlFor="an-pr">Priority</label>
          <select id="an-pr" className="input" value={form.priority} onChange={e => setForm(f => ({ ...f, priority: e.target.value }))}>{['Normal', 'Important', 'Urgent'].map(p => <option key={p}>{p}</option>)}</select></div>
        <div><label className="label" htmlFor="an-exp">Show until (optional)</label><input id="an-exp" type="date" className="input" value={form.expires_on} onChange={e => setForm(f => ({ ...f, expires_on: e.target.value }))} /></div>
      </div>
      <button type="submit" className="btn-primary w-full justify-center"><Send className="h-4 w-4" aria-hidden="true" />Send</button>
    </form>
  )
}

function Receipts({ id, onClose }) {
  const { data, loading } = useApi(() => getReceipts(id), id)
  return (
    <Modal open onClose={onClose} title={data?.title || 'Read receipts'}>
      {loading ? <PageLoader /> : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {[['Not read yet', data.not_read, 'text-red-600'], ['Read', data.read, 'text-green-700']].map(([label, rows, cls]) => (
            <div key={label}>
              <p className={`mb-1 text-sm font-semibold ${cls}`}>{label} ({rows.length})</p>
              <ul className="max-h-72 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-100">
                {rows.map(p => <li key={p.user_id} className="px-3 py-2 text-sm"><span className="text-slate-900">{p.name}</span>
                  <span className="block text-[11px] text-slate-400">{(p.role || '').replace('_', ' ').toLowerCase()}{p.read_at ? ` · ${fmtDateTime(p.read_at)}` : ''}</span></li>)}
                {rows.length === 0 && <li className="px-3 py-3 text-sm text-slate-400">Nobody</li>}
              </ul>
            </div>
          ))}
        </div>
      )}
    </Modal>
  )
}

export default function Announcements() {
  const { can } = useAuth()
  const manage = can('announcement.manage')
  const { data, error, loading, reload } = useApi(getAnnouncements, 'ann')
  const [receipts, setReceipts] = useState(null)
  const [composing, setComposing] = useState(false)
  const [actionError, setActionError] = useState('')
  if (loading) return <PageLoader />
  const items = data?.announcements || []

  const list = (
    <div className="space-y-3">
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {items.length === 0 && <div className="card px-4 py-10 text-center text-sm text-slate-500"><Megaphone className="mx-auto mb-2 h-8 w-8 text-slate-300" aria-hidden="true" />No announcements.</div>}
      <Paged step={5} className="space-y-3">
        {items.map(a => (
          <article key={a.announcement_id} className={`card p-4 ${!manage && !a.read_at ? 'border-primary-200 ring-1 ring-primary-100' : ''}`}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <h2 className="text-base font-semibold text-slate-900">{a.title}</h2>
                <p className="text-xs text-slate-500">{a.created_by_name} · {fmtDateTime(a.created_at)}{a.audience.length ? ` · for ${a.audience.map(r => r.replace('_', ' ').toLowerCase()).join(', ')}` : ''}</p>
              </div>
              {a.priority !== 'Normal' && <Pill tone={PRIORITY_TONE[a.priority]}>{a.priority}</Pill>}
            </div>
            <p className="mt-2 whitespace-pre-line text-sm text-slate-700">{a.body}</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {manage ? (
                <>
                  <button type="button" className="btn-secondary" onClick={() => setReceipts(a.announcement_id)}>
                    <Eye className="h-4 w-4" aria-hidden="true" />{a.read_count} of {a.audience_count} read
                  </button>
                  <div className="h-2 min-w-[80px] flex-1 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
                    <div className="h-full rounded-full bg-green-500" style={{ width: `${a.audience_count ? (100 * a.read_count) / a.audience_count : 0}%` }} />
                  </div>
                  <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Delete ${a.title}`} onClick={async () => {
                    if (window.confirm('Delete this announcement?') && await attempt(() => deleteAnnouncement(a.announcement_id), setActionError)) reload()
                  }}><Trash2 className="h-4 w-4" aria-hidden="true" /></button>
                </>
              ) : a.read_at ? (
                <span className="inline-flex items-center gap-1 text-xs text-green-700"><CheckCircle2 className="h-4 w-4" aria-hidden="true" />Read {fmtDateTime(a.read_at)}</span>
              ) : (
                <button type="button" className="btn-primary" onClick={async () => { if (await attempt(() => markAnnouncementRead(a.announcement_id), setActionError)) reload() }}>
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />I have read this
                </button>
              )}
            </div>
          </article>
        ))}
      </Paged>
    </div>
  )

  return (
    <div className="mx-auto grid max-w-5xl grid-cols-1 gap-4 lg:grid-cols-5">
      {manage && (
        <div className="lg:col-span-2">
          {/* On a phone the list comes first; the form opens from a button. */}
          {!composing && <button type="button" className="btn-primary w-full justify-center lg:hidden" onClick={() => setComposing(true)}><Megaphone className="h-4 w-4" aria-hidden="true" />New announcement</button>}
          <div className={composing ? '' : 'hidden lg:block'}><Compose onSent={() => { setComposing(false); reload() }} /></div>
        </div>
      )}
      <div className={manage ? 'lg:col-span-3' : 'lg:col-span-5 mx-auto w-full max-w-2xl'}>{list}</div>
      {receipts && <Receipts id={receipts} onClose={() => setReceipts(null)} />}
    </div>
  )
}
