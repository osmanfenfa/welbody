// The doctor's lab results: tests they requested, and tests for their patients.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { myLabResults } from '../../api/ops'
import { LoadError, Pill, Stat, Table, Tabs } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { useApi } from '../../utils/useApi'
import { fmtDateTime } from '../../utils/dates'

const FLAG_TONE = { critical: 'red', abnormal: 'amber', normal: 'green' }

export default function Results() {
  const [days, setDays] = useState(14)
  const [view, setView] = useState('ready')
  const { data, error, loading, reload } = useApi(() => myLabResults(days), days)
  if (loading) return <PageLoader />
  const all = data?.results || []
  const rows = all.filter(r => view === 'waiting' ? !r.result_date
    : view === 'abnormal' ? ['abnormal', 'critical'].includes((r.abnormal_flag || '').toLowerCase())
      : view === 'ready' ? !!r.result_date : true)

  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <div className="grid grid-cols-3 gap-2">
        <Stat label="Ready" value={all.length - (data?.waiting || 0)} tone="green" />
        <Stat label="Abnormal" value={data?.abnormal || 0} tone={data?.abnormal ? 'red' : 'slate'} />
        <Stat label="Waiting" value={data?.waiting || 0} tone="amber" />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs value={view} onChange={setView} label="Results" tabs={[{ value: 'ready', label: 'Ready' }, { value: 'abnormal', label: 'Abnormal', count: data?.abnormal }, { value: 'waiting', label: 'Waiting' }, { value: 'all', label: 'All' }]} />
        <select className="input w-auto" value={days} onChange={e => setDays(Number(e.target.value))} aria-label="Period">{[3, 7, 14, 30].map(n => <option key={n} value={n}>Last {n} days</option>)}</select>
      </div>
      <LoadError error={error} onRetry={reload} />
      <Table head={['Patient', 'Test', 'Result', ['When', 'hidden sm:table-cell']]} empty={rows.length ? null : 'No results here.'}>
        {rows.map(r => {
          const flag = (r.abnormal_flag || '').toLowerCase()
          return (
            <tr key={r.request_id}>
              <td className="table-td"><Link to={`/patients/${r.patient_id}?tab=lab`} className="font-medium text-primary-700 hover:underline">{r.patient_name}</Link></td>
              <td className="table-td">{r.test_type}</td>
              <td className="table-td">
                {r.result_date ? (
                  <>
                    <span className="line-clamp-2 text-slate-800">{r.result ?? ''}{r.unit ? ` ${r.unit}` : ''}</span>
                    {flag && <Pill tone={FLAG_TONE[flag] || 'slate'}>{r.abnormal_flag}</Pill>}
                  </>
                ) : <Pill tone="amber">{r.status || 'Waiting'}</Pill>}
              </td>
              <td className="table-td hidden whitespace-nowrap text-slate-500 sm:table-cell">{fmtDateTime(r.result_date || r.requested_date)}</td>
            </tr>
          )
        })}
      </Table>
    </div>
  )
}
