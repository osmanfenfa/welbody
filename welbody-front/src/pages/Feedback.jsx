import { useCallback, useEffect, useState } from 'react'
import { MessageSquareWarning, Lightbulb, Send } from 'lucide-react'
import { myFeedback, submitFeedback } from '../api/feedback'
import Badge from '../components/Badge'
import { PageLoader } from '../components/LoadingSpinner'
import EmptyState from '../components/EmptyState'
import { fmtDateTime } from '../utils/dates'
import { errorMessage } from '../utils/files'
import { Field, Segmented } from '../components/form'
import { Paged } from '../components/ui'

const EMPTY = { category: 'complaint', subject: '', message: '', is_anonymous: false }

export default function Feedback() {
  const [f, setF] = useState(EMPTY)
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState(null)

  const load = useCallback(() => {
    myFeedback().then(r => setItems(r.data.feedback || [])).finally(() => setLoading(false))
  }, [])
  useEffect(() => { load() }, [load])

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true); setMessage(null)
    try {
      await submitFeedback(f)
      setF(EMPTY)
      setMessage({ ok: true, text: 'Sent.' })
      load()
    } catch (err) {
      setMessage({ ok: false, text: errorMessage(err, 'Could not send') })
    } finally { setSaving(false) }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <form onSubmit={submit} className="card p-5 space-y-4 lg:col-span-2 h-fit">
        <h2 className="font-semibold text-slate-900">New</h2>
        <Segmented value={f.category} onChange={v => setF(p => ({ ...p, category: v }))}
          options={[{ value: 'complaint', label: 'Complaint', icon: MessageSquareWarning }, { value: 'suggestion', label: 'Suggestion', icon: Lightbulb }]} />
        <Field label="Subject" required><input className="input" value={f.subject} minLength={3} maxLength={200} required onChange={e => setF(p => ({ ...p, subject: e.target.value }))} /></Field>
        <Field label="Details" required><textarea className="input" rows={5} value={f.message} minLength={5} maxLength={5000} required onChange={e => setF(p => ({ ...p, message: e.target.value }))} /></Field>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" className="rounded" checked={f.is_anonymous} onChange={e => setF(p => ({ ...p, is_anonymous: e.target.checked }))} />
          Send anonymously
        </label>
        {message && <p className={`text-sm ${message.ok ? 'text-green-700' : 'text-red-600'}`}>{message.text}</p>}
        <div className="flex justify-end border-t border-slate-100 pt-4">
          <button type="submit" disabled={saving} className="btn-primary"><Send className="h-4 w-4" />{saving ? 'Sending…' : 'Send'}</button>
        </div>
      </form>

      <div className="lg:col-span-3">
        <h2 className="font-semibold text-slate-900 mb-3">Sent</h2>
        {loading ? <PageLoader /> : items.length === 0 ? <div className="card"><EmptyState title="Nothing sent yet" /></div> : (
          <Paged step={5} className="space-y-3">
            {items.map(i => (
              <div key={i.feedback_id} className="card p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium text-slate-900 text-sm">{i.subject}</p>
                    <p className="text-xs text-slate-400 capitalize">{i.category} · {fmtDateTime(i.created_at)}{i.is_anonymous ? ' · name hidden' : ''}</p>
                  </div>
                  <Badge status={i.status} label={i.status.replace('_', ' ')} />
                </div>
                <p className="text-sm text-slate-600 mt-2 whitespace-pre-wrap">{i.message}</p>
                {i.admin_response && (
                  <div className="mt-3 bg-slate-50 border-l-2 border-primary-500 px-3 py-2 rounded-r">
                    <p className="text-xs text-slate-400">{i.responded_by} replied · {fmtDateTime(i.responded_at)}</p>
                    <p className="text-sm text-slate-700 whitespace-pre-wrap">{i.admin_response}</p>
                  </div>
                )}
              </div>
            ))}
          </Paged>
        )}
      </div>
    </div>
  )
}
