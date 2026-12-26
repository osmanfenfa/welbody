// The Super Admin's first page: every hospital, with those waiting for approval in front.
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { platformHospitals, platformSummary } from '../../api/platform'
import { LoadError, Pill, Stat, Table, Tabs } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { useApi } from '../../utils/useApi'
import { fmtDate, fmtDateTime } from '../../utils/dates'
import { STATUS } from './shared'

const PAGE = 50

export default function Hospitals() {
  const [status, setStatus] = useState('')
  const [text, setText] = useState('')
  const [search, setSearch] = useState('')
  const [skip, setSkip] = useState(0)
  useEffect(() => {
    const t = setTimeout(() => { setSearch(text.trim()); setSkip(0) }, 300)
    return () => clearTimeout(t)
  }, [text])

  const summary = useApi(platformSummary)
  const list = useApi(() => platformHospitals({ status: status || undefined, search: search || undefined, skip, limit: PAGE }), `${status}|${search}|${skip}`)
  const by = summary.data?.by_status
  const rows = list.data?.hospitals || []
  const total = list.data?.total || 0

  return (
    <div className="space-y-4">
      <LoadError error={summary.error || list.error} onRetry={() => { summary.reload(); list.reload() }} />
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 sm:gap-3">
        <Stat label="Hospitals" value={summary.data?.total ?? '—'} />
        <Stat label="Waiting for approval" value={by?.pending ?? '—'} tone={by?.pending ? 'amber' : 'slate'} />
        <Stat label="Active" value={by?.active ?? '—'} tone="green" />
        <Stat label="Staff accounts" value={summary.data?.accounts ?? '—'} />
      </div>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs label="Status" value={status} onChange={v => { setStatus(v); setSkip(0) }} tabs={[
          { value: '', label: 'All' },
          { value: 'pending', label: 'Waiting', count: by?.pending },
          { value: 'active', label: 'Active' },
          { value: 'suspended', label: 'Suspended' },
          { value: 'deactivated', label: 'Deactivated' },
          { value: 'rejected', label: 'Rejected' },
        ]} />
        <label className="relative block lg:w-72">
          <span className="sr-only">Search hospitals</span>
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
          <input type="search" className="input pl-9" placeholder="Name, ID, email, phone" value={text} onChange={e => setText(e.target.value)} />
        </label>
      </div>

      {list.loading ? <PageLoader /> : (
        <Table step={Infinity} caption="Hospitals" empty={!rows.length && !list.error && 'No hospitals here.'}
          head={['Hospital', 'Status', ['Staff', 'hidden sm:table-cell'], ['Last sign-in', 'hidden md:table-cell'], ['Signed up', 'hidden md:table-cell']]}>
          {rows.map(h => (
            <tr key={h.hospital_id} className="hover:bg-slate-50">
              <td className="table-td">
                <Link to={`/platform/hospitals/${encodeURIComponent(h.hospital_id)}`} className="font-medium text-primary-700 hover:underline">{h.name}</Link>
                <p className="text-xs text-slate-500">{h.hospital_id}{h.address ? ` · ${h.address}` : ''}</p>
              </td>
              <td className="table-td">
                <Pill tone={STATUS[h.status]?.tone}>{STATUS[h.status]?.label || h.status}</Pill>
                {h.disabled_features.length > 0 && <p className="text-xs text-slate-500">{h.disabled_features.length} off</p>}
              </td>
              <td className="table-td hidden sm:table-cell">{h.accounts}</td>
              <td className="table-td hidden md:table-cell">{h.last_sign_in ? fmtDateTime(h.last_sign_in) : 'Never'}</td>
              <td className="table-td hidden md:table-cell">{fmtDate(h.created_at)}</td>
            </tr>
          ))}
        </Table>
      )}
      {total > PAGE && (
        <div className="flex items-center justify-end gap-2 text-sm text-slate-600">
          <span>{skip + 1}–{Math.min(skip + PAGE, total)} of {total}</span>
          <button type="button" className="btn-secondary px-2" disabled={!skip} onClick={() => setSkip(s => s - PAGE)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" aria-hidden="true" /></button>
          <button type="button" className="btn-secondary px-2" disabled={skip + PAGE >= total} onClick={() => setSkip(s => s + PAGE)} aria-label="Next page"><ChevronRight className="h-4 w-4" aria-hidden="true" /></button>
        </div>
      )}
    </div>
  )
}
