import { useState } from 'react'
import { listFeedback, respondFeedback } from '../../api/feedback'
import Badge from '../../components/Badge'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { fmtDateTime } from '../../utils/dates'
import { errorMessage } from '../../utils/files'
import { LoadError, SeeMore } from '../../components/ui'
import { usePages } from '../../utils/usePages'

const STATUSES = ['open', 'in_review', 'resolved', 'dismissed']

function Item({ item, onSaved }) {
  const [response, setResponse] = useState(item.admin_response || '')
  const [status, setStatus] = useState(item.status)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const save = async () => {
    setSaving(true); setError('')
    try {
      const body = { status }
      if (response.trim() !== (item.admin_response || '')) body.admin_response = response
      await respondFeedback(item.feedback_id, body)
      onSaved()
    } catch (e) { setError(errorMessage(e, 'Could not save')) } finally { setSaving(false) }
  }

  return (
    <div className="card p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge label={item.category} color={item.category === 'complaint' ? 'orange' : 'blue'} />
            <p className="font-medium text-slate-900 text-sm">{item.subject}</p>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            {item.is_anonymous ? 'Anonymous' : `${item.submitted_by_name} · ${item.submitted_by_role?.replace(/_/g, ' ')}`} · {fmtDateTime(item.created_at)}
          </p>
        </div>
        <Badge status={item.status} label={item.status.replace('_', ' ')} />
      </div>
      <p className="text-sm text-slate-700 mt-3 whitespace-pre-wrap">{item.message}</p>
      <div className="mt-4 space-y-2">
        <textarea className="input" rows={2} placeholder="Reply…" value={response} onChange={e => setResponse(e.target.value)} />
        <div className="flex items-center gap-2 flex-wrap">
          <select className="input w-auto" value={status} onChange={e => setStatus(e.target.value)}>
            {STATUSES.map(s => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
          </select>
          <button onClick={save} disabled={saving} className="btn-primary">{saving ? 'Saving…' : 'Save'}</button>
          {item.responded_at && <span className="text-xs text-slate-400">Last reply by {item.responded_by} · {fmtDateTime(item.responded_at)}</span>}
          {error && <span className="text-xs text-red-600">{error}</span>}
        </div>
      </div>
    </div>
  )
}

export default function FeedbackInbox() {
  const [status, setStatus] = useState('open')
  const [category, setCategory] = useState('')
  const [counts, setCounts] = useState(null)
  const { rows, loading, error, more, reload: load } = usePages(
    page => listFeedback({ ...page, status: status || undefined, category: category || undefined }).then(r => {
      setCounts(r.data.counts)
      return { rows: r.data.feedback || [], total: r.data.total || 0 }
    }), `${status}|${category}`)

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="flex gap-2 flex-wrap flex-1">
          {[...STATUSES, ''].map(s => (
            <button key={s || 'all'} onClick={() => setStatus(s)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize ${status === s ? 'bg-primary-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'}`}>
              {s ? s.replace('_', ' ') : 'all'}{s && counts ? ` (${counts[s]})` : ''}
            </button>
          ))}
        </div>
        <select className="input w-auto" value={category} onChange={e => setCategory(e.target.value)}>
          <option value="">Complaints and suggestions</option><option value="complaint">Complaints</option><option value="suggestion">Suggestions</option>
        </select>
      </div>
      <LoadError error={error} onRetry={load} />
      {loading ? <PageLoader /> : !rows.length ? !error && <div className="card"><EmptyState title="Nothing here" /></div> : (
        <div className="space-y-4">{rows.map(f => <Item key={f.feedback_id} item={f} onSaved={load} />)}</div>
      )}
      <SeeMore {...more} />
    </div>
  )
}
