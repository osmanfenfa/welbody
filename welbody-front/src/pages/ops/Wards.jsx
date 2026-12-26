// Ward board: every bed at a glance, who is waiting for one, and who is ready to go home.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { BedDouble, ChevronRight, Home, Plus, Trash2 } from 'lucide-react'
import { addBeds, addWard, admitToBed, deleteWard, dischargeBed, getWardBoard, markReady, moveBed, setBedStatus } from '../../api/ops'
import { useAuth } from '../../contexts/AuthContext'
import { FormError } from '../../components/form'
import Modal from '../../components/Modal'
import { LoadError, MyPatientSelect, Pill, SectionTitle, Stat, Table } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { TriageChip } from '../../components/records/SectionCard'
import { attempt, useApi } from '../../utils/useApi'
import { fmtDate, fmtDateTime } from '../../utils/dates'

const STATUS_TONE = { Free: 'green', Occupied: 'blue', Cleaning: 'amber', Reserved: 'purple', 'Out of service': 'slate' }
const COLOUR_TEXT = { Red: 'text-red-600', Orange: 'text-orange-600', Yellow: 'text-yellow-700', Green: 'text-green-700' }

function since(v) {
  if (!v) return ''
  const d = Math.floor((Date.now() - new Date(String(v).endsWith('Z') || String(v).includes('+') ? v : `${v}Z`).getTime()) / 86400000)
  return d <= 0 ? 'today' : `${d} day${d === 1 ? '' : 's'}`
}

function PatientName({ p }) {
  if (!p) return <span className="text-slate-400">—</span>
  return p.can_open
    ? <Link to={`/patients/${p.patient_id}`} className="font-medium text-primary-700 hover:underline">{p.name}</Link>
    : <span className="font-medium text-slate-700">{p.name}</span>
}

function BedSheet({ bed, ward, board, waiting, onClose, onDone }) {
  const { can } = useAuth()
  const [error, setError] = useState('')
  const [patientId, setPatientId] = useState('')
  const [expected, setExpected] = useState(bed.expected_discharge || '')
  const [moveTo, setMoveTo] = useState('')
  const [outcome, setOutcome] = useState('Discharged')
  const run = async (fn) => { if (await attempt(fn, setError)) onDone() }
  const freeBeds = board.wards.flatMap(w => w.beds.filter(b => b.status === 'Free' && b.bed_id !== bed.bed_id).map(b => ({ ...b, ward: w.name })))
  const assign = can('bed.assign')

  return (
    <Modal open onClose={onClose} title={`${ward.name} · bed ${bed.label}`}>
      <div className="space-y-4">
        <FormError error={error} />
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Pill tone={STATUS_TONE[bed.status]}>{bed.status}</Pill>
          {bed.ready_to_go_home && <Pill tone="green"><Home className="h-3 w-3" aria-hidden="true" />Ready to go home</Pill>}
          {bed.patient && <span><PatientName p={bed.patient} /> · in bed {since(bed.occupied_since)}</span>}
        </div>

        {bed.status === 'Free' && assign && (
          <form className="space-y-3" onSubmit={e => { e.preventDefault(); run(() => admitToBed(bed.bed_id, { patient_id: patientId, expected_discharge: expected || undefined })) }}>
            <SectionTitle>Put a patient in this bed</SectionTitle>
            {waiting.length > 0 && (
              <div>
                <p className="label">Waiting for a bed</p>
                <div className="flex flex-wrap gap-1.5">
                  {waiting.filter(w => w.patient).map(w => (
                    <button key={w.encounter_id} type="button" onClick={() => setPatientId(w.patient.patient_id)} aria-pressed={patientId === w.patient.patient_id}
                      className={`inline-flex min-h-[40px] items-center gap-1.5 rounded-full px-3 text-sm ${patientId === w.patient.patient_id ? 'bg-primary-600 text-white' : 'bg-white ring-1 ring-slate-200'}`}>
                      {w.patient.name}{w.colour && <span className={`text-xs font-bold ${patientId === w.patient.patient_id ? '' : COLOUR_TEXT[w.colour] || ''}`}>{w.colour}</span>}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div><label className="label">Or choose a patient</label><MyPatientSelect value={patientId} onChange={setPatientId} /></div>
            <div><label className="label" htmlFor="bd-exp">Expected to go home (optional)</label><input id="bd-exp" type="date" className="input" value={expected} onChange={e => setExpected(e.target.value)} /></div>
            <button type="submit" className="btn-primary w-full justify-center" disabled={!patientId}><BedDouble className="h-4 w-4" aria-hidden="true" />Admit to bed {bed.label}</button>
          </form>
        )}

        {bed.status === 'Occupied' && (
          <div className="space-y-3">
            {can('bed.discharge') && bed.patient?.can_open && (
              <button type="button" className={bed.ready_to_go_home ? 'btn-secondary w-full justify-center' : 'btn-primary w-full justify-center'}
                onClick={() => run(() => markReady(bed.bed_id, !bed.ready_to_go_home))}>
                <Home className="h-4 w-4" aria-hidden="true" />{bed.ready_to_go_home ? 'Not ready to go home after all' : 'Medically ready to go home'}
              </button>
            )}
            {assign && (
              <>
                <form className="flex gap-2" onSubmit={e => { e.preventDefault(); run(() => dischargeBed(bed.bed_id, outcome)) }}>
                  <select className="input flex-1" value={outcome} onChange={e => setOutcome(e.target.value)} aria-label="Outcome">
                    <option value="Discharged">Went home</option><option value="Transferred">Transferred</option><option value="Referred">Referred</option>
                  </select>
                  <button type="submit" className="btn-secondary shrink-0">Free the bed</button>
                </form>
                <form className="flex gap-2" onSubmit={e => { e.preventDefault(); run(() => moveBed(bed.bed_id, moveTo)) }}>
                  <select className="input flex-1" value={moveTo} onChange={e => setMoveTo(e.target.value)} aria-label="Move to bed">
                    <option value="">Move to another bed…</option>
                    {freeBeds.map(b => <option key={b.bed_id} value={b.bed_id}>{b.ward} · bed {b.label}</option>)}
                  </select>
                  <button type="submit" className="btn-secondary shrink-0" disabled={!moveTo}>Move</button>
                </form>
              </>
            )}
            {bed.expected_discharge && <p className="text-xs text-slate-500">Expected to go home {fmtDate(bed.expected_discharge)}{bed.ready_marked_by ? ` · marked ready by ${bed.ready_marked_by}` : ''}</p>}
          </div>
        )}

        {bed.status !== 'Occupied' && assign && (
          <div>
            <p className="label">Bed status</p>
            <div className="grid grid-cols-2 gap-2">
              {['Free', 'Cleaning', 'Reserved', 'Out of service'].filter(s => s !== bed.status).map(s => (
                <button key={s} type="button" className="btn-secondary justify-center" onClick={() => run(() => setBedStatus(bed.bed_id, s))}>{s === 'Free' ? 'Clean and ready' : s}</button>
              ))}
            </div>
          </div>
        )}
      </div>
    </Modal>
  )
}

function WardForm({ onClose, onDone }) {
  const [form, setForm] = useState({ name: '', kind: '', beds: 10 })
  const [error, setError] = useState('')
  return (
    <Modal open onClose={onClose} title="Add a ward">
      <form className="space-y-3" onSubmit={async e => {
        e.preventDefault()
        if (await attempt(() => addWard({ ...form, beds: Number(form.beds) || 0, kind: form.kind || undefined }), setError)) onDone()
      }}>
        <FormError error={error} />
        <div><label className="label" htmlFor="wd-name">Ward name</label><input id="wd-name" className="input" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} required minLength={2} placeholder="e.g. Female medical" /></div>
        <div><label className="label" htmlFor="wd-kind">Type (optional)</label><input id="wd-kind" className="input" value={form.kind} onChange={e => setForm(f => ({ ...f, kind: e.target.value }))} placeholder="Medical, surgical, maternity, children…" /></div>
        <div><label className="label" htmlFor="wd-beds">Number of beds</label><input id="wd-beds" type="number" inputMode="numeric" min={0} max={200} className="input" value={form.beds} onChange={e => setForm(f => ({ ...f, beds: e.target.value }))} /></div>
        <p className="text-xs text-slate-500">Beds are numbered 1, 2, 3… You can add more later.</p>
        <button type="submit" className="btn-primary w-full justify-center">Add ward</button>
      </form>
    </Modal>
  )
}

export default function Wards() {
  const { can } = useAuth()
  const { data, error, loading, reload } = useApi(getWardBoard, 'board')
  const [open, setOpen] = useState(null)
  const [adding, setAdding] = useState(false)
  const [only, setOnly] = useState('')
  const [actionError, setActionError] = useState('')
  if (loading) return <PageLoader />
  if (!data) return <LoadError error={error} onRetry={reload} />
  const c = data.counts
  const waiting = data.waiting_for_admission || []
  const manage = can('ward.manage')
  const current = open && data.wards.flatMap(w => w.beds.map(b => ({ b, w }))).find(x => x.b.bed_id === open)

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <LoadError error={error} onRetry={reload} /><FormError error={actionError} />
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Free beds" value={`${c.Free} / ${data.total_beds}`} tone={c.Free ? 'green' : 'red'} />
        <Stat label="Cleaning" value={c.Cleaning} tone={c.Cleaning ? 'amber' : 'slate'} />
        <Stat label="Ready to go home" value={data.ready_to_go_home} tone="blue" />
        <Stat label="Waiting for a bed" value={waiting.length} tone={waiting.length ? 'red' : 'slate'} />
      </div>

      {waiting.length > 0 && (
        <section>
          <SectionTitle hint="Admitted but not yet in a bed. Open a free bed below to put them in it.">Waiting for a bed</SectionTitle>
          <Table step={5} head={['Patient', 'Triage', 'Waiting since']}>
            {waiting.map(w => (
              <tr key={w.encounter_id}>
                <td className="table-td"><PatientName p={w.patient} /></td>
                <td className="table-td"><TriageChip category={w.category} colour={w.colour} /><span className="block text-[10px] text-slate-400">{w.encounter_number || '—'}</span></td>
                <td className="table-td whitespace-nowrap text-slate-500">{fmtDateTime(w.since)}</td>
              </tr>
            ))}
          </Table>
        </section>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {['', 'Free', 'Occupied', 'Cleaning'].map(s => (
            <button key={s || 'all'} type="button" onClick={() => setOnly(s)} aria-pressed={only === s}
              className={`min-h-[40px] rounded-full px-3 text-sm font-medium ${only === s ? 'bg-primary-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{s || 'All beds'}</button>
          ))}
        </div>
        {manage && <button type="button" className="btn-primary" onClick={() => setAdding(true)}><Plus className="h-4 w-4" aria-hidden="true" />Add ward</button>}
      </div>

      {data.wards.length === 0 && <div className="card px-4 py-10 text-center text-sm text-slate-500"><BedDouble className="mx-auto mb-2 h-8 w-8 text-slate-300" aria-hidden="true" />{manage ? 'No wards yet. Add your first ward and its beds.' : 'The admin has not set up any wards yet.'}</div>}

      {data.wards.map(w => {
        const beds = w.beds.filter(b => !only || b.status === only)
        return (
          <section key={w.ward_id}>
            <SectionTitle hint={w.kind || undefined} action={
              <div className="flex items-center gap-2">
                <Pill tone={w.free ? 'green' : 'red'}>{w.free} free of {w.total}</Pill>
                {manage && (
                  <>
                    <button type="button" className="btn-ghost px-2 text-xs" onClick={async () => {
                      const n = Number(window.prompt(`How many beds to add to ${w.name}?`, '1'))
                      if (!n || n < 1) return
                      const last = Math.max(0, ...w.beds.map(b => Number(b.label) || 0))
                      if (await attempt(() => addBeds(w.ward_id, Array.from({ length: Math.min(n, 200) }, (_, i) => String(last + i + 1))), setActionError)) reload()
                    }}><Plus className="h-4 w-4" aria-hidden="true" />Beds</button>
                    <button type="button" className="btn-ghost px-2 text-red-600" aria-label={`Delete ${w.name}`} onClick={async () => {
                      if (window.confirm(`Delete ${w.name} and its beds? Only possible when no bed is occupied.`) && await attempt(() => deleteWard(w.ward_id), setActionError)) reload()
                    }}><Trash2 className="h-4 w-4" aria-hidden="true" /></button>
                  </>
                )}
              </div>
            }>{w.name}</SectionTitle>
            <Table key={only} step={3} head={[['Bed', 'w-12'], 'Patient', 'Status', ['In bed', 'hidden sm:table-cell'], ['', 'w-8']]} empty={beds.length ? null : 'No beds match.'}>
              {beds.map(b => (
                <tr key={b.bed_id} onClick={() => setOpen(b.bed_id)} className="cursor-pointer active:bg-slate-50">
                  <td className="table-td font-semibold tabular-nums text-slate-900">{b.label}</td>
                  <td className="table-td" onClick={e => e.stopPropagation()}>
                    <PatientName p={b.patient} />
                    {b.patient && <span className="block text-[10px] text-slate-400">{[b.patient.sex, b.patient.age != null ? `${b.patient.age}${(b.patient.age_unit || 'y')[0]}` : null].filter(Boolean).join(' · ')}</span>}
                  </td>
                  <td className="table-td">
                    <Pill tone={STATUS_TONE[b.status]}>{b.status}</Pill>
                    {b.ready_to_go_home && <Pill tone="green" className="ml-1"><Home className="h-3 w-3" aria-label="Ready to go home" /></Pill>}
                  </td>
                  <td className="table-td hidden text-slate-500 sm:table-cell">{b.status === 'Occupied' ? since(b.occupied_since) : ''}</td>
                  <td className="table-td"><button type="button" aria-label={`Bed ${b.label} actions`} className="btn-ghost -mr-2 px-2" onClick={e => { e.stopPropagation(); setOpen(b.bed_id) }}><ChevronRight className="h-4 w-4" aria-hidden="true" /></button></td>
                </tr>
              ))}
            </Table>
          </section>
        )
      })}

      {current && <BedSheet bed={current.b} ward={current.w} board={data} waiting={waiting} onClose={() => setOpen(null)} onDone={() => { setOpen(null); reload() }} />}
      {adding && <WardForm onClose={() => setAdding(false)} onDone={() => { setAdding(false); reload() }} />}
    </div>
  )
}
