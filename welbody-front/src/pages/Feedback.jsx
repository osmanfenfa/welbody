import { useCallback, useEffect, useState } from 'react'
import { MessageSquareWarning, Lightbulb, Send } from 'lucide-react'
import { myFeedback, submitFeedback } from '../api/feedback'
import Badge from '../components/Badge'
import { PageLoader } from '../components/LoadingSpinner'
import EmptyState from '../components/EmptyState'
import { fmtDateTime } from '../utils/dates'
import { errorMessage } from '../utils/files'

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
      setMessage({ ok: true, text: 'Sent to your admin. You will see their response below.' })
      load()
    } catch (err) {
      setMessage({ ok: false, text: errorMessage(err, 'Could not send') })
    } finally { setSaving(false) }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <form onSubmit={submit} className="card p-5 space-y-4 lg:col-span-2 h-fit">
        <h2 className="font-semibold text-slate-900">Send a complaint or suggestion</h2>
        <div className="flex gap-2">
          {[{ key: 'complaint', label: 'Complaint', icon: MessageSquareWarning }, { key: 'suggestion', label: 'Suggestion', icon: Lightbulb }].map(c => (
            <button type="button" key={c.key} onClick={() => setF(p => ({ ...p, category: c.key }))}
              className={`flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-sm font-medium border ${f.category === c.key ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'}`}>
              <c.icon className="h-4 w-4" />{c.label}
            </button>
          ))}
        </div>
        <div><label className="label">Subject *</label><input className="input" value={f.subject} minLength={3} maxLength={200} required onChange={e => setF(p => ({ ...p, subject: e.target.value }))} /></div>
        <div><label className="label">Details *</label><textarea className="input" rows={6} value={f.message} minLength={5} maxLength={5000} required onChange={e => setF(p => ({ ...p, message: e.target.value }))} /></div>
        <label className="flex items-start gap-2 text-sm text-slate-600">
          <input type="checkbox" className="rounded mt-0.5" checked={f.is_anonymous} onChange={e => setF(p => ({ ...p, is_anonymous: e.target.checked }))} />
          <span>Hide my name from the admin <span className="block text-xs text-slate-400">You can still follow it here.</span></span>
        </label>
        {message && <p className={`text-sm ${message.ok ? 'text-green-700' : 'text-red-600'}`}>{message.text}</p>}
        <button type="submit" disabled={saving} className="btn-primary"><Send className="h-4 w-4" />{saving ? 'Sending…' : 'Send'}</button>
      </form>

      <div className="lg:col-span-3">
        <h2 className="font-semibold text-slate-900 mb-3">What you have sent</h2>
        {loading ? <PageLoader /> : items.length === 0 ? <div className="card"><EmptyState title="Nothing sent yet" /></div> : (
          <div className="space-y-3">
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
          </div>
        )}
      </div>
    </div>
  )
}
