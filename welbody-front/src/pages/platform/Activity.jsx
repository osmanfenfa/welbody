// Everything Super Admins did, newest first. The log cannot be edited.
import { Link } from 'react-router-dom'
import { platformActivity } from '../../api/platform'
import { LoadError, SeeMore, Table } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { usePages } from '../../utils/usePages'
import { fmtDateTime } from '../../utils/dates'
import { eventLabel } from './shared'

export default function Activity() {
  const { rows, error, loading, more, reload } = usePages(
    page => platformActivity(page).then(r => ({ rows: r.data.activity || [], total: r.data.total || 0 })), 'activity', { max: 200 })
  if (loading) return <PageLoader />
  return (
    <div className="space-y-4">
      <LoadError error={error} onRetry={reload} />
      <Table step={Infinity} caption="Activity" empty={!rows.length && !error && 'Nothing yet.'} head={['When', 'Hospital', 'What', ['By', 'hidden sm:table-cell']]}>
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
      <SeeMore {...more} />
    </div>
  )
}
