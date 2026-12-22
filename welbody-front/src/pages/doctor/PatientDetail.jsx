import { useState, useEffect, useCallback, useMemo } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft, Plus, FileText, FlaskConical, Pill, UserRound, ClipboardList, Activity, Printer, FileDown } from 'lucide-react'
import {
  getDoctorPatient, listConsultations, listLabRequests, listLabResults, listPrescriptions, listAssignments,
  createConsultation, createLabRequest, createPrescription, getPatientReport,
} from '../../api/doctors'
import { getPatient, getPatientCard } from '../../api/patients'
import { getAssignedPatient } from '../../api/nursing'
import { listLabTests } from '../../api/labCatalog'
import { getFormulary } from '../../api/pharmacy'
import { createCareAssignment, setAssignmentStatus } from '../../api/assignments'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import AssignmentForm from '../../components/AssignmentForm'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { useAuth } from '../../contexts/AuthContext'
import { fmtDate, fmtDateTime } from '../../utils/dates'
import { blobErrorMessage, errorMessage, openBlob } from '../../utils/files'

const ALL_TABS = {
  overview:      { label: 'Overview',      icon: Activity },
  consultations: { label: 'Consultations', icon: FileText },
  lab:           { label: 'Lab',           icon: FlaskConical },
  prescriptions: { label: 'Prescriptions', icon: Pill },
  assignments:   { label: 'Care team',     icon: ClipboardList },
}

// What each role may see. The server enforces the same rules; this only hides
// tabs that would answer 403. Triage sees the triage record only.
function tabsFor(role) {
  if (role === 'DOCTOR' || role === 'ATTENDING_DOCTOR') return ['overview', 'consultations', 'lab', 'prescriptions', 'assignments']
  if (role === 'NURSE' || role === 'SURGEON') return ['overview', 'consultations', 'lab', 'assignments']
  return ['overview']
}

function parseVitals(v) {
  if (!v) return null
  if (typeof v === 'object') return v
  try { const parsed = JSON.parse(v); return typeof parsed === 'object' ? parsed : { value: v } } catch { return { value: v } }
}

function FormError({ error }) {
  return error ? <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p> : null
}

function ConsultationForm({ onSave, onCancel, saving, error }) {
  const [f, setF] = useState({ consultation_type: 'initial', chief_complaint: '', assessment: '', diagnosis: '', treatment_plan: '', care_notes: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <FormError error={error} />
      <div><label className="label">Type</label>
        <select className="input" value={f.consultation_type} onChange={set('consultation_type')}>
          <option value="initial">Initial</option><option value="follow_up">Follow-up</option>
          <option value="emergency">Emergency</option><option value="specialist">Specialist</option>
        </select>
      </div>
      <div><label className="label">Chief Complaint</label><textarea className="input" rows={2} value={f.chief_complaint} onChange={set('chief_complaint')} /></div>
      <div><label className="label">Assessment</label><textarea className="input" rows={2} value={f.assessment} onChange={set('assessment')} /></div>
      <div><label className="label">Diagnosis *</label><textarea className="input" rows={2} value={f.diagnosis} onChange={set('diagnosis')} required /></div>
      <div><label className="label">Treatment Plan</label><textarea className="input" rows={3} value={f.treatment_plan} onChange={set('treatment_plan')} /></div>
      <div><label className="label">Care Notes</label><textarea className="input" rows={2} value={f.care_notes} onChange={set('care_notes')} /></div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Saving…':'Save'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

function LabRequestForm({ onSave, onCancel, saving, error }) {
  const [catalog, setCatalog] = useState({ tests: [], categories: [] })
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [f, setF] = useState({ test_type_id: '', test_type: '', priority: 'routine', clinical_indication: '', test_description: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))

  useEffect(() => {
    listLabTests().then(r => setCatalog(r.data)).finally(() => setLoading(false))
  }, [])

  const visible = useMemo(() => {
    const q = search.trim().toLowerCase()
    return catalog.tests.filter(t => (!category || t.category === category) &&
      (!q || t.name.toLowerCase().includes(q) || t.code.toLowerCase().includes(q)))
  }, [catalog, search, category])
  const groups = useMemo(() => visible.reduce((acc, t) => { (acc[t.category] ||= []).push(t); return acc }, {}), [visible])
  const chosen = catalog.tests.find(t => String(t.id) === String(f.test_type_id))
  const other = f.test_type_id === 'other'

  const submit = (e) => {
    e.preventDefault()
    const { test_type_id, test_type, ...rest } = f
    onSave(other ? { ...rest, test_type } : { ...rest, test_type_id: Number(test_type_id) })
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError error={error} />
      <div>
        <label className="label">Test *</label>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-2 mb-2">
          <input className="input md:col-span-2" placeholder={`Search ${catalog.tests.length} tests by name or code…`} value={search} onChange={e => setSearch(e.target.value)} />
          <select className="input" value={category} onChange={e => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {catalog.categories.map(c => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        <select className="input" size={8} value={f.test_type_id} onChange={set('test_type_id')} required>
          {loading && <option disabled>Loading tests…</option>}
          {Object.entries(groups).map(([cat, tests]) => (
            <optgroup key={cat} label={cat}>
              {tests.map(t => <option key={t.id} value={t.id}>{t.name} ({t.code})</option>)}
            </optgroup>
          ))}
          <optgroup label="Not listed"><option value="other">Other test (type its name)…</option></optgroup>
        </select>
        {chosen && (
          <p className="text-xs text-slate-500 mt-1.5">
            {[chosen.specimen && `Specimen: ${chosen.specimen}`, chosen.reference_range && `Reference: ${chosen.reference_range}${chosen.unit ? ` ${chosen.unit}` : ''}`,
              chosen.turnaround_hours != null && `Usual turnaround: ${chosen.turnaround_hours} h`].filter(Boolean).join(' · ')}
          </p>
        )}
        {other && <input className="input mt-2" value={f.test_type} onChange={set('test_type')} required placeholder="Name of the test" />}
      </div>
      <div><label className="label">Priority</label>
        <select className="input" value={f.priority} onChange={set('priority')}>
          <option value="routine">Routine</option><option value="urgent">Urgent</option><option value="emergency">Emergency</option>
        </select>
      </div>
      <div><label className="label">Clinical Indication</label><textarea className="input" rows={2} value={f.clinical_indication} onChange={set('clinical_indication')} /></div>
      <div><label className="label">Notes for the lab</label><textarea className="input" rows={2} value={f.test_description} onChange={set('test_description')} /></div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Sending…':'Request test'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

function PrescriptionForm({ onSave, onCancel, saving, error }) {
  const [drugs, setDrugs] = useState([])
  const [f, setF] = useState({ medication_name:'', dose:'', route:'oral', frequency:'three_times_daily', duration:'', total_quantity:'', clinical_indication:'', special_instructions:'' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  useEffect(() => { getFormulary().then(r => setDrugs(r.data.drugs || [])).catch(() => {}) }, [])
  const match = drugs.find(d => d.name.toLowerCase() === f.medication_name.trim().toLowerCase())

  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <FormError error={error} />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label className="label">Medication *</label>
          <input className="input" list="formulary" value={f.medication_name} onChange={set('medication_name')} required placeholder="Start typing…" />
          <datalist id="formulary">
            {drugs.map(d => <option key={d.name} value={d.name}>{[d.strength, d.formulation, d.in_stock ? 'in stock' : 'out of stock'].filter(Boolean).join(' · ')}</option>)}
          </datalist>
          {f.medication_name && (
            <p className={`text-xs mt-1 ${match ? (match.in_stock ? 'text-green-600' : 'text-orange-600') : 'text-slate-400'}`}>
              {match ? (match.in_stock ? 'In the pharmacy stock' : 'Out of stock at the pharmacy') : 'Not in the pharmacy list: the pharmacist will have to source it'}
            </p>
          )}
        </div>
        <div><label className="label">Dose *</label><input className="input" value={f.dose} onChange={set('dose')} required placeholder="e.g. 500mg" /></div>
        <div><label className="label">Route</label>
          <select className="input" value={f.route} onChange={set('route')}>
            {['oral','intravenous','intramuscular','subcutaneous','topical','inhalation','sublingual','rectal'].map(r=><option key={r} value={r}>{r}</option>)}
          </select>
        </div>
        <div><label className="label">Frequency</label>
          <select className="input" value={f.frequency} onChange={set('frequency')}>
            {['once_daily','twice_daily','three_times_daily','four_times_daily','every_6_hours','every_8_hours','every_12_hours','as_needed'].map(r=><option key={r} value={r}>{r.replace(/_/g,' ')}</option>)}
          </select>
        </div>
        <div><label className="label">Duration</label><input className="input" value={f.duration} onChange={set('duration')} placeholder="e.g. 7 days" /></div>
        <div><label className="label">Quantity to dispense</label><input className="input" type="number" min="1" value={f.total_quantity} onChange={set('total_quantity')} placeholder="e.g. 21" /></div>
        <div className="md:col-span-2"><label className="label">Indication</label><input className="input" value={f.clinical_indication} onChange={set('clinical_indication')} /></div>
        <div className="md:col-span-2"><label className="label">Special Instructions</label><textarea className="input" rows={2} value={f.special_instructions} onChange={set('special_instructions')} /></div>
      </div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Saving…':'Prescribe'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

const MODAL_TITLES = { consultation: 'New Consultation', lab: 'Request Lab Test', prescription: 'New Prescription', assign: 'Assign Nurse or Surgeon' }

export default function PatientDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { user, can } = useAuth()
  const role = user?.role
  const isCareStaff = role === 'NURSE' || role === 'SURGEON'
  const tabs = tabsFor(role)

  const [record, setRecord] = useState(null) // nurse/surgeon: the whole assigned-patient payload
  const [patient, setPatient] = useState(null)
  const [triage, setTriage] = useState(null)
  const [tab, setTab] = useState('overview')
  const [data, setData] = useState({})
  const [loading, setLoading] = useState(true)
  const [tabLoading, setTabLoading] = useState(false)
  const [modal, setModal] = useState(null)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [busy, setBusy] = useState('')

  useEffect(() => {
    // Each role reads the patient through the endpoint its permissions allow.
    const fetch = (role === 'DOCTOR' || role === 'ATTENDING_DOCTOR') ? getDoctorPatient : isCareStaff ? getAssignedPatient : getPatient
    fetch(id)
      .then(r => {
        if (isCareStaff) {
          setRecord(r.data); setPatient(r.data.patient); setTriage(r.data.triage)
        } else {
          setPatient(r.data); setTriage(r.data.latest_triage)
        }
      })
      .catch(() => setPatient(null))
      .finally(() => setLoading(false))
  }, [id, role, isCareStaff])

  const loadTab = useCallback(async (t, force = false) => {
    if (t === 'overview' || isCareStaff) return // care staff data came with the record
    if (data[t] && !force) return
    setTabLoading(true)
    try {
      let value
      if (t === 'consultations') value = (await listConsultations(id)).data
      else if (t === 'lab') {
        const [req, res] = await Promise.all([listLabRequests(id), listLabResults(id)])
        value = { requests: req.data || [], results: res.data || [] }
      }
      else if (t === 'prescriptions') value = (await listPrescriptions(id)).data
      else if (t === 'assignments') value = (await listAssignments(id)).data
      setData(d => ({ ...d, [t]: value }))
    } finally { setTabLoading(false) }
  }, [id, data, isCareStaff])

  useEffect(() => { if (!loading) loadTab(tab) }, [tab, loading]) // eslint-disable-line react-hooks/exhaustive-deps

  const openModal = (m) => { setFormError(''); setModal(m) }

  const handleSave = async (formData) => {
    setSaving(true); setFormError('')
    try {
      if (modal === 'consultation') await createConsultation(id, formData)
      else if (modal === 'lab') await createLabRequest(id, formData)
      else if (modal === 'prescription') await createPrescription(id, formData)
      else if (modal === 'assign') await createCareAssignment({ ...formData, patient_id: id })
      const target = { consultation: 'consultations', lab: 'lab', prescription: 'prescriptions', assign: 'assignments' }[modal]
      setModal(null)
      setTab(target)
      loadTab(target, true)
    } catch (e) {
      setFormError(errorMessage(e, 'Could not save'))
    } finally { setSaving(false) }
  }

  const changeAssignment = async (assignmentId, status) => {
    if (status === 'cancelled' && !confirm('Cancel this assignment?')) return
    try { await setAssignmentStatus(assignmentId, status); loadTab('assignments', true) }
    catch (e) { alert(errorMessage(e, 'Update failed')) }
  }

  const pdf = async (kind) => {
    setBusy(kind)
    try { openBlob(kind === 'report' ? await getPatientReport(id) : await getPatientCard(id)) }
    catch (e) { alert(await blobErrorMessage(e, 'Could not create the PDF')) }
    finally { setBusy('') }
  }

  if (loading) return <PageLoader />
  if (!patient) return <div className="text-center text-slate-500 py-16">Patient not found, or you do not have access to this patient.</div>

  const isDoctor = role === 'DOCTOR'
  const tabData = isCareStaff ? {
    consultations: record?.consultations || [],
    lab: { requests: [], results: record?.lab_results || [] },
    assignments: record?.assignments || [],
  } : data

  return (
    <div>
      {/* Patient header */}
      <div className="flex items-start gap-4 mb-6">
        <button onClick={() => navigate(-1)} className="btn-ghost p-2 rounded-lg shrink-0 mt-0.5" aria-label="Back"><ArrowLeft className="h-5 w-5" /></button>
        <div className="card flex-1 p-5">
          <div className="flex flex-col sm:flex-row sm:items-center gap-4">
            <div className="flex items-center gap-4 flex-1 min-w-0">
              <div className="h-14 w-14 rounded-full bg-primary-100 flex items-center justify-center shrink-0">
                <UserRound className="h-7 w-7 text-primary-600" />
              </div>
              <div className="flex-1 min-w-0">
                <h2 className="text-lg font-bold text-slate-900">{patient.first_name} {patient.last_name}</h2>
                <div className="flex flex-wrap gap-3 mt-1 text-sm text-slate-500">
                  <span className="font-mono text-xs bg-slate-100 px-2 py-0.5 rounded">{patient.patient_id}</span>
                  {patient.gender && <span className="capitalize">{patient.gender}</span>}
                  {patient.date_of_birth && <span>DOB: {patient.date_of_birth}</span>}
                  {patient.phone && <span>{patient.phone}</span>}
                </div>
                {patient.allergies && <p className="mt-1 text-xs text-red-600 bg-red-50 px-2 py-0.5 rounded inline-block">⚠ Allergies: {patient.allergies}</p>}
              </div>
            </div>
            <div className="flex gap-2 shrink-0">
              {can('patient.card.print') && (
                <button onClick={() => pdf('card')} disabled={busy === 'card'} className="btn-secondary"><Printer className="h-4 w-4" />{busy === 'card' ? 'Preparing…' : 'Print ID card'}</button>
              )}
              {can('report.generate') && (
                <button onClick={() => pdf('report')} disabled={busy === 'report'} className="btn-secondary"><FileDown className="h-4 w-4" />{busy === 'report' ? 'Generating…' : 'Medical report'}</button>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Tabs */}
      {tabs.length > 1 && (
        <div className="flex gap-1 mb-4 border-b border-slate-200 overflow-x-auto">
          {tabs.map(key => {
            const { label, icon: Icon } = ALL_TABS[key]
            return (
              <button key={key} onClick={() => setTab(key)}
                className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium whitespace-nowrap border-b-2 transition-colors ${tab === key ? 'border-primary-600 text-primary-600' : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
                <Icon className="h-4 w-4" />{label}
              </button>
            )
          })}
        </div>
      )}

      {/* Tab actions */}
      {isDoctor && tab !== 'overview' && (
        <div className="flex justify-end mb-4">
          {tab === 'consultations' && <button onClick={() => openModal('consultation')} className="btn-primary"><Plus className="h-4 w-4" /> Add Consultation</button>}
          {tab === 'lab' && <button onClick={() => openModal('lab')} className="btn-primary"><Plus className="h-4 w-4" /> Request Lab Test</button>}
          {tab === 'prescriptions' && <button onClick={() => openModal('prescription')} className="btn-primary"><Plus className="h-4 w-4" /> Add Prescription</button>}
          {tab === 'assignments' && can('assignment.create') && <button onClick={() => openModal('assign')} className="btn-primary"><Plus className="h-4 w-4" /> Assign Nurse / Surgeon</button>}
        </div>
      )}

      {/* Tab content */}
      {tabLoading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          {tab === 'overview' && <TabOverview patient={patient} triage={triage} />}
          {tab === 'consultations' && <TabConsultations items={tabData.consultations || []} />}
          {tab === 'lab' && <TabLab requests={tabData.lab?.requests || []} results={tabData.lab?.results || []} />}
          {tab === 'prescriptions' && <TabPrescriptions items={tabData.prescriptions || []} />}
          {tab === 'assignments' && <TabAssignments items={tabData.assignments || []} canManage={can('assignment.create')} onChange={changeAssignment} />}
        </div>
      )}

      <Modal open={!!modal} onClose={() => setModal(null)} title={MODAL_TITLES[modal]} size="lg">
        {modal === 'consultation' && <ConsultationForm onSave={handleSave} onCancel={() => setModal(null)} saving={saving} error={formError} />}
        {modal === 'lab' && <LabRequestForm onSave={handleSave} onCancel={() => setModal(null)} saving={saving} error={formError} />}
        {modal === 'prescription' && <PrescriptionForm onSave={handleSave} onCancel={() => setModal(null)} saving={saving} error={formError} />}
        {modal === 'assign' && <AssignmentForm patientId={id} onSave={handleSave} onCancel={() => setModal(null)} saving={saving} error={formError} />}
      </Modal>
    </div>
  )
}

function Field({ label, children }) {
  return (
    <div>
      <p className="text-xs font-medium text-slate-400 uppercase tracking-wide">{label}</p>
      <p className="text-sm text-slate-800 mt-0.5 whitespace-pre-wrap">{children || '—'}</p>
    </div>
  )
}

function TabOverview({ patient, triage }) {
  const vitals = parseVitals(triage?.vital_signs)
  return (
    <div className="p-5 space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Field label="Address">{patient.address}</Field>
        <Field label="Phone">{patient.phone}</Field>
        <Field label="Registered">{patient.created_at ? fmtDate(patient.created_at) : null}</Field>
        <Field label="Notes">{patient.notes || patient.patient_notes}</Field>
      </div>
      <div>
        <div className="flex items-center gap-2 mb-3">
          <h3 className="font-semibold text-slate-900 text-sm">Latest triage</h3>
          {triage?.priority && <Badge status={triage.priority} />}
          {triage?.created_at && <span className="text-xs text-slate-400">{fmtDateTime(triage.created_at)}</span>}
        </div>
        {!triage ? <p className="text-sm text-slate-400">No triage recorded.</p> : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Field label="Complaints">{triage.complaints}</Field>
              <Field label="Triage notes">{triage.triage_notes}</Field>
              <Field label="Triage officer">{triage.officer_name || triage.nurse_name}</Field>
            </div>
            {vitals && (
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                {Object.entries(vitals).filter(([, v]) => v).map(([k, v]) => (
                  <div key={k} className="bg-slate-50 rounded-lg px-3 py-2">
                    <p className="text-xs text-slate-400 capitalize">{k.replace(/_/g, ' ')}</p>
                    <p className="text-sm font-semibold text-slate-800">{v}</p>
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

function TabConsultations({ items }) {
  if (!items.length) return <EmptyState title="No consultations yet" />
  return (
    <div className="divide-y divide-slate-100">
      {items.map((c, i) => (
        <div key={i} className="p-5">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div>
              <span className="font-medium text-slate-800">{c.doctor_name}</span>
              {c.consultation_type && <span className="text-xs text-slate-400 ml-2">{c.consultation_type?.replace('_',' ')}</span>}
            </div>
            <div className="flex gap-2 items-center">
              {c.status && <Badge status={c.status} />}<span className="text-xs text-slate-400">{fmtDate(c.consultation_date || c.created_at)}</span>
            </div>
          </div>
          {c.chief_complaint && <p className="text-sm text-slate-600 mb-1"><span className="font-medium">CC:</span> {c.chief_complaint}</p>}
          {c.diagnosis && <p className="text-sm text-slate-600 mb-1"><span className="font-medium">Dx:</span> {c.diagnosis}</p>}
          {c.treatment_plan && <p className="text-sm text-slate-500">{c.treatment_plan}</p>}
          {c.care_notes && <p className="text-xs text-slate-400 mt-1">{c.care_notes}</p>}
        </div>
      ))}
    </div>
  )
}

function TabLab({ requests, results }) {
  if (!requests.length && !results.length) return <EmptyState title="No lab activity yet" />
  return (
    <div>
      {requests.length > 0 && (
        <div>
          <p className="px-5 py-2 text-xs font-semibold text-slate-400 uppercase bg-slate-50 border-b border-slate-100">Requests</p>
          {requests.map((r, i) => (
            <div key={i} className="px-5 py-3 flex items-center justify-between border-b border-slate-100 last:border-0">
              <div>
                <p className="font-medium text-slate-800 text-sm">{r.test_type}{r.test_code && <span className="text-xs text-slate-400 font-mono ml-2">{r.test_code}</span>}</p>
                <p className="text-xs text-slate-400">{r.doctor_name} · {fmtDate(r.requested_date || r.created_at)}</p>
              </div>
              <div className="flex gap-2"><Badge status={r.priority} /><Badge status={r.status} /></div>
            </div>
          ))}
        </div>
      )}
      {results.length > 0 && (
        <div>
          <p className="px-5 py-2 text-xs font-semibold text-slate-400 uppercase bg-slate-50 border-b border-slate-100">Results</p>
          {results.map((r, i) => (
            <div key={i} className="px-5 py-3 border-b border-slate-100 last:border-0">
              <div className="flex items-center justify-between mb-1">
                <p className="font-medium text-slate-800 text-sm">{r.test_type}</p>
                {r.abnormal_flag && <Badge label={r.abnormal_flag} color={r.abnormal_flag === 'Normal' ? 'green' : 'red'} />}
              </div>
              {(r.result_numeric != null || r.result_data) && (
                <p className="text-sm text-slate-600">{r.result_numeric != null ? `${r.result_numeric} ${r.result_unit || ''}` : r.result_data}
                  {r.reference_range && <span className="text-xs text-slate-400 ml-2">(ref {r.reference_range})</span>}</p>
              )}
              {r.interpretation && <p className="text-xs text-slate-500 mt-1">{r.interpretation}</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function TabPrescriptions({ items }) {
  if (!items.length) return <EmptyState title="No prescriptions yet" />
  return (
    <div className="divide-y divide-slate-100">
      {items.map((p, i) => (
        <div key={i} className="px-5 py-3 flex items-start justify-between gap-2">
          <div>
            <p className="font-medium text-slate-800 text-sm">{p.medication_name}</p>
            <p className="text-xs text-slate-500">{p.dose} · {p.route} · {p.frequency?.replace(/_/g,' ')}{p.total_quantity ? ` · qty ${p.total_quantity}` : ''}</p>
            {p.duration && <p className="text-xs text-slate-400">Duration: {p.duration}</p>}
            <p className="text-xs text-slate-300">{fmtDate(p.prescribed_date)}{p.dispensed_date ? ` · dispensed ${fmtDate(p.dispensed_date)}` : ''}</p>
          </div>
          <Badge status={p.status} />
        </div>
      ))}
    </div>
  )
}

function TabAssignments({ items, canManage, onChange }) {
  if (!items.length) return <EmptyState title="No nurse or surgeon assigned yet" />
  return (
    <div className="divide-y divide-slate-100">
      {items.map((a) => (
        <div key={a.assignment_id} className="px-5 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="font-medium text-slate-800 text-sm">{a.staff_name} <span className="text-xs text-slate-400 capitalize">· {a.staff_role}</span></p>
            {a.task_description && <p className="text-xs text-slate-500">{a.task_description}</p>}
            {a.care_instructions && <p className="text-xs text-slate-400">{a.care_instructions}</p>}
            {a.assigning_doctor && <p className="text-xs text-slate-300">Assigned by {a.assigning_doctor}{a.assigned_date ? ` · ${fmtDate(a.assigned_date)}` : ''}</p>}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Badge status={a.status} />
            {canManage && (a.status === 'active' || a.status === 'pending') && (
              <>
                <button onClick={() => onChange(a.assignment_id, 'completed')} className="text-xs py-1.5 px-2.5 rounded-lg font-medium text-primary-600 bg-primary-50 hover:bg-primary-100">Complete</button>
                <button onClick={() => onChange(a.assignment_id, 'cancelled')} className="text-xs py-1.5 px-2.5 rounded-lg font-medium text-red-600 bg-red-50 hover:bg-red-100">Cancel</button>
              </>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
