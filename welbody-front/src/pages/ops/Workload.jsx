// Who is carrying how much: patients assigned, consultations today, open tasks, on shift.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ClipboardList } from 'lucide-react'
import { getWorkload, setTriageLead } from '../../api/ops'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import { LoadError, Pill, Table, Tabs } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, useApi } from '../../utils/useApi'

const ROLE_TABS = [['', 'All'], ['DOCTOR', 'Doctors'], ['NURSE', 'Nurses'], ['TRIAGE', 'Triage'], ['SURGEON', 'Surgeons']]

export default function Workload() {
  const { can } = useAuth()
  const { data, error, loading, reload } = useApi(getWorkload, 'w')
  const [role, setRole] = useState('')
  const [onShift, setOnShift] = useState(false)
  const [actionError, setActionError] = useState('')
  if (loading) return <PageLoader />
  const rows = (data?.staff || []).filter(r => (!role || r.role === role) && (!onShift || r.on_shift))
  const max = Math.max(1, ...rows.map(r => r.patients))
  const avg = data?.average_on_shift

  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs value={role} onChange={setRole} tabs={ROLE_TABS.map(([value, label]) => ({ value, label }))} label="Role" />
        <label className="flex min-h-[44px] items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={onShift} onChange={e => setOnShift(e.target.checked)} />On shift now</label>
      </div>
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      {avg != null && <p className="text-xs text-slate-500">Doctors and nurses on shift have {avg} patients each on average. Bars in red are more than twice that.</p>}
      <Table head={['Staff', 'Patients', ['Seen today', 'hidden sm:table-cell'], 'Tasks', 'Shift']} empty={rows.length ? null : 'Nobody matches.'}>
        {rows.map(r => {
          const heavy = avg && r.patients > 2 * avg
          return (
            <tr key={r.user_id}>
              <td className="table-td"><span className="font-medium text-slate-900">{r.name}</span>
                <span className="block text-[10px] text-slate-400">{r.role.replace('_', ' ').toLowerCase()}{r.is_triage_lead ? ' · triage lead' : ''}</span></td>
              <td className="table-td">
                <div className="flex items-center gap-2">
                  <span className="w-6 text-right font-semibold tabular-nums">{r.patients}</span>
                  <span className="hidden h-2 w-24 overflow-hidden rounded-full bg-slate-100 sm:block" aria-hidden="true">
                    <span className={`block h-full rounded-full ${heavy ? 'bg-red-500' : 'bg-primary-500'}`} style={{ width: `${(100 * r.patients) / max}%` }} />
                  </span>
                </div>
              </td>
              <td className="table-td hidden tabular-nums sm:table-cell">{r.consultations_today || '—'}</td>
              <td className="table-td tabular-nums">{r.open_tasks || '—'}</td>
              <td className="table-td">
                {r.on_shift ? <Pill tone={r.clocked_in ? 'green' : 'amber'}>{r.clocked_in ? 'In' : 'Not in'}</Pill> : <span className="text-slate-400">Off</span>}
                {r.role === 'TRIAGE' && can('rota.manage') && (
                  <label className="mt-1 flex items-center gap-1.5 text-[11px] text-slate-500">
                    <input type="checkbox" checked={r.is_triage_lead} onChange={async e => {
                      if (await attempt(() => setTriageLead(r.user_id, e.target.checked), setActionError)) reload()
                    }} />Lead</label>
                )}
              </td>
            </tr>
          )
        })}
      </Table>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>Triage leads receive “patient waiting over 2 hours” alerts. With no lead set, every triage officer does.</span>
        {can('assignment.create') && <Link to="/admin/assignments" className="btn-secondary"><ClipboardList className="h-4 w-4" aria-hidden="true" />Rebalance assignments</Link>}
      </div>
    </div>
  )
}
