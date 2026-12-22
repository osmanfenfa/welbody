import { useEffect, useState } from 'react'
import { lookupPatients } from '../api/directory'

// Searchable patient dropdown backed by /directory/patients (names and IDs only).
export default function PatientPicker({ value, onChange, required = true }) {
  const [q, setQ] = useState('')
  const [patients, setPatients] = useState([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    let cancelled = false
    const t = setTimeout(() => {
      setLoading(true)
      lookupPatients({ q: q || undefined, limit: 50 })
        .then(r => { if (!cancelled) setPatients(r.data.patients || []) })
        .catch(() => { if (!cancelled) setPatients([]) })
        .finally(() => { if (!cancelled) setLoading(false) })
    }, 250)
    return () => { cancelled = true; clearTimeout(t) }
  }, [q])

  return (
    <div className="space-y-2">
      <input className="input" placeholder="Search by name, ID or phone…" value={q} onChange={e => setQ(e.target.value)} />
      <select className="input" value={value} onChange={e => onChange(e.target.value)} required={required}>
        <option value="">{loading ? 'Searching…' : patients.length ? 'Select patient' : 'No patients found'}</option>
        {patients.map(p => (
          <option key={p.patient_id} value={p.patient_id}>{p.name} ({p.patient_id})</option>
        ))}
      </select>
    </div>
  )
}
