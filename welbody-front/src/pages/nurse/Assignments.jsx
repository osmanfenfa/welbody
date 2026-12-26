import { useNavigate } from 'react-router-dom'
import { getMyAssignments } from '../../api/nursing'
import Badge from '../../components/Badge'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { ClipboardList, User } from 'lucide-react'
import { LoadError, SeeMore } from '../../components/ui'
import { usePages } from '../../utils/usePages'

export default function Assignments() {
  const navigate = useNavigate()
  const { rows: assignments, total, data, loading, error, more, reload } = usePages(async page => {
    const [list, active] = await Promise.all([getMyAssignments(page), getMyAssignments({ status_filter: 'active', limit: 1 })])
    return { rows: list.data?.assignments || [], total: list.data?.total || 0, active: active.data?.total || 0 }
  })

  if (loading) return <PageLoader />

  return (
    <div>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        <div className="card p-5 flex items-center gap-3">
          <div className="p-2.5 bg-green-50 rounded-xl"><ClipboardList className="h-5 w-5 text-green-600" /></div>
          <div><p className="text-xs text-slate-500">Active</p><p className="text-2xl font-bold">{data?.active ?? '—'}</p></div>
        </div>
        <div className="card p-5 flex items-center gap-3">
          <div className="p-2.5 bg-slate-50 rounded-xl"><User className="h-5 w-5 text-slate-600" /></div>
          <div><p className="text-xs text-slate-500">Total</p><p className="text-2xl font-bold">{total}</p></div>
        </div>
      </div>

      <LoadError error={error} onRetry={reload} />
      {assignments.length === 0 ? !error && (
        <div className="card"><EmptyState title="No assignments" description="You have no patient assignments yet." /></div>
      ) : (
        <div className="card overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 text-sm font-medium text-slate-700">Patient Assignments</div>
          <div className="divide-y divide-slate-100">
            {assignments.map(a => (
              <div key={a.assignment_id}
                onClick={() => navigate(`/patients/${a.patient_id}`)}
                className="px-5 py-4 flex items-center justify-between gap-4 cursor-pointer hover:bg-slate-50 transition-colors">
                <div className="min-w-0">
                  <p className="font-medium text-slate-900">{a.patient_id}</p>
                  <p className="text-sm text-slate-500 mt-0.5 truncate">{a.task_description || 'No task description'}</p>
                  {a.care_instructions && <p className="text-xs text-slate-400 mt-0.5 truncate">{a.care_instructions}</p>}
                  <p className="text-xs text-slate-400 mt-1">Assigned by: {a.assigning_doctor}</p>
                </div>
                <div className="flex flex-col items-end gap-2 shrink-0">
                  <Badge status={a.status} />
                  <Badge label={a.staff_role} color="blue" />
                </div>
              </div>
            ))}
          </div>
          <SeeMore {...more} />
        </div>
      )}
    </div>
  )
}
