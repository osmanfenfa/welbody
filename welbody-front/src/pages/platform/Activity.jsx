// Everything Super Admins did, newest first. The log cannot be edited.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { platformActivity } from '../../api/platform'
import { LoadError, Table } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { useApi } from '../../utils/useApi'
import { fmtDateTime } from '../../utils/dates'
import { eventLabel } from './shared'

const STEP = 50

export default function Activity() {
  const [limit, setLimit] = useState(STEP)
  const { data, error, loading, refreshing, reload } = useApi(() => platformActivity({ limit }), limit)
  if (loading) return <PageLoader />
  const rows = data?.activity || []
  return (
    <div className="space-y-4">
      <LoadError error={error} onRetry={reload} />
      <Table caption="Activity" empty={!rows.length && !error && 'Nothing yet.'} head={['When', 'Hospital', 'What', ['By', 'hidden sm:table-cell']]}>
        {rows.map(e => (
          <tr key={e.id}>
            <td className="table-td whitespace-nowrap">{fmtDateTime(e.created_at)}</td>
            <td className="table-td">{e.hospital_id
              ? <Link to={`/platform/hospitals/${encodeURIComponent(e.hospital_id)}`} className="text-primary-700 hover:underline">{e.hospital_name || e.hospital_id}</Link> : '—'}</td>
            <td className="table-td"><p className="font-medium">{eventLabel(e.event_type)}</p><p className="break-words text-xs text-slate-500">{e.details}</p></td>
            <td className="table-td hidden sm:table-cell">{e.username}</td>
          </tr>
        ))}
      </Table>
      {data?.total > rows.length && limit < 200 && (
        <button type="button" className="btn-secondary" disabled={refreshing} onClick={() => setLimit(l => Math.min(200, l + STEP))}>Show more</button>
      )}
    </div>
  )
}
