import { useState, useEffect } from 'react'
import { listAudit } from '../../api/admin'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'

export default function AuditLogs() {
  const [logs, setLogs] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [page, setPage] = useState(0)
  const limit = 50

  useEffect(() => {
    let live = true
    listAudit({ skip: page * limit, limit })
      .then(r => { if (live) { setLogs(r.data.logs); setTotal(r.data.total) } })
      .finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  }, [page])

  const goTo = (p) => { setLoading(true); setPage(p) }

  const methodColor = { GET: 'text-blue-600', POST: 'text-green-600', PUT: 'text-yellow-600', DELETE: 'text-red-600', PATCH: 'text-orange-600' }

  return (
    <div>
      <p className="text-sm text-slate-500 mb-4">{total} total events</p>
      {loading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          {logs.length === 0 ? <EmptyState title="No audit events" /> : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-slate-50 border-b border-slate-100">
                  <tr>
                    <th className="table-th">Time</th>
                    <th className="table-th">Event</th>
                    <th className="table-th">User</th>
                    <th className="table-th">Method</th>
                    <th className="table-th">Endpoint</th>
                    <th className="table-th">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.map((l, i) => (
                    <tr key={i} className="hover:bg-slate-50 transition-colors">
                      <td className="table-td text-xs text-slate-400 whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                      <td className="table-td"><span className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">{l.event_type}</span></td>
                      <td className="table-td text-slate-500">{l.username || l.user_id || '—'}</td>
                      <td className={`table-td font-mono text-xs font-bold ${methodColor[l.method] || 'text-slate-500'}`}>{l.method}</td>
                      <td className="table-td text-xs text-slate-400 font-mono">{l.endpoint}</td>
                      <td className="table-td text-xs text-slate-500 max-w-xs truncate">{l.details}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
      {total > limit && (
        <div className="flex justify-center gap-2 mt-4">
          <button disabled={page === 0} onClick={() => goTo(page - 1)} className="btn-secondary">Previous</button>
          <span className="btn text-slate-500">Page {page + 1} of {Math.ceil(total / limit)}</span>
          <button disabled={(page + 1) * limit >= total} onClick={() => goTo(page + 1)} className="btn-secondary">Next</button>
        </div>
      )}
    </div>
  )
}
