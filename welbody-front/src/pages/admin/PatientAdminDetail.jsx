import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, UserRound } from 'lucide-react'
import { adminGetPatient, saveSection } from '../../api/records'
import { PageLoader } from '../../components/LoadingSpinner'
import Badge from '../../components/Badge'
import SectionCard from '../../components/records/SectionCard'
import { useForms } from '../../components/records/logic'
import { errorMessage } from '../../utils/files'
import { fmtDateTime } from '../../utils/dates'
import { Paged } from '../../components/ui'

const ROLE_COLOUR = { Triage: 'yellow', Doctor: 'blue', 'Attending doctor': 'blue', Nurse: 'teal', Surgeon: 'orange', 'Lab technician': 'purple', Pharmacist: 'green', Admin: 'gray' }

export default function PatientAdminDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const forms = useForms()
  const [version, setVersion] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: '' })
  const key = `${id}:${version}`

  useEffect(() => {
    let live = true
    adminGetPatient(id)
      .then(r => { if (live) setResult({ key, data: r.data, error: '' }) })
      .catch(e => { if (live) setResult({ key, data: null, error: errorMessage(e, 'Patient not found') }) })
    return () => { live = false }
  }, [id, key])

  const sections = useMemo(() => Object.fromEntries((forms?.sections || []).map(s => [s.key, s])), [forms])
  const rec = result.data
  if (result.error) return <p className="py-16 text-center text-slate-500">{result.error}</p>
  if (!rec || !forms) return <PageLoader />
  const canEdit = new Set(rec.can_edit)
  const p = rec.patient

  return (
    <div className="space-y-6">
      <div className="flex items-start gap-4">
        <button onClick={() => navigate(-1)} className="btn-ghost mt-0.5 rounded-lg p-2" aria-label="Back"><ArrowLeft className="h-5 w-5" /></button>
        <div className="card flex flex-1 items-center gap-4 p-5">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary-100"><UserRound className="h-6 w-6 text-primary-600" aria-hidden="true" /></div>
          <div className="min-w-0">
            <h2 className="text-lg font-bold text-slate-900">{p.name}</h2>
            <p className="text-sm text-slate-500">
              <span className="font-mono text-xs">{p.patient_id}</span>
              {p.hospital_number && <> · <span className="font-mono text-xs">{p.hospital_number}</span></>}
              {p.sex && <> · {p.sex}</>}{p.registered_by && <> · registered by {p.registered_by}</>} · {fmtDateTime(p.created_at)}
            </p>
          </div>
        </div>
      </div>

      <div className="space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Identity, contacts and payment</h2>
        {['identification', 'next_of_kin', 'administrative'].filter(k => sections[k]).map(k => (
          <SectionCard key={`${k}-${version}`} section={sections[k]} payload={rec.sections[k]} canEdit={canEdit.has(k)}
            defaultOpen={k === 'administrative'}
            onSave={async (answers) => { await saveSection(id, k, answers); setVersion(v => v + 1) }} />
        ))}
      </div>

      <section className="card overflow-hidden" aria-labelledby="visits">
        <h2 id="visits" className="border-b border-slate-100 px-5 py-3 text-sm font-semibold text-slate-900">Visits</h2>
        {!rec.encounters.length ? <p className="px-5 py-4 text-sm text-slate-400">No visits.</p> : (
          <table className="w-full">
            <thead className="bg-slate-50"><tr>
              <th className="table-th">Visit</th><th className="table-th">Arrived</th><th className="table-th">Status</th><th className="table-th">Disposition</th>
            </tr></thead>
            <Paged as="tbody" cols={4} className="divide-y divide-slate-100">
              {rec.encounters.map(e => (
                <tr key={e.encounter_id}>
                  <td className="table-td font-mono text-xs">{e.encounter_number}</td>
                  <td className="table-td text-sm">{fmtDateTime(e.created_at)}</td>
                  <td className="table-td text-sm">{e.status}</td>
                  <td className="table-td text-sm">{e.disposition || '—'}</td>
                </tr>
              ))}
            </Paged>
          </table>
        )}
      </section>

      <section className="card overflow-hidden" aria-labelledby="staff">
        <h2 id="staff" className="border-b border-slate-100 px-5 py-3 text-sm font-semibold text-slate-900">
          Staff involved <span className="font-normal text-slate-500">· registered, treated, tested, dispensed</span>
        </h2>
        {!rec.staff.length ? <p className="px-5 py-4 text-sm text-slate-400">No staff recorded yet.</p> : (
          <Paged as="ul" className="divide-y divide-slate-100">
            {rec.staff.map(person => (
              <li key={`${person.name}-${person.role}`} className="px-5 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-900">{person.name}</span>
                  <Badge label={person.role} color={ROLE_COLOUR[person.role] || 'gray'} />
                </div>
                <Paged as="ul" step={5} className="mt-1 space-y-0.5">
                  {person.actions.map((a, i) => (
                    <li key={i} className="text-xs text-slate-600">{a.action}<span className="text-slate-400"> · {a.at ? fmtDateTime(a.at) : '—'}</span></li>
                  ))}
                </Paged>
              </li>
            ))}
          </Paged>
        )}
      </section>
    </div>
  )
}
