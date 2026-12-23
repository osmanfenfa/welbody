import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search, Plus, UserRound, Printer } from 'lucide-react'
import { listPatients, getPatientCard } from '../../api/patients'
import { getDoctorPatients } from '../../api/doctors'
import { useT } from '../../i18n/I18nProvider'
import { fmtDate } from '../../utils/dates'
import { blobErrorMessage, openBlob } from '../../utils/files'
import Badge from '../../components/Badge'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { useAuth } from '../../contexts/AuthContext'
import { TriageChip } from '../../components/records/SectionCard'

const PAGE = 50

function NotInCare({ p, t }) {
  return p.access === 'restricted'
    ? <span className="ml-2"><Badge label={t('emergency.restricted')} color="gray" /></span>
    : null
}

export default function PatientsList() {
  const [patients, setPatients] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const navigate = useNavigate()
  const { hasRole, can } = useAuth()
  const { t } = useT()
  const canPrint = can('patient.card.print')
  const [printing, setPrinting] = useState(null)
  const [limit, setLimit] = useState(PAGE)
  // Triage: the waiting queue (open visits, most urgent first) or every patient.
  const [view, setView] = useState('queue')
  // Doctors list their own patients and the waiting queue; a search also finds others by name.
  const isDoctor = hasRole('DOCTOR', 'ATTENDING_DOCTOR')
  const open = (p) => navigate(`/patients/${p.patient_id}`)
  const onKey = (p) => (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(p) } }

  const printCard = async (e, patientId) => {
    e.stopPropagation()
    setPrinting(patientId)
    try { openBlob(await getPatientCard(patientId)) }
    catch (err) { alert(await blobErrorMessage(err, 'Could not create the ID card')) }
    finally { setPrinting(null) }
  }

  const queue = !isDoctor && view === 'queue' && !search
  const load = useCallback(() => {
    setLoading(true)
    ;(isDoctor ? getDoctorPatients : listPatients)({ limit, q: search || undefined, visit_status: queue ? 'open' : undefined })
      .then(r => { setPatients(r.data.patients || []); setTotal(r.data.total || 0) })
      .finally(() => setLoading(false))
  }, [search, limit, isDoctor, queue])

  useEffect(() => {
    const t = setTimeout(load, 300)
    return () => clearTimeout(t)
  }, [load])

  return (
    <div>
      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <label htmlFor="patient-search" className="sr-only">Search patients</label>
          <input id="patient-search" type="search" className="input pl-9" placeholder="Search patients by name or ID…" value={search} onChange={e => { setSearch(e.target.value); setLimit(PAGE) }} />
        </div>
        {!isDoctor && (
          <div role="group" aria-label="Which patients" className="flex shrink-0 rounded-lg border border-slate-200 bg-slate-50 p-0.5">
            {[['queue', 'Waiting'], ['all', 'All patients']].map(([v, label]) => (
              <button key={v} type="button" aria-pressed={view === v} onClick={() => { setView(v); setLimit(PAGE) }}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${view === v ? 'bg-white text-primary-700 shadow-sm ring-1 ring-slate-200' : 'text-slate-500'}`}>
                {label}
              </button>
            ))}
          </div>
        )}
        {hasRole('TRIAGE') && (
          <button onClick={() => navigate('/patients/register')} className="btn-primary shrink-0">
            <Plus className="h-4 w-4" /> Register Patient
          </button>
        )}
      </div>

      {loading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 text-xs text-slate-500">{queue ? `${total} waiting, most urgent first` : `${total} patients`}</div>
          {patients.length === 0 ? (
            <EmptyState
              title="No patients found"
              description="Register a new patient to get started"
              action={hasRole('TRIAGE') && (
                <button onClick={() => navigate('/patients/register')} className="btn-primary mt-2">
                  <Plus className="h-4 w-4" /> Register Patient
                </button>
              )}
            />
          ) : (
            <>
              {/* Desktop table */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full">
                  <thead className="bg-slate-50 border-b border-slate-100">
                    <tr>
                      <th className="table-th">Patient</th>
                      <th className="table-th">ID</th>
                      <th className="table-th">Triage</th>
                      <th className="table-th">Status</th>
                      <th className="table-th">Sex / age</th>
                      <th className="table-th">Registered</th>
                      {canPrint && <th className="table-th"></th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {patients.map(p => (
                      <tr key={p.patient_id} onClick={() => open(p)} onKeyDown={onKey(p)} tabIndex={0}
                        aria-label={`${p.first_name} ${p.last_name || ''}, ${p.patient_id}`}
                        className="hover:bg-slate-50 cursor-pointer transition-colors focus:outline-none focus-visible:bg-primary-50">
                        <td className="table-td">
                          <div className="flex items-center gap-3">
                            <div className="h-8 w-8 rounded-full bg-primary-100 flex items-center justify-center">
                              <UserRound className="h-4 w-4 text-primary-600" />
                            </div>
                            <span className="font-medium text-slate-900">{p.first_name} {p.last_name}</span>
                            <NotInCare p={p} t={t} />
                          </div>
                        </td>
                        <td className="table-td font-mono text-xs text-slate-500">{p.patient_id}</td>
                        <td className="table-td"><TriageChip category={p.latest_triage?.category} colour={p.latest_triage?.colour} />{!p.latest_triage?.category && '—'}</td>
                        <td className="table-td text-xs text-slate-600">{p.latest_triage?.status || '—'}</td>
                        <td className="table-td text-sm">{[p.gender, p.age != null ? `${p.age} ${(p.age_unit || 'years').toLowerCase()}` : p.date_of_birth].filter(Boolean).join(' · ') || '—'}</td>
                        <td className="table-td text-slate-400 text-xs">{fmtDate(p.created_at)}</td>
                        {canPrint && (
                          <td className="table-td text-right">
                            <button onClick={(e) => printCard(e, p.patient_id)} disabled={printing === p.patient_id} className="btn-ghost text-xs py-1 px-2">
                              <Printer className="h-3.5 w-3.5" />{printing === p.patient_id ? '…' : 'ID card'}
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile list */}
              <div className="md:hidden divide-y divide-slate-100">
                {patients.map(p => (
                  <div key={p.patient_id} onClick={() => open(p)} onKeyDown={onKey(p)} role="link" tabIndex={0}
                    className="px-4 py-3 flex items-center gap-3 cursor-pointer hover:bg-slate-50 active:bg-slate-100">
                    <div className="h-10 w-10 rounded-full bg-primary-100 flex items-center justify-center shrink-0">
                      <UserRound className="h-5 w-5 text-primary-600" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium text-slate-900">{p.first_name} {p.last_name}<NotInCare p={p} t={t} /></p>
                      <p className="text-xs text-slate-400">{p.patient_id} · {p.gender || 'Unknown'}{p.latest_triage?.status ? ` · ${p.latest_triage.status}` : ''}</p>
                      <div className="mt-1"><TriageChip category={p.latest_triage?.category} colour={p.latest_triage?.colour} /></div>
                    </div>
                    <span className="text-slate-300">›</span>
                  </div>
                ))}
              </div>
              {patients.length < total && (
                <div className="border-t border-slate-100 px-5 py-3 text-center">
                  <button type="button" className="btn-secondary" onClick={() => setLimit((l) => l + PAGE)}>
                    Show more ({patients.length} of {total})
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
