import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search } from 'lucide-react'
import { adminListPatients } from '../../api/records'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { fmtDate } from '../../utils/dates'

const PAGE = 50

// Admin: patients' identity, contacts, payment and the staff who worked on them.
// Clinical notes stay with clinical staff.
export default function AdminPatients() {
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const [result, setResult] = useState({ key: null, patients: [], total: 0 })
  const key = `${search}|${limit}`

  useEffect(() => {
    let live = true
    const timer = setTimeout(() => {
      adminListPatients({ q: search || undefined, limit })
        .then(r => { if (live) setResult({ key, patients: r.data.patients, total: r.data.total }) })
        .catch(() => { if (live) setResult({ key, patients: [], total: 0 }) })
    }, 300)
    return () => { live = false; clearTimeout(timer) }
  }, [search, limit, key])

  const loading = result.key !== key && !result.patients.length
  return (
    <div>
      <div className="relative mb-6">
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
        <label htmlFor="admin-patient-search" className="sr-only">Search patients</label>
        <input id="admin-patient-search" type="search" className="input pl-9" placeholder="Name, patient ID, hospital or card number, phone…"
          value={search} onChange={e => { setSearch(e.target.value); setLimit(PAGE) }} />
      </div>
      {loading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          <div className="border-b border-slate-100 px-5 py-3 text-xs text-slate-500">{result.total} patients</div>
          {!result.patients.length ? <EmptyState title="No patients found" /> : (
            <ul className="divide-y divide-slate-100">
              {result.patients.map(p => (
                <li key={p.patient_id}>
                  <button type="button" onClick={() => navigate(`/admin/patients/${p.patient_id}`)}
                    className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3 text-left hover:bg-slate-50">
                    <span className="min-w-[12rem] flex-1 font-medium text-slate-900">{p.name}</span>
                    <span className="font-mono text-xs text-slate-500">{p.patient_id}</span>
                    {p.hospital_number && <span className="font-mono text-xs text-slate-500">{p.hospital_number}</span>}
                    <span className="text-xs text-slate-500">{p.last_visit?.status || '—'}</span>
                    <span className="text-xs text-slate-400">{fmtDate(p.created_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {result.patients.length < result.total && (
            <div className="border-t border-slate-100 px-5 py-3 text-center">
              <button type="button" className="btn-secondary" onClick={() => setLimit(l => l + PAGE)}>
                Show more ({result.patients.length} of {result.total})
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
