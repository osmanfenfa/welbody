// Medicine stock forecast: days of stock left at the current rate of use, what to order,
// and what will expire before it is used.
import { useState } from 'react'
import { stockForecast } from '../../api/ops'
import { LoadError, Pill, Stat, Table, Tabs } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { useApi } from '../../utils/useApi'
import { fmtDate } from '../../utils/dates'

const STATE_TONE = { 'Out of stock': 'red', 'Runs out within 7 days': 'red', 'Runs out within 30 days': 'amber', 'Below reorder level': 'orange', OK: 'green' }
const SHORT = { 'Out of stock': 'Out', 'Runs out within 7 days': '< 7 days', 'Runs out within 30 days': '< 30 days', 'Below reorder level': 'Reorder', OK: 'OK' }

export default function StockForecast() {
  const [windowDays, setWindowDays] = useState(30)
  const [view, setView] = useState('order')
  const { data, error, loading, reload } = useApi(() => stockForecast(windowDays), windowDays)
  if (loading) return <PageLoader />
  if (!data) return <LoadError error={error} onRetry={reload} />
  const s = data.summary
  const rows = data.drugs.filter(d => view === 'all' ? true
    : view === 'expiry' ? d.expiry_state
      : d.state !== 'OK')

  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Out of stock" value={s['Out of stock']} tone={s['Out of stock'] ? 'red' : 'slate'} />
        <Stat label="Run out in 7 days" value={s['Runs out within 7 days']} tone={s['Runs out within 7 days'] ? 'red' : 'slate'} />
        <Stat label="Run out in 30 days" value={s['Runs out within 30 days']} tone={s['Runs out within 30 days'] ? 'amber' : 'slate'} />
        <Stat label="Expired / expiring" value={`${s.expired} / ${s.expiring}`} tone={s.expired ? 'red' : s.expiring ? 'amber' : 'slate'} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs value={view} onChange={setView} label="Forecast view" tabs={[
          { value: 'order', label: 'Needs ordering', count: data.drugs.filter(d => d.state !== 'OK').length },
          { value: 'expiry', label: 'Expiry', count: s.expired + s.expiring },
          { value: 'all', label: 'All' }]} />
        <label className="flex items-center gap-2 text-sm text-slate-600">Use over the last
          <select className="input w-auto" value={windowDays} onChange={e => setWindowDays(Number(e.target.value))}>{[14, 30, 60, 90].map(n => <option key={n} value={n}>{n} days</option>)}</select>
        </label>
      </div>
      <LoadError error={error} onRetry={reload} />
      {view === 'expiry' ? (
        <Table head={['Medicine', 'Stock', 'Expires', 'Status', ['Left unused', 'hidden sm:table-cell']]} empty={rows.length ? null : 'Nothing expired or expiring within 90 days.'}>
          {rows.map(d => (
            <tr key={d.drug_id}>
              <td className="table-td font-medium text-slate-900">{d.name}<span className="block text-[10px] text-slate-400">{[d.strength, d.formulation].filter(Boolean).join(' · ')}</span></td>
              <td className="table-td tabular-nums">{d.stock}</td>
              <td className="table-td whitespace-nowrap">{fmtDate(d.expires_on)}<span className="block text-[10px] text-slate-400">{d.expiry_days < 0 ? `${-d.expiry_days} days ago` : `in ${d.expiry_days} days`}</span></td>
              <td className="table-td"><Pill tone={d.expiry_state === 'Expired' ? 'red' : 'amber'}>{d.expiry_state === 'Expired' ? 'Expired' : '< 90 days'}</Pill></td>
              <td className="table-td hidden tabular-nums sm:table-cell">{d.likely_unused_at_expiry ?? '—'}</td>
            </tr>
          ))}
        </Table>
      ) : (
        <Table head={['Medicine', 'Stock', ['Use / day', 'hidden sm:table-cell'], 'Days left', 'Status', 'Order']} empty={rows.length ? null : 'Every medicine has enough stock.'}>
          {rows.map(d => (
            <tr key={d.drug_id}>
              <td className="table-td font-medium text-slate-900">{d.name}<span className="block text-[10px] text-slate-400">{[d.strength, d.formulation].filter(Boolean).join(' · ')}</span></td>
              <td className="table-td tabular-nums">{d.stock}<span className="block text-[10px] text-slate-400">min {d.reorder_level}</span></td>
              <td className="table-td hidden tabular-nums sm:table-cell">{d.per_day || '—'}</td>
              <td className="table-td whitespace-nowrap tabular-nums">{d.days_left ?? '—'}{d.runs_out_on && <span className="block text-[10px] text-slate-400">{fmtDate(d.runs_out_on)}</span>}</td>
              <td className="table-td"><Pill tone={STATE_TONE[d.state]}>{SHORT[d.state]}</Pill></td>
              <td className="table-td font-semibold tabular-nums">{d.suggested_order || '—'}</td>
            </tr>
          ))}
        </Table>
      )}
      <p className="text-xs text-slate-500">Days left is the stock divided by the average used per day over the last {data.window_days} days of dispensing. The order suggestion covers 30 days plus the reorder level.</p>
    </div>
  )
}
