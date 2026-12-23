import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle, ChevronRight, ChevronLeft, Printer, CloudOff } from 'lucide-react'
import { getPatientCard } from '../../api/patients'
import { sendOrQueue } from '../../utils/offline'
import { useT } from '../../i18n/I18nProvider'
import { blobErrorMessage, errorMessage, openBlob } from '../../utils/files'
import { Field, FormError, FormGrid, Segmented } from '../../components/form'

const PRIORITIES = [
  { value: 'routine', label: 'Routine' },
  { value: 'urgent', label: 'Urgent' },
  { value: 'emergency', label: 'Emergency' },
]
const STEPS = ['Patient', 'Triage']

const EMPTY_PATIENT = {
  first_name: '', last_name: '', date_of_birth: '', gender: 'male',
  phone: '', address: '', allergies: '', notes: '',
}
const EMPTY_TRIAGE = {
  priority: 'routine', nurse_name: '', chief_complaint: '', assessment_notes: '',
  vital_signs: { blood_pressure: '', heart_rate: '', temperature: '', oxygen_saturation: '' },
}

export default function PatientRegister() {
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [loading, setLoading] = useState(false)
  const [done, setDone] = useState(null)
  const [error, setError] = useState('')
  const [patient, setPatient] = useState(EMPTY_PATIENT)
  const [triage, setTriage] = useState(EMPTY_TRIAGE)
  const [queued, setQueued] = useState(false)
  const { t } = useT()

  const setP = k => e => setPatient(p => ({ ...p, [k]: e.target.value }))
  const setT = k => e => setTriage(t => ({ ...t, [k]: e.target.value }))
  const setV = k => e => setTriage(t => ({ ...t, vital_signs: { ...t.vital_signs, [k]: e.target.value } }))

  const next = e => {
    e.preventDefault()
    if (!patient.first_name.trim()) { setError('First name is required.'); return }
    setError(''); setStep(1)
  }

  const submit = async e => {
    e.preventDefault()
    setLoading(true); setError('')
    try {
      // Offline: kept on this device and sent when the connection returns (utils/offline.js).
      const res = await sendOrQueue({ url: '/triage/patients/register', label: `${patient.first_name} ${patient.last_name}`.trim(), data: {
        first_name: patient.first_name,
        last_name: patient.last_name,
        date_of_birth: patient.date_of_birth || null,
        gender: patient.gender,
        phone: patient.phone,
        address: patient.address,
        allergies: patient.allergies,
        patient_notes: patient.notes,
        priority: triage.priority,
        officer_name: triage.nurse_name,
        vital_signs: triage.vital_signs,
        complaints: triage.chief_complaint,
        triage_notes: triage.assessment_notes,
      } })
      if (res.queued) setQueued(true)
      else setDone(res.data)
    } catch (err) {
      setError(errorMessage(err, 'Registration failed.'))
    } finally { setLoading(false) }
  }

  const reset = () => { setDone(null); setQueued(false); setStep(0); setPatient(EMPTY_PATIENT); setTriage(EMPTY_TRIAGE) }

  if (queued) {
    return (
      <div className="max-w-sm mx-auto text-center py-12" role="status">
        <CloudOff className="h-12 w-12 text-amber-500 mx-auto mb-3" aria-hidden="true" />
        <p className="text-sm text-slate-700 mb-6">{t('offline.queuedRegistration')}</p>
        <button onClick={reset} className="btn-primary">Register another</button>
      </div>
    )
  }

  if (done) {
    const id = done.patient?.patient_id || done.patient_id
    return (
      <div className="max-w-sm mx-auto text-center py-12">
        <CheckCircle className="h-12 w-12 text-green-600 mx-auto mb-3" />
        <h2 className="text-lg font-semibold text-slate-900">Patient registered</h2>
        <p className="mt-1 mb-6 font-mono text-sm text-slate-600">{id}</p>
        <div className="flex gap-2 justify-center flex-wrap">
          <button onClick={async () => {
            try { openBlob(await getPatientCard(done.patient_id)) }
            catch (e) { alert(await blobErrorMessage(e, 'Could not create the ID card')) }
          }} className="btn-primary"><Printer className="h-4 w-4" /> ID card</button>
          <button onClick={reset} className="btn-secondary">Register another</button>
          <button onClick={() => navigate('/patients')} className="btn-secondary">All patients</button>
        </div>
      </div>
    )
  }

  return (
    <div className="max-w-2xl mx-auto">
      <div className="flex items-center gap-2 mb-4 text-sm">
        {STEPS.map((s, i) => (
          <div key={s} className="flex items-center gap-2">
            <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold ${i === step ? 'bg-primary-600 text-white' : i < step ? 'bg-green-500 text-white' : 'bg-slate-200 text-slate-500'}`}>
              {i < step ? '✓' : i + 1}
            </span>
            <span className={i === step ? 'font-medium text-slate-900' : 'text-slate-400'}>{s}</span>
            {i < STEPS.length - 1 && <ChevronRight className="h-4 w-4 text-slate-300" />}
          </div>
        ))}
      </div>

      <form onSubmit={step === 0 ? next : submit} className="card p-5 space-y-4">
        <FormError error={error} />

        {step === 0 ? (
          <FormGrid>
            <Field label="First name" required><input className="input" autoFocus value={patient.first_name} onChange={setP('first_name')} /></Field>
            <Field label="Last name"><input className="input" value={patient.last_name} onChange={setP('last_name')} /></Field>
            <Field label="Date of birth"><input className="input" type="date" value={patient.date_of_birth} onChange={setP('date_of_birth')} /></Field>
            <Field label="Gender">
              <select className="input" value={patient.gender} onChange={setP('gender')}>
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </Field>
            <Field label="Phone"><input className="input" type="tel" value={patient.phone} onChange={setP('phone')} /></Field>
            <Field label="Address"><input className="input" value={patient.address} onChange={setP('address')} /></Field>
            <Field label="Allergies" full><input className="input" value={patient.allergies} onChange={setP('allergies')} placeholder="e.g. Penicillin" /></Field>
            <Field label="Notes" full><textarea className="input" rows={2} value={patient.notes} onChange={setP('notes')} /></Field>
          </FormGrid>
        ) : (
          <FormGrid>
            <Field label="Priority" full>
              <Segmented options={PRIORITIES} value={triage.priority} onChange={v => setTriage(t => ({ ...t, priority: v }))} />
            </Field>
            <Field label="Chief complaint" full><input className="input" autoFocus value={triage.chief_complaint} onChange={setT('chief_complaint')} /></Field>
            <Field label="Blood pressure"><input className="input" value={triage.vital_signs.blood_pressure} onChange={setV('blood_pressure')} placeholder="120/80" /></Field>
            <Field label="Heart rate"><input className="input" value={triage.vital_signs.heart_rate} onChange={setV('heart_rate')} placeholder="bpm" /></Field>
            <Field label="Temperature"><input className="input" value={triage.vital_signs.temperature} onChange={setV('temperature')} placeholder="°C" /></Field>
            <Field label="O₂ saturation"><input className="input" value={triage.vital_signs.oxygen_saturation} onChange={setV('oxygen_saturation')} placeholder="%" /></Field>
            <Field label="Nurse"><input className="input" value={triage.nurse_name} onChange={setT('nurse_name')} /></Field>
            <Field label="Notes" full><textarea className="input" rows={2} value={triage.assessment_notes} onChange={setT('assessment_notes')} /></Field>
          </FormGrid>
        )}

        <div className="flex justify-between gap-2 border-t border-slate-100 pt-4">
          {step === 1
            ? <button type="button" onClick={() => setStep(0)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Back</button>
            : <span />}
          {step === 0
            ? <button type="submit" className="btn-primary">Next <ChevronRight className="h-4 w-4" /></button>
            : <button type="submit" disabled={loading} className="btn-primary">{loading ? 'Registering…' : 'Register'}</button>}
        </div>
      </form>
    </div>
  )
}
