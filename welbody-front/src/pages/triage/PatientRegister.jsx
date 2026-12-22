import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle, ChevronRight, ChevronLeft, Printer } from 'lucide-react'
import { registerPatient, getPatientCard } from '../../api/patients'
import { blobErrorMessage, errorMessage, openBlob } from '../../utils/files'

const PRIORITIES = ['routine', 'urgent', 'emergency']

const steps = ['Patient Info', 'Triage Assessment']

export default function PatientRegister() {
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [loading, setLoading] = useState(false)
  const [done, setDone] = useState(null)
  const [errors, setErrors] = useState('')

  const [patient, setPatient] = useState({
    first_name: '', last_name: '', date_of_birth: '', gender: 'male',
    phone: '', address: '', allergies: '', notes: ''
  })
  const [triage, setTriage] = useState({
    priority: 'routine', nurse_name: '',
    vital_signs: { blood_pressure: '', heart_rate: '', temperature: '', oxygen_saturation: '' },
    assessment_notes: '', chief_complaint: ''
  })

  const setP = k => e => setPatient(p => ({ ...p, [k]: e.target.value }))
  const setT = k => e => setTriage(t => ({ ...t, [k]: e.target.value }))
  const setV = k => e => setTriage(t => ({ ...t, vital_signs: { ...t.vital_signs, [k]: e.target.value } }))

  const handleNext = () => {
    if (!patient.first_name) { setErrors('First name is required.'); return }
    setErrors(''); setStep(1)
  }

  const handleSubmit = async () => {
    if (!triage.priority) { setErrors('Select a priority.'); return }
    setLoading(true); setErrors('')
    try {
      const payload = {
        first_name: patient.first_name,
        last_name: patient.last_name,
        date_of_birth: patient.date_of_birth || null,
        gender: patient.gender,
        phone: patient.phone,
        address: patient.address,
        allergies: patient.allergies,
        patient_notes: patient.notes,
        // flat triage fields expected by the backend
        priority: triage.priority,
        officer_name: triage.nurse_name,
        vital_signs: triage.vital_signs,
        complaints: triage.chief_complaint,
        triage_notes: triage.assessment_notes,
      }
      const res = await registerPatient(payload)
      setDone(res.data)
    } catch (err) {
      setErrors(errorMessage(err, 'Registration failed. Please try again.'))
    } finally { setLoading(false) }
  }

  if (done) {
    return (
      <div className="max-w-md mx-auto text-center py-16">
        <div className="p-4 bg-green-100 rounded-full inline-flex mb-4">
          <CheckCircle className="h-10 w-10 text-green-600" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 mb-2">Patient Registered!</h2>
        <p className="text-slate-500 mb-1">Patient ID: <span className="font-mono font-bold text-slate-800">{done.patient?.patient_id || done.patient_id}</span></p>
        <p className="text-sm text-slate-400 mb-8">The patient has been registered and triage recorded.</p>
        <div className="flex gap-3 justify-center flex-wrap">
          <button onClick={async () => {
            try { openBlob(await getPatientCard(done.patient_id)) }
            catch (e) { alert(await blobErrorMessage(e, 'Could not create the ID card')) }
          }} className="btn-primary"><Printer className="h-4 w-4" /> Print ID Card</button>
          <button onClick={() => navigate('/patients')} className="btn-secondary">View All Patients</button>
          <button onClick={() => { setDone(null); setStep(0); setPatient({ first_name:'',last_name:'',date_of_birth:'',gender:'male',phone:'',address:'',allergies:'',notes:'' }); setTriage({ priority:'routine',nurse_name:'',vital_signs:{blood_pressure:'',heart_rate:'',temperature:'',oxygen_saturation:''},assessment_notes:'',chief_complaint:'' }) }} className="btn-secondary">Register Another</button>
        </div>
      </div>
    )
  }

  return (
    <div className="max-w-2xl mx-auto">
      {/* Stepper */}
      <div className="flex items-center gap-2 mb-8">
        {steps.map((s, i) => (
          <div key={s} className="flex items-center gap-2">
            <div className={`flex items-center justify-center h-7 w-7 rounded-full text-sm font-bold transition-colors ${i === step ? 'bg-primary-600 text-white' : i < step ? 'bg-green-500 text-white' : 'bg-slate-200 text-slate-500'}`}>
              {i < step ? '✓' : i + 1}
            </div>
            <span className={`text-sm font-medium ${i === step ? 'text-slate-900' : 'text-slate-400'}`}>{s}</span>
            {i < steps.length - 1 && <ChevronRight className="h-4 w-4 text-slate-300" />}
          </div>
        ))}
      </div>

      {errors && <div className="p-3 bg-red-50 border border-red-200 rounded-lg mb-4 text-sm text-red-600">{errors}</div>}

      <div className="card p-6">
        {step === 0 && (
          <>
            <h2 className="text-base font-semibold text-slate-900 mb-5">Patient Information</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div><label className="label">First Name *</label><input className="input" value={patient.first_name} onChange={setP('first_name')} /></div>
              <div><label className="label">Last Name</label><input className="input" value={patient.last_name} onChange={setP('last_name')} /></div>
              <div><label className="label">Date of Birth</label><input className="input" type="date" value={patient.date_of_birth} onChange={setP('date_of_birth')} /></div>
              <div>
                <label className="label">Gender</label>
                <select className="input" value={patient.gender} onChange={setP('gender')}>
                  <option value="male">Male</option>
                  <option value="female">Female</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <div><label className="label">Phone</label><input className="input" type="tel" value={patient.phone} onChange={setP('phone')} /></div>
              <div className="sm:col-span-2"><label className="label">Address</label><input className="input" value={patient.address} onChange={setP('address')} /></div>
              <div className="sm:col-span-2"><label className="label">Known Allergies</label><textarea className="input" rows={2} value={patient.allergies} onChange={setP('allergies')} placeholder="e.g. Penicillin, Aspirin…" /></div>
              <div className="sm:col-span-2"><label className="label">Notes</label><textarea className="input" rows={2} value={patient.notes} onChange={setP('notes')} /></div>
            </div>
            <div className="flex justify-end mt-6">
              <button onClick={handleNext} className="btn-primary">Next <ChevronRight className="h-4 w-4" /></button>
            </div>
          </>
        )}

        {step === 1 && (
          <>
            <h2 className="text-base font-semibold text-slate-900 mb-5">Triage Assessment</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="sm:col-span-2">
                <label className="label">Priority *</label>
                <div className="flex gap-3 flex-wrap">
                  {PRIORITIES.map(p => (
                    <label key={p} className={`flex-1 min-w-[80px] flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl border-2 cursor-pointer text-sm font-medium capitalize transition-all ${triage.priority === p ? 'border-primary-600 bg-primary-50 text-primary-700' : 'border-slate-200 text-slate-600 hover:border-slate-300'}`}>
                      <input type="radio" className="sr-only" value={p} checked={triage.priority === p} onChange={setT('priority')} />
                      {p}
                    </label>
                  ))}
                </div>
              </div>
              <div className="sm:col-span-2"><label className="label">Chief Complaint</label><input className="input" value={triage.chief_complaint} onChange={setT('chief_complaint')} placeholder="e.g. Chest pain, shortness of breath…" /></div>
              <div><label className="label">Blood Pressure</label><input className="input" value={triage.vital_signs.blood_pressure} onChange={setV('blood_pressure')} placeholder="120/80 mmHg" /></div>
              <div><label className="label">Heart Rate</label><input className="input" value={triage.vital_signs.heart_rate} onChange={setV('heart_rate')} placeholder="72 bpm" /></div>
              <div><label className="label">Temperature</label><input className="input" value={triage.vital_signs.temperature} onChange={setV('temperature')} placeholder="37.0 °C" /></div>
              <div><label className="label">O₂ Saturation</label><input className="input" value={triage.vital_signs.oxygen_saturation} onChange={setV('oxygen_saturation')} placeholder="98%" /></div>
              <div><label className="label">Nurse Name</label><input className="input" value={triage.nurse_name} onChange={setT('nurse_name')} /></div>
              <div className="sm:col-span-2"><label className="label">Assessment Notes</label><textarea className="input" rows={3} value={triage.assessment_notes} onChange={setT('assessment_notes')} /></div>
            </div>
            <div className="flex justify-between mt-6">
              <button onClick={() => setStep(0)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Back</button>
              <button onClick={handleSubmit} disabled={loading} className="btn-primary">{loading ? 'Registering…' : 'Register Patient'}</button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
