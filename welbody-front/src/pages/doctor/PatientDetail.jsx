import { useState, useEffect, useCallback, useMemo } from 'react'
import { Link, useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Plus, FileText, FlaskConical, Pill, UserRound, ClipboardList, Activity, Printer, FileDown, Search, X, FileJson, Siren, NotebookPen, Paperclip, AlarmClock, ArrowRightLeft } from 'lucide-react'
import {
  getDoctorPatient, listConsultations, listLabRequests, listLabResults, listPrescriptions, listAssignments,
  createConsultation, createLabRequests, createPrescription, checkPrescription, getPatientReport, exportFhir,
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
import { Field as FormField, FormActions, FormError, FormGrid, Segmented } from '../../components/form'
import EmergencyAccess from '../../components/EmergencyAccess'
import RecordPanel from '../../components/records/RecordPanel'
import DocumentsPanel from '../../components/records/DocumentsPanel'
import FreeCarePanel from '../../components/FreeCarePanel'
import { TriageChip } from '../../components/records/SectionCard'
import { useT } from '../../i18n/I18nProvider'
import { useAuth } from '../../contexts/AuthContext'
import { fmtDate, fmtDateTime } from '../../utils/dates'
import { blobErrorMessage, downloadBlob, errorMessage, openBlob } from '../../utils/files'
import { Paged } from '../../components/ui'

const ALL_TABS = {
  overview:      { label: 'Overview',      icon: Activity },
  record:        { label: 'Record',        icon: NotebookPen },
  consultations: { label: 'Consultations', icon: FileText },
  lab:           { label: 'Lab',           icon: FlaskConical },
  prescriptions: { label: 'Prescriptions', icon: Pill },
  assignments:   { label: 'Care team',     icon: ClipboardList },
  documents:     { label: 'Documents',     icon: Paperclip },
}

// What each role may see. The server enforces the same rules; this only hides
// tabs that would answer 403. Triage works in the record (registration, triage, follow-up).
function tabsFor(role) {
  if (role === 'DOCTOR' || role === 'ATTENDING_DOCTOR') return ['overview', 'record', 'consultations', 'lab', 'prescriptions', 'assignments', 'documents']
  if (role === 'NURSE' || role === 'SURGEON') return ['overview', 'consultations', 'lab', 'assignments']
  if (role === 'TRIAGE') return ['record', 'overview', 'documents']
  return ['overview']
}

function parseVitals(v) {
  if (!v) return null
  if (typeof v === 'object') return v
  try { const parsed = JSON.parse(v); return typeof parsed === 'object' ? parsed : { value: v } } catch { return { value: v } }
}

const PRIORITIES = [{ value: 'routine', label: 'Routine' }, { value: 'urgent', label: 'Urgent' }, { value: 'emergency', label: 'Emergency' }]

function ConsultationForm({ onSave, onCancel, saving, error }) {
  const [f, setF] = useState({ consultation_type: 'initial', chief_complaint: '', assessment: '', diagnosis: '', treatment_plan: '', care_notes: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <FormError error={error} />
      <Segmented value={f.consultation_type} onChange={v => setF(p => ({ ...p, consultation_type: v }))} size="sm"
        options={[{ value: 'initial', label: 'Initial' }, { value: 'follow_up', label: 'Follow-up' }, { value: 'emergency', label: 'Emergency' }, { value: 'specialist', label: 'Specialist' }]} />
      <FormGrid>
        <FormField label="Complaint"><textarea className="input" rows={2} value={f.chief_complaint} onChange={set('chief_complaint')} /></FormField>
        <FormField label="Assessment"><textarea className="input" rows={2} value={f.assessment} onChange={set('assessment')} /></FormField>
        <FormField label="Diagnosis" required full><input className="input" value={f.diagnosis} onChange={set('diagnosis')} required /></FormField>
        <FormField label="Treatment plan"><textarea className="input" rows={3} value={f.treatment_plan} onChange={set('treatment_plan')} /></FormField>
        <FormField label="Notes"><textarea className="input" rows={3} value={f.care_notes} onChange={set('care_notes')} /></FormField>
      </FormGrid>
      <FormActions saving={saving} onCancel={onCancel} />
    </form>
  )
}

// Doctors tick as many tests as they need; one lab request is created per test.
function LabRequestForm({ onSave, onCancel, saving, error }) {
  const [catalog, setCatalog] = useState({ tests: [], categories: [] })
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [picked, setPicked] = useState([])   // catalog test ids, in the order ticked
  const [others, setOthers] = useState([])   // free-text tests not in the catalog
  const [otherText, setOtherText] = useState('')
  const [priority, setPriority] = useState('routine')
  const [indication, setIndication] = useState('')
  const [localError, setLocalError] = useState('')

  useEffect(() => {
    listLabTests().then(r => setCatalog(r.data)).finally(() => setLoading(false))
  }, [])

  const byId = useMemo(() => Object.fromEntries(catalog.tests.map(t => [t.id, t])), [catalog])
  const visible = useMemo(() => {
    const q = search.trim().toLowerCase()
    return catalog.tests.filter(t => (!category || t.category === category) &&
      (!q || t.name.toLowerCase().includes(q) || t.code.toLowerCase().includes(q)))
  }, [catalog, search, category])
  const groups = useMemo(() => visible.reduce((acc, t) => { (acc[t.category] ||= []).push(t); return acc }, {}), [visible])

  const toggle = (id) => setPicked(p => (p.includes(id) ? p.filter(x => x !== id) : [...p, id]))
  const addOther = () => {
    const name = otherText.trim()
    if (name && !others.includes(name)) setOthers(o => [...o, name])
    setOtherText('')
  }
  const count = picked.length + others.length

  const submit = (e) => {
    e.preventDefault()
    if (!count) { setLocalError('Tick at least one test.'); return }
    setLocalError('')
    onSave({ test_type_ids: picked, other_tests: others, priority, clinical_indication: indication || null })
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError error={localError || error} />

      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search tests" value={search} onChange={e => setSearch(e.target.value)} autoFocus />
        </div>
        <select className="input w-40" value={category} onChange={e => setCategory(e.target.value)} aria-label="Category">
          <option value="">All</option>
          {catalog.categories.map(c => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>

      <div className="max-h-60 overflow-y-auto rounded-lg border border-slate-200">
        {loading && <p className="px-3 py-6 text-center text-sm text-slate-400">Loading…</p>}
        {!loading && !visible.length && <p className="px-3 py-6 text-center text-sm text-slate-400">No match</p>}
        {Object.entries(groups).map(([cat, tests]) => (
          <div key={cat}>
            <p className="sticky top-0 z-10 bg-slate-50 px-3 py-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{cat}</p>
            {tests.map(t => (
              <label key={t.id} className={`flex cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-slate-50 ${picked.includes(t.id) ? 'bg-primary-50/60' : ''}`}>
                <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-primary-600" checked={picked.includes(t.id)} onChange={() => toggle(t.id)} />
                <span className="flex-1 text-slate-800">{t.name}</span>
                <span className="font-mono text-xs text-slate-400">{t.code}</span>
              </label>
            ))}
          </div>
        ))}
      </div>

      <div className="flex gap-2">
        <input className="input" placeholder="Other test (not listed)" value={otherText} onChange={e => setOtherText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addOther() } }} />
        <button type="button" onClick={addOther} disabled={!otherText.trim()} className="btn-secondary shrink-0">Add</button>
      </div>

      {count > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {picked.map(id => byId[id] && (
            <span key={id} className="inline-flex items-center gap-1 rounded-full bg-primary-50 py-1 pl-2.5 pr-1 text-xs font-medium text-primary-700">
              {byId[id].name}
              <button type="button" onClick={() => toggle(id)} className="rounded-full p-0.5 hover:bg-primary-100" aria-label={`Remove ${byId[id].name}`}><X className="h-3 w-3" /></button>
            </span>
          ))}
          {others.map(name => (
            <span key={name} className="inline-flex items-center gap-1 rounded-full bg-slate-100 py-1 pl-2.5 pr-1 text-xs font-medium text-slate-700">
              {name}
              <button type="button" onClick={() => setOthers(o => o.filter(x => x !== name))} className="rounded-full p-0.5 hover:bg-slate-200" aria-label={`Remove ${name}`}><X className="h-3 w-3" /></button>
            </span>
          ))}
        </div>
      )}

      <FormGrid>
        <FormField label="Priority"><Segmented options={PRIORITIES} value={priority} onChange={setPriority} size="sm" /></FormField>
        <FormField label="Indication"><input className="input" value={indication} onChange={e => setIndication(e.target.value)} placeholder="e.g. fever 3 days" /></FormField>
      </FormGrid>
      <FormActions saving={saving} onCancel={onCancel} disabled={!count} savingLabel="Sending…"
        label={count ? `Request ${count} test${count === 1 ? '' : 's'}` : 'Request tests'} />
    </form>
  )
}

const ROUTES = ['oral', 'intravenous', 'intramuscular', 'subcutaneous', 'topical', 'inhalation', 'sublingual', 'rectal']
const FREQUENCIES = ['once_daily', 'twice_daily', 'three_times_daily', 'four_times_daily', 'every_6_hours', 'every_8_hours', 'every_12_hours', 'as_needed']

function PrescriptionForm({ patientId, onSave, onCancel, saving, error }) {
  const [drugs, setDrugs] = useState([])
  const [f, setF] = useState({ medication_name: '', dose: '', route: 'oral', frequency: 'three_times_daily', duration: '', total_quantity: '', clinical_indication: '', special_instructions: '' })
  const [safety, setSafety] = useState({ name: '', warnings: [] })
  const [reason, setReason] = useState('')
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  useEffect(() => { getFormulary().then(r => setDrugs(r.data.drugs || [])).catch(() => {}) }, [])
  const match = drugs.find(d => d.name.toLowerCase() === f.medication_name.trim().toLowerCase())
  const stock = !f.medication_name ? null : match ? (match.in_stock ? ['In stock', 'text-green-600'] : ['Out of stock', 'text-orange-600']) : ['Not stocked', 'text-slate-400']

  // Allergy and interaction check as the medicine is chosen (a short pause after typing).
  const name = f.medication_name.trim()
  useEffect(() => {
    if (name.length < 3) return undefined
    let live = true
    const timer = setTimeout(() => {
      checkPrescription(patientId, { medication_name: name, drug_generic_name: match?.generic_name || undefined })
        .then(r => { if (live) setSafety({ name, warnings: r.data.warnings || [] }) })
        .catch(() => {})
    }, 450)
    return () => { live = false; clearTimeout(timer) }
  }, [patientId, name, match?.generic_name])
  const warnings = safety.name === name ? safety.warnings : []
  const serious = warnings.some(w => w.severity === 'high')

  return (
    <form onSubmit={e => { e.preventDefault(); const body = { ...f, drug_generic_name: match?.generic_name || undefined }; onSave(serious ? { ...body, override_reason: reason } : body) }} className="space-y-4">
      <FormError error={error} />
      <FormGrid>
        <FormField label="Medication" required full>
          <div className="relative">
            <input className="input pr-24" list="formulary" value={f.medication_name} onChange={set('medication_name')} required placeholder="Start typing" autoFocus />
            {stock && <span className={`absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium ${stock[1]}`}>{stock[0]}</span>}
          </div>
          <datalist id="formulary">
            {drugs.map(d => <option key={d.name} value={d.name}>{[d.strength, d.formulation].filter(Boolean).join(' · ')}</option>)}
          </datalist>
          {warnings.length > 0 && (
            <ul className="mt-2 space-y-1" aria-live="polite">
              {warnings.map((w, i) => (
                <li key={i} className={`flex items-start gap-1.5 text-sm ${w.severity === 'high' ? 'font-bold text-red-600' : 'font-medium text-amber-700'}`}>
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{w.kind === 'allergy' ? 'Allergy' : w.kind === 'interaction' ? 'Interaction' : 'Duplicate'}: {w.message}</span>
                </li>
              ))}
            </ul>
          )}
        </FormField>
        {serious && (
          <FormField label="Reason for prescribing despite the warning" required full>
            <textarea className="input min-h-[4rem]" value={reason} onChange={e => setReason(e.target.value)} required minLength={5}
              placeholder="e.g. allergy was a mild rash in childhood; benefit outweighs risk; patient monitored" />
          </FormField>
        )}
        <FormField label="Dose" required><input className="input" value={f.dose} onChange={set('dose')} required placeholder="500mg" /></FormField>
        <FormField label="Route">
          <select className="input capitalize" value={f.route} onChange={set('route')}>{ROUTES.map(r => <option key={r} value={r}>{r}</option>)}</select>
        </FormField>
        <FormField label="Frequency">
          <select className="input" value={f.frequency} onChange={set('frequency')}>{FREQUENCIES.map(r => <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>)}</select>
        </FormField>
        <FormField label="Duration"><input className="input" value={f.duration} onChange={set('duration')} placeholder="7 days" /></FormField>
        <FormField label="Quantity"><input className="input" type="number" inputMode="numeric" min="1" value={f.total_quantity} onChange={set('total_quantity')} placeholder="21" /></FormField>
        <FormField label="Indication"><input className="input" value={f.clinical_indication} onChange={set('clinical_indication')} /></FormField>
        <FormField label="Instructions" full><input className="input" value={f.special_instructions} onChange={set('special_instructions')} placeholder="e.g. after meals" /></FormField>
      </FormGrid>
      <FormActions saving={saving} onCancel={onCancel} label={serious ? 'Prescribe anyway' : 'Prescribe'} />
    </form>
  )
}

const MODAL_TITLES = { consultation: 'New consultation', lab: 'Request lab tests', prescription: 'New prescription', assign: 'Assign nurse or surgeon' }

export default function PatientDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { user, can } = useAuth()
  const { t } = useT()
  const role = user?.role
  const isCareStaff = role === 'NURSE' || role === 'SURGEON'
  const tabs = tabsFor(role)
  const [params, setParams] = useSearchParams()

  const [record, setRecord] = useState(null) // nurse/surgeon: the whole assigned-patient payload
  const [patient, setPatient] = useState(null)
  const [triage, setTriage] = useState(null)
  const [tab, setTabState] = useState(() => (tabs.includes(params.get('tab')) ? params.get('tab') : tabs[0]))
  const setTab = (t) => { setTabState(t); setParams(t === tabs[0] ? {} : { tab: t }, { replace: true }) }
  const [data, setData] = useState({})
  const [loading, setLoading] = useState(true)
  const [tabLoading, setTabLoading] = useState(false)
  const [modal, setModal] = useState(null)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [busy, setBusy] = useState('')
  // 403 care_team_only: the patient is not in this doctor's care (emergency access possible).
  const [denied, setDenied] = useState(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    // Each role reads the patient through the endpoint its permissions allow.
    const fetch = (role === 'DOCTOR' || role === 'ATTENDING_DOCTOR') ? getDoctorPatient : isCareStaff ? getAssignedPatient : getPatient
    fetch(id)
      .then(r => {
        setDenied(null)
        if (isCareStaff) {
          setRecord(r.data); setPatient(r.data.patient); setTriage(r.data.triage)
        } else {
          setPatient(r.data); setTriage(r.data.latest_triage)
        }
      })
      .catch((err) => {
        const detail = err.response?.data?.detail
        setDenied(err.response?.status === 403 && detail?.code === 'care_team_only' ? detail : null)
        setPatient(null)
      })
      .finally(() => setLoading(false))
  }, [id, role, isCareStaff, version])

  const loadTab = useCallback(async (t, force = false) => {
    if (['overview', 'record', 'documents'].includes(t) || isCareStaff) return // loaded by their own panels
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
      else if (modal === 'lab') await createLabRequests(id, formData)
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

  const fhir = async () => {
    setBusy('fhir')
    try { downloadBlob(await exportFhir(id), `${id}-fhir.json`) }
    catch (e) { alert(await blobErrorMessage(e, 'Could not export')) }
    finally { setBusy('') }
  }

  if (loading) return <PageLoader />
  if (denied) return <EmergencyAccess denied={denied} onGranted={() => { setLoading(true); setVersion(v => v + 1) }} />
  if (!patient) return <div className="text-center text-slate-500 py-16">Patient not found, or you do not have access to this patient.</div>

  // Doctors and attending doctors: the buttons follow what the role may do.
  const isDoctor = role === 'DOCTOR' || role === 'ATTENDING_DOCTOR'
  const tabData = isCareStaff ? {
    consultations: record?.consultations || [],
    lab: { requests: [], results: record?.lab_results || [] },
    assignments: record?.assignments || [],
  } : data

  return (
    <div>
      {patient.access === 'emergency' && (
        <div role="status" className="mb-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          <Siren className="h-4 w-4" aria-hidden="true" />{t('emergency.active', { time: fmtDateTime(patient.emergency_access_until) })}
        </div>
      )}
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
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-bold text-slate-900">{[patient.first_name, patient.middle_name, patient.last_name].filter(Boolean).join(' ')}</h2>
                  <TriageChip category={triage?.category} colour={triage?.colour} />
                  {triage?.status && <span className="text-xs text-slate-500">{triage.status}</span>}
                </div>
                <div className="flex flex-wrap gap-3 mt-1 text-sm text-slate-500">
                  <span className="font-mono text-xs bg-slate-100 px-2 py-0.5 rounded">{patient.patient_id}</span>
                  {patient.hospital_number && <span className="font-mono text-xs">{patient.hospital_number}</span>}
                  {patient.gender && <span className="capitalize">{patient.gender}</span>}
                  {patient.age != null && !patient.date_of_birth && <span>{patient.age} {(patient.age_unit || 'years').toLowerCase()}</span>}
                  {patient.date_of_birth && <span>DOB: {patient.date_of_birth}</span>}
                  {patient.phone && <span>{patient.phone}</span>}
                </div>
                {patient.allergies && <p className="mt-1 text-sm font-semibold text-red-600">⚠ Allergies: {patient.allergies}</p>}
              </div>
            </div>
            <div className="flex flex-wrap gap-2 shrink-0">
              {can('task.manage') && (
                <Link to={`/tasks?patient=${encodeURIComponent(id)}`} className="btn-secondary" title="Set a reminder, e.g. reassess in 30 minutes">
                  <AlarmClock className="h-4 w-4" aria-hidden="true" />Reminder
                </Link>
              )}
              {can('handover.write') && (
                <Link to={`/handover?patient=${encodeURIComponent(id)}`} className="btn-secondary">
                  <ArrowRightLeft className="h-4 w-4" aria-hidden="true" />Handover
                </Link>
              )}
              {can('patient.card.print') && (
                <button onClick={() => pdf('card')} disabled={busy === 'card'} className="btn-secondary"><Printer className="h-4 w-4" />{busy === 'card' ? 'Preparing…' : 'Print ID card'}</button>
              )}
              {can('report.generate') && (
                <button onClick={() => pdf('report')} disabled={busy === 'report'} className="btn-secondary"><FileDown className="h-4 w-4" />{busy === 'report' ? 'Generating…' : 'Medical report'}</button>
              )}
              {can('fhir.export') && (
                <button onClick={fhir} disabled={busy === 'fhir'} className="btn-secondary" title="HL7 FHIR R4 record, for another hospital or a national system">
                  <FileJson className="h-4 w-4" aria-hidden="true" />{busy === 'fhir' ? 'Exporting…' : 'FHIR export'}
                </button>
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
          {tab === 'consultations' && can('consultation.create') && <button onClick={() => openModal('consultation')} className="btn-primary"><Plus className="h-4 w-4" /> Add Consultation</button>}
          {tab === 'lab' && can('lab.request.create') && <button onClick={() => openModal('lab')} className="btn-primary"><Plus className="h-4 w-4" /> Request tests</button>}
          {tab === 'prescriptions' && can('prescription.create') && <button onClick={() => openModal('prescription')} className="btn-primary"><Plus className="h-4 w-4" /> Add Prescription</button>}
          {tab === 'assignments' && can('assignment.create') && <button onClick={() => openModal('assign')} className="btn-primary"><Plus className="h-4 w-4" /> Assign Nurse / Surgeon</button>}
        </div>
      )}

      {/* Tab content */}
      {tabLoading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          {tab === 'overview' && <TabOverview patient={patient} triage={triage} />}
          {tab === 'overview' && can('freecare.read') && (
            <div className="border-t border-slate-100 p-4 sm:p-5"><h3 className="mb-2 text-sm font-semibold text-slate-900">Free Health Care</h3><FreeCarePanel patientId={id} compact={!can('freecare.enrol')} /></div>
          )}
          {tab === 'record' && <div className="bg-slate-50 p-4 sm:p-5"><RecordPanel patientId={id} onChanged={() => setVersion(v => v + 1)} /></div>}
          {tab === 'documents' && <div className="bg-slate-50 p-4 sm:p-5"><DocumentsPanel patientId={id} canUpload={can('record.document.manage')} encounterId={triage?.triage_id} /></div>}
          {tab === 'consultations' && <TabConsultations items={tabData.consultations || []} />}
          {tab === 'lab' && <TabLab requests={tabData.lab?.requests || []} results={tabData.lab?.results || []} />}
          {tab === 'prescriptions' && <TabPrescriptions items={tabData.prescriptions || []} />}
          {tab === 'assignments' && <TabAssignments items={tabData.assignments || []} canManage={can('assignment.create')} onChange={changeAssignment} />}
        </div>
      )}

      <Modal open={!!modal} onClose={() => setModal(null)} title={MODAL_TITLES[modal]} size="lg">
        {modal === 'consultation' && <ConsultationForm onSave={handleSave} onCancel={() => setModal(null)} saving={saving} error={formError} />}
        {modal === 'lab' && <LabRequestForm onSave={handleSave} onCancel={() => setModal(null)} saving={saving} error={formError} />}
        {modal === 'prescription' && <PrescriptionForm patientId={id} onSave={handleSave} onCancel={() => setModal(null)} saving={saving} error={formError} />}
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
    <Paged className="divide-y divide-slate-100">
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
    </Paged>
  )
}

function TabLab({ requests, results }) {
  if (!requests.length && !results.length) return <EmptyState title="No lab activity yet" />
  return (
    <div>
      {requests.length > 0 && (
        <div>
          <p className="px-5 py-2 text-xs font-semibold text-slate-400 uppercase bg-slate-50 border-b border-slate-100">Requests</p>
          <Paged>
            {requests.map((r, i) => (
              <div key={i} className="px-5 py-3 flex items-center justify-between border-b border-slate-100 last:border-0">
                <div>
                  <p className="font-medium text-slate-800 text-sm">{r.test_type}{r.test_code && <span className="text-xs text-slate-400 font-mono ml-2">{r.test_code}</span>}</p>
                  <p className="text-xs text-slate-400">{r.doctor_name} · {fmtDate(r.requested_date || r.created_at)}</p>
                </div>
                <div className="flex gap-2"><Badge status={r.priority} /><Badge status={r.status} /></div>
              </div>
            ))}
          </Paged>
        </div>
      )}
      {results.length > 0 && (
        <div>
          <p className="px-5 py-2 text-xs font-semibold text-slate-400 uppercase bg-slate-50 border-b border-slate-100">Results</p>
          <Paged>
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
          </Paged>
        </div>
      )}
    </div>
  )
}

function TabPrescriptions({ items }) {
  if (!items.length) return <EmptyState title="No prescriptions yet" />
  return (
    <Paged className="divide-y divide-slate-100">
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
    </Paged>
  )
}

function TabAssignments({ items, canManage, onChange }) {
  if (!items.length) return <EmptyState title="No nurse or surgeon assigned yet" />
  return (
    <Paged className="divide-y divide-slate-100">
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
    </Paged>
  )
}
