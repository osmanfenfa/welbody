import { useState, useEffect, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft, Plus, FileText, FlaskConical, Pill, UserRound, ClipboardList } from 'lucide-react'
import { getDoctorPatient, listConsultations, listLabRequests, listLabResults, listPrescriptions, listAssignments, createConsultation, createLabRequest, createPrescription } from '../../api/doctors'
import { getPatient } from '../../api/patients'
import { getAssignedPatient } from '../../api/nursing'
import Badge from '../../components/Badge'
import Modal from '../../components/Modal'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { useAuth } from '../../contexts/AuthContext'

const TABS = [
  { key: 'consultations', label: 'Consultations', icon: FileText },
  { key: 'lab',           label: 'Lab',           icon: FlaskConical },
  { key: 'prescriptions', label: 'Prescriptions', icon: Pill },
  { key: 'assignments',   label: 'Assignments',   icon: ClipboardList },
]

function ConsultationForm({ patientId, onSave, onCancel, saving }) {
  const [f, setF] = useState({ consultation_type: 'initial', chief_complaint: '', assessment: '', diagnosis: '', treatment_plan: '', care_notes: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <div><label className="label">Type</label>
        <select className="input" value={f.consultation_type} onChange={set('consultation_type')}>
          <option value="initial">Initial</option><option value="follow_up">Follow-up</option>
          <option value="emergency">Emergency</option><option value="specialist">Specialist</option>
        </select>
      </div>
      <div><label className="label">Chief Complaint</label><textarea className="input" rows={2} value={f.chief_complaint} onChange={set('chief_complaint')} /></div>
      <div><label className="label">Assessment</label><textarea className="input" rows={2} value={f.assessment} onChange={set('assessment')} /></div>
      <div><label className="label">Diagnosis</label><textarea className="input" rows={2} value={f.diagnosis} onChange={set('diagnosis')} required /></div>
      <div><label className="label">Treatment Plan</label><textarea className="input" rows={3} value={f.treatment_plan} onChange={set('treatment_plan')} /></div>
      <div><label className="label">Care Notes</label><textarea className="input" rows={2} value={f.care_notes} onChange={set('care_notes')} /></div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Saving…':'Save'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

function LabRequestForm({ patientId, onSave, onCancel, saving }) {
  const [f, setF] = useState({ test_type: '', priority: 'routine', clinical_indication: '', test_description: '' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <div><label className="label">Test Type *</label><input className="input" value={f.test_type} onChange={set('test_type')} required placeholder="e.g. Complete Blood Count" /></div>
      <div><label className="label">Priority</label>
        <select className="input" value={f.priority} onChange={set('priority')}>
          <option value="routine">Routine</option><option value="urgent">Urgent</option><option value="emergency">Emergency</option>
        </select>
      </div>
      <div><label className="label">Clinical Indication</label><textarea className="input" rows={2} value={f.clinical_indication} onChange={set('clinical_indication')} /></div>
      <div><label className="label">Description</label><textarea className="input" rows={2} value={f.test_description} onChange={set('test_description')} /></div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Saving…':'Save'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

function PrescriptionForm({ onSave, onCancel, saving }) {
  const [f, setF] = useState({ medication_name:'', dose:'', route:'oral', frequency:'three_times_daily', duration:'', clinical_indication:'', special_instructions:'' })
  const set = k => e => setF(p => ({ ...p, [k]: e.target.value }))
  return (
    <form onSubmit={e => { e.preventDefault(); onSave(f) }} className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div><label className="label">Medication *</label><input className="input" value={f.medication_name} onChange={set('medication_name')} required /></div>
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
        <div><label className="label">Indication</label><input className="input" value={f.clinical_indication} onChange={set('clinical_indication')} /></div>
        <div className="md:col-span-2"><label className="label">Special Instructions</label><textarea className="input" rows={2} value={f.special_instructions} onChange={set('special_instructions')} /></div>
      </div>
      <div className="flex gap-3 pt-2"><button type="submit" disabled={saving} className="btn-primary">{saving?'Saving…':'Save'}</button><button type="button" onClick={onCancel} className="btn-secondary">Cancel</button></div>
    </form>
  )
}

export default function PatientDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { hasRole } = useAuth()
  const [patient, setPatient] = useState(null)
  const [tab, setTab] = useState('consultations')
  const [data, setData] = useState({})
  const [loading, setLoading] = useState(true)
  const [tabLoading, setTabLoading] = useState(false)
  const [modal, setModal] = useState(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    // Each role reads the patient through the endpoint its permissions allow.
    const fetch = hasRole('DOCTOR', 'ATTENDING_DOCTOR') ? getDoctorPatient
      : hasRole('NURSE', 'SURGEON') ? getAssignedPatient
      : getPatient
    fetch(id).then(r => setPatient(r.data?.patient || r.data)).finally(() => setLoading(false))
  }, [id, hasRole])

  const loadTab = useCallback(async (t) => {
    if (data[t]) return
    setTabLoading(true)
    try {
      let res
      if (t === 'consultations') res = await listConsultations(id)
      else if (t === 'lab') res = await Promise.all([listLabRequests(id), listLabResults(id)]).then(([req, res]) => ({ data: { requests: req.data?.requests || req.data || [], results: res.data?.results || res.data || [] } }))
      else if (t === 'prescriptions') res = await listPrescriptions(id)
      else if (t === 'assignments') res = await listAssignments(id)
      setData(d => ({ ...d, [t]: res.data }))
    } finally { setTabLoading(false) }
  }, [id, data])

  useEffect(() => { if (!loading) loadTab(tab) }, [tab, loading])

  const handleSave = async (formData) => {
    setSaving(true)
    try {
      if (modal === 'consultation') await createConsultation(id, formData)
      else if (modal === 'lab') await createLabRequest(id, formData)
      else if (modal === 'prescription') await createPrescription(id, formData)
      setModal(null)
      setData(d => ({ ...d, [tab]: undefined }))
      setTimeout(() => loadTab(tab), 100)
    } finally { setSaving(false) }
  }

  if (loading) return <PageLoader />
  if (!patient) return <div className="text-center text-slate-500 py-16">Patient not found.</div>

  const isDoctor = hasRole('DOCTOR')

  return (
    <div>
      {/* Patient header */}
      <div className="flex items-start gap-4 mb-6">
        <button onClick={() => navigate(-1)} className="btn-ghost p-2 rounded-lg shrink-0 mt-0.5"><ArrowLeft className="h-5 w-5" /></button>
        <div className="card flex-1 p-5">
          <div className="flex items-center gap-4">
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
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 mb-4 border-b border-slate-200 overflow-x-auto">
        {TABS.map(({ key, label, icon: Icon }) => (
          <button key={key} onClick={() => setTab(key)}
            className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium whitespace-nowrap border-b-2 transition-colors ${tab === key ? 'border-primary-600 text-primary-600' : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
            <Icon className="h-4 w-4" />{label}
          </button>
        ))}
      </div>

      {/* Tab add button */}
      {isDoctor && (
        <div className="flex justify-end mb-4">
          {tab === 'consultations' && <button onClick={() => setModal('consultation')} className="btn-primary"><Plus className="h-4 w-4" /> Add Consultation</button>}
          {tab === 'lab' && <button onClick={() => setModal('lab')} className="btn-primary"><Plus className="h-4 w-4" /> Request Lab Test</button>}
          {tab === 'prescriptions' && <button onClick={() => setModal('prescription')} className="btn-primary"><Plus className="h-4 w-4" /> Add Prescription</button>}
        </div>
      )}

      {/* Tab content */}
      {tabLoading ? <PageLoader /> : (
        <div className="card overflow-hidden">
          {tab === 'consultations' && (
            <TabConsultations items={data.consultations?.consultations || data.consultations || []} />
          )}
          {tab === 'lab' && (
            <TabLab requests={data.lab?.requests || []} results={data.lab?.results || []} />
          )}
          {tab === 'prescriptions' && (
            <TabPrescriptions items={data.prescriptions?.prescriptions || data.prescriptions || []} />
          )}
          {tab === 'assignments' && (
            <TabAssignments items={data.assignments?.assignments || data.assignments || []} />
          )}
        </div>
      )}

      <Modal open={!!modal} onClose={() => setModal(null)} title={modal === 'consultation' ? 'New Consultation' : modal === 'lab' ? 'Request Lab Test' : 'New Prescription'} size="lg">
        {modal === 'consultation' && <ConsultationForm patientId={id} onSave={handleSave} onCancel={() => setModal(null)} saving={saving} />}
        {modal === 'lab' && <LabRequestForm patientId={id} onSave={handleSave} onCancel={() => setModal(null)} saving={saving} />}
        {modal === 'prescription' && <PrescriptionForm onSave={handleSave} onCancel={() => setModal(null)} saving={saving} />}
      </Modal>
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
              <span className="text-xs text-slate-400 ml-2">{c.consultation_type?.replace('_',' ')}</span>
            </div>
            <div className="flex gap-2 items-center">
              <Badge status={c.status} /><span className="text-xs text-slate-400">{new Date(c.created_at).toLocaleDateString()}</span>
            </div>
          </div>
          {c.chief_complaint && <p className="text-sm text-slate-600 mb-1"><span className="font-medium">CC:</span> {c.chief_complaint}</p>}
          {c.diagnosis && <p className="text-sm text-slate-600 mb-1"><span className="font-medium">Dx:</span> {c.diagnosis}</p>}
          {c.treatment_plan && <p className="text-sm text-slate-500">{c.treatment_plan}</p>}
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
                <p className="font-medium text-slate-800 text-sm">{r.test_type}</p>
                <p className="text-xs text-slate-400">{r.doctor_name} · {new Date(r.created_at).toLocaleDateString()}</p>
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
              {r.result_data && <p className="text-sm text-slate-600">{r.result_data}</p>}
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
            <p className="text-xs text-slate-500">{p.dose} · {p.route} · {p.frequency?.replace(/_/g,' ')}</p>
            {p.duration && <p className="text-xs text-slate-400">Duration: {p.duration}</p>}
          </div>
          <Badge status={p.status} />
        </div>
      ))}
    </div>
  )
}

function TabAssignments({ items }) {
  if (!items.length) return <EmptyState title="No assignments yet" />
  return (
    <div className="divide-y divide-slate-100">
      {items.map((a, i) => (
        <div key={i} className="px-5 py-3 flex items-center justify-between">
          <div>
            <p className="font-medium text-slate-800 text-sm">{a.staff_name}</p>
            <p className="text-xs text-slate-500">{a.staff_role} · {a.task_description}</p>
          </div>
          <Badge status={a.status} />
        </div>
      ))}
    </div>
  )
}
