import { useState, useEffect, useCallback } from 'react'
import { listPatients } from '../../api/patients'
import { getPatientMeds, dispensePrescription } from '../../api/pharmacy'
import Badge from '../../components/Badge'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { Search, CheckCircle, Pill } from 'lucide-react'

export default function Prescriptions() {
  const [patients, setPatients] = useState([])
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState(null)
  const [meds, setMeds] = useState([])
  const [loadingPatients, setLoadingPatients] = useState(true)
  const [loadingMeds, setLoadingMeds] = useState(false)
  const [dispensing, setDispensing] = useState(null)

  useEffect(() => {
    listPatients({ limit: 100 }).then(r => setPatients(r.data.patients || [])).finally(() => setLoadingPatients(false))
  }, [])

  const loadMeds = useCallback((patient) => {
    setSelected(patient)
    setLoadingMeds(true)
    getPatientMeds(patient.patient_id)
      .then(r => setMeds(r.data?.medications || r.data?.prescriptions || []))
      .finally(() => setLoadingMeds(false))
  }, [])

  const handleDispense = async (prescriptionId) => {
    setDispensing(prescriptionId)
    try { await dispensePrescription(prescriptionId); loadMeds(selected) }
    catch(e) { alert(e.response?.data?.detail || 'Dispense failed') }
    finally { setDispensing(null) }
  }

  const filtered = patients.filter(p =>
    `${p.first_name} ${p.last_name}`.toLowerCase().includes(search.toLowerCase()) ||
    p.patient_id.toLowerCase().includes(search.toLowerCase())
  )

  return (
    <div className="flex flex-col md:flex-row gap-4 h-full">
      {/* Patient list panel */}
      <div className="w-full md:w-72 shrink-0">
        <div className="relative mb-3">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search patients…" value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <div className="card overflow-hidden">
          {loadingPatients ? <PageLoader /> : (
            <div className="divide-y divide-slate-100 max-h-[70vh] overflow-y-auto">
              {filtered.length === 0 && <EmptyState title="No patients" />}
              {filtered.map(p => (
                <button key={p.patient_id} onClick={() => loadMeds(p)}
                  className={`w-full text-left px-4 py-3 transition-colors ${selected?.patient_id === p.patient_id ? 'bg-primary-50 border-r-2 border-primary-600' : 'hover:bg-slate-50'}`}>
                  <p className="text-sm font-medium text-slate-900">{p.first_name} {p.last_name}</p>
                  <p className="text-xs text-slate-400 font-mono">{p.patient_id}</p>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Prescriptions panel */}
      <div className="flex-1 min-w-0">
        {!selected ? (
          <div className="card h-48 flex items-center justify-center text-slate-400 text-sm">
            Select a patient to view prescriptions
          </div>
        ) : loadingMeds ? <PageLoader /> : (
          <div className="card overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h2 className="font-semibold text-slate-900">{selected.first_name} {selected.last_name}</h2>
                <p className="text-xs text-slate-400 font-mono">{selected.patient_id}</p>
              </div>
              <span className="text-xs text-slate-400">{meds.length} prescription{meds.length !== 1 ? 's' : ''}</span>
            </div>
            {meds.length === 0 ? <EmptyState title="No prescriptions for this patient" /> : (
              <div className="divide-y divide-slate-100">
                {meds.map((m, i) => (
                  <div key={i} className="px-5 py-4 flex items-start justify-between gap-4">
                    <div className="flex gap-3 min-w-0">
                      <div className="p-2 bg-primary-50 rounded-lg shrink-0 mt-0.5">
                        <Pill className="h-4 w-4 text-primary-600" />
                      </div>
                      <div className="min-w-0">
                        <p className="font-medium text-slate-900 text-sm">{m.medication_name}</p>
                        <p className="text-xs text-slate-500">{m.dose} · {m.route} · {m.frequency?.replace(/_/g,' ')}</p>
                        {m.duration && <p className="text-xs text-slate-400">Duration: {m.duration}</p>}
                        {m.special_instructions && <p className="text-xs text-slate-400">{m.special_instructions}</p>}
                        <p className="text-xs text-slate-300 mt-0.5">Dr. {m.doctor_name}</p>
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-2 shrink-0">
                      <Badge status={m.status} />
                      {(m.status === 'issued' || m.status === 'draft') && (
                        <button
                          onClick={() => handleDispense(m.prescription_id)}
                          disabled={dispensing === m.prescription_id}
                          className="btn-primary text-xs py-1.5"
                        >
                          <CheckCircle className="h-3 w-3" />
                          {dispensing === m.prescription_id ? 'Dispensing…' : 'Dispense'}
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
