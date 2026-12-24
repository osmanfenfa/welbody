// Emergency-first registration: who, why and how sick, in one screen. Everything else
// (next of kin, history, payment, documents...) is completed later in the patient's record.
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, CheckCircle, CloudOff, NotebookPen, Printer, Sparkles } from 'lucide-react'
import { getPatientCard } from '../../api/patients'
import { scoreTriage } from '../../api/records'
import { sendOrQueue } from '../../utils/offline'
import { useT } from '../../i18n/I18nProvider'
import { blobErrorMessage, errorMessage, openBlob } from '../../utils/files'
import { FormError } from '../../components/form'
import { TriageChip } from '../../components/records/SectionCard'

const DANGER_SIGNS = [
  ['signs_of_shock', 'Signs of shock'], ['severe_bleeding', 'Severe bleeding'], ['convulsions', 'Convulsions'],
  ['difficulty_breathing', 'Difficulty breathing'], ['altered_consciousness', 'Altered consciousness'],
  ['chest_pain', 'Chest pain'], ['severe_pain', 'Severe pain'], ['severe_injury', 'Severe injury'],
  ['severe_dehydration', 'Severe dehydration'], ['suspected_poisoning', 'Suspected poisoning'],
]
const CATEGORIES = [
  // Coloured text; the chosen one gets a coloured outline and a tick, no filled background.
  { category: 'Emergency', colour: 'Red', cls: 'border-red-600 ring-2 ring-red-600/25 text-red-600', idle: 'border-slate-200 text-red-600 hover:border-red-300' },
  { category: 'Very Urgent', colour: 'Orange', cls: 'border-orange-500 ring-2 ring-orange-500/25 text-orange-600', idle: 'border-slate-200 text-orange-600 hover:border-orange-300' },
  { category: 'Urgent', colour: 'Yellow', cls: 'border-yellow-500 ring-2 ring-yellow-500/25 text-yellow-700', idle: 'border-slate-200 text-yellow-700 hover:border-yellow-300' },
  { category: 'Non-Urgent', colour: 'Green', cls: 'border-green-600 ring-2 ring-green-600/25 text-green-700', idle: 'border-slate-200 text-green-700 hover:border-green-300' },
]
const FIELD_IDS = { temperature: 't', systolic: 'sbp', diastolic: 'dbp', pulse: 'hr', respiratory_rate: 'rr', spo2: 'o2', age: 'age' }
const ARRIVALS = ['Walk-in', 'Ambulance', 'Hospital Referral', 'Clinic Referral', 'Police-Assisted', 'Family-Assisted', 'Other']
const AVPU = ['Alert', 'Responds to Voice', 'Responds to Pain', 'Unresponsive']
const MOBILITY = ['Walking', 'Walks with help', 'Stretcher / immobile']

const EMPTY = {
  identification_status: 'Identified', first_name: '', middle_name: '', last_name: '', sex: '', age: '',
  age_unit: 'Years', phone: '', complaints: '', arrival_type: 'Walk-in',
}
const EMPTY_VITALS = { temperature: '', systolic: '', diastolic: '', pulse: '', respiratory_rate: '', spo2: '', consciousness: '', mobility: '', trauma: '' }

// The same limits the server applies (app/core/clinical_forms.py), checked here first so the
// officer sees the problem at once, next to the field, and so a registration saved offline
// is not refused later when nobody is looking.
const LIMITS = {
  temperature: { label: 'Temperature', min: 25, max: 45, unit: '°C', decimal: true },
  systolic: { label: 'Systolic', min: 30, max: 300, unit: 'mmHg' },
  diastolic: { label: 'Diastolic', min: 10, max: 200, unit: 'mmHg' },
  pulse: { label: 'Pulse', min: 10, max: 300, unit: 'bpm' },
  respiratory_rate: { label: 'Respiratory rate', min: 2, max: 120, unit: '/min' },
  spo2: { label: 'SpO₂', min: 30, max: 100, unit: '%' },
  age: { label: 'Age', min: 0, max: 130 },
}

function checkNumber(key, raw) {
  if (raw === '' || raw === undefined) return ''
  const lim = LIMITS[key]
  const n = Number(raw)
  if (!Number.isFinite(n)) return 'Enter a number'
  if (!lim.decimal && !Number.isInteger(n)) return 'Enter a whole number'
  if (lim.unit === '°C' && n >= 86 && n <= 113) return `${raw} looks like °F; enter it in °C (normal is about 37)`
  const unit = lim.unit ? ` ${lim.unit}` : ''
  if (n < lim.min) return `Must be at least ${lim.min}${unit}`
  if (n > lim.max) return `Must be at most ${lim.max}${unit}`
  return ''
}

function checkAll(form, vitals) {
  const errors = {}
  for (const key of Object.keys(LIMITS)) {
    const problem = checkNumber(key, key === 'age' ? form.age : vitals[key])
    if (problem) errors[key] = problem
  }
  if (!errors.systolic && !errors.diastolic && vitals.systolic !== '' && vitals.diastolic !== ''
      && Number(vitals.diastolic) >= Number(vitals.systolic)) {
    errors.diastolic = 'Must be lower than the systolic pressure'
  }
  return errors
}

function summary(errors) {
  const parts = Object.entries(errors).map(([k, v]) => `${LIMITS[k]?.label || k.replace(/_/g, ' ')}: ${v.charAt(0).toLowerCase()}${v.slice(1)}`)
  return `Check these answers: ${parts.join('; ')}.`
}

function Buttons({ label, options, value, onChange, size = 'md' }) {
  const pad = size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-3 py-2 text-sm'
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {options.map(o => (
        <button type="button" key={o} aria-pressed={value === o} onClick={() => onChange(value === o ? '' : o)}
          className={`rounded-lg border font-medium transition ${pad} ${value === o ? 'border-primary-600 bg-primary-600 text-white' : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'}`}>
          {o}
        </button>
      ))}
    </div>
  )
}

// Before Register is pressed a problem only turns the field red (and is read by screen
// readers): showing text then would push the page down under the officer's click.
function FieldProblem({ id, problem, visible }) {
  if (!problem) return null
  return <p id={`${id}-problem`} className={visible ? 'mt-1 text-xs font-medium text-red-600' : 'sr-only'}>{problem}</p>
}

function NumberField({ id, label, unit, value, onChange, onBlur, problem, showText, step = 1 }) {
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      <div className="relative">
        <input id={id} className={`input pr-12 ${problem ? 'border-red-400 focus:border-red-500 focus:ring-red-500' : ''}`}
          type="number" inputMode="decimal" step={step} value={value} onChange={e => onChange(e.target.value)} onBlur={onBlur}
          aria-invalid={problem ? 'true' : undefined} aria-describedby={problem ? `${id}-problem` : undefined} title={problem || undefined} />
        {unit && <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-slate-400">{unit}</span>}
      </div>
      <FieldProblem id={id} problem={problem} visible={showText} />
    </div>
  )
}

function clean(obj) {
  return Object.fromEntries(Object.entries(obj).filter(([, v]) => v !== '' && v !== null && v !== undefined))
}

export default function PatientRegister() {
  const navigate = useNavigate()
  const { t } = useT()
  const [form, setForm] = useState(EMPTY)
  const [vitals, setVitals] = useState(EMPTY_VITALS)
  const [signs, setSigns] = useState({})
  const [category, setCategory] = useState('')
  const [reason, setReason] = useState('')
  const [suggestion, setSuggestion] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [serverProblems, setServerProblems] = useState({}) // per-field messages from the last refused submit
  const [tried, setTried] = useState(false) // Register was pressed: show every problem
  const [touched, setTouched] = useState({}) // fields the officer has left
  const [done, setDone] = useState(null)
  const [queued, setQueued] = useState(false)

  const clearProblem = k => setServerProblems(p => {
    if (!(k in p)) return p
    const { [k]: _gone, ...rest } = p
    return rest
  })
  const set = k => e => { clearProblem(k); setForm(f => ({ ...f, [k]: typeof e === 'string' ? e : e.target.value })) }
  const setVital = k => v => { clearProblem(k); setVitals(x => ({ ...x, [k]: v })) }
  const unidentified = form.identification_status === 'Unidentified'
  const dangerAnswers = useMemo(() => Object.fromEntries(Object.entries(signs).filter(([, on]) => on).map(([k]) => [k, 'Yes'])), [signs])
  const vitalAnswers = useMemo(() => clean(vitals), [vitals])
  const localProblems = useMemo(() => checkAll(form, vitals), [form, vitals])
  // A field's problem shows once the officer leaves it (not while typing "3" on the way to
  // "37"), and every problem shows after Register is pressed.
  const problems = {
    ...Object.fromEntries(Object.entries(localProblems).filter(([k]) => tried || touched[k])),
    ...serverProblems,
  }
  const leave = k => () => setTouched(x => (x[k] ? x : { ...x, [k]: true }))
  // Only valid numbers feed the suggestion: 98.6 typed as a temperature must not raise the category.
  const validVitals = useMemo(() => Object.fromEntries(Object.entries(vitalAnswers).filter(([k]) => !localProblems[k])), [vitalAnswers, localProblems])
  const ageForScore = localProblems.age ? '' : form.age

  // Live SATS suggestion while the officer types (needs a connection; nothing is saved).
  useEffect(() => {
    if (!Object.keys(validVitals).length && !Object.keys(dangerAnswers).length) return undefined
    let live = true
    const timer = setTimeout(() => {
      scoreTriage({ vitals: validVitals, danger_signs: dangerAnswers, age: ageForScore === '' ? null : Number(ageForScore), age_unit: form.age_unit })
        // No response at all means no connection; any other failure just means no suggestion.
        .then(r => { if (live) setSuggestion(r.data) })
        .catch(err => { if (live) setSuggestion(err?.response ? { failed: true } : { offline: true }) })
    }, 400)
    return () => { live = false; clearTimeout(timer) }
  }, [validVitals, dangerAnswers, ageForScore, form.age_unit])

  const hasInput = Object.keys(validVitals).length > 0 || Object.keys(dangerAnswers).length > 0
  const shownSuggestion = hasInput ? suggestion : null
  const chosen = category || shownSuggestion?.category || ''
  const differs = category && shownSuggestion?.category && category !== shownSuggestion.category

  const submit = async (e) => {
    e.preventDefault()
    setTried(true)
    if (!unidentified && !form.first_name.trim()) {
      setError('Enter the first name, or choose "Unidentified" if the patient cannot be identified.')
      document.getElementById('fn')?.focus()
      return
    }
    if (Object.keys(localProblems).length) {
      setError(summary(localProblems))
      document.getElementById(FIELD_IDS[Object.keys(localProblems)[0]])?.focus()
      return
    }
    setLoading(true); setError(''); setServerProblems({})
    const data = {
      ...clean({
        identification_status: form.identification_status,
        first_name: unidentified ? '' : form.first_name, middle_name: unidentified ? '' : form.middle_name,
        last_name: unidentified ? '' : form.last_name, sex: form.sex, phone: form.phone,
        age: form.age === '' ? '' : Number(form.age), age_unit: form.age === '' ? '' : form.age_unit,
        complaints: form.complaints, arrival_type: form.arrival_type, category: chosen,
        classification_reason: differs ? reason : '',
      }),
      vitals: vitalAnswers,
      danger_signs: dangerAnswers,
    }
    const label = unidentified ? `Unidentified ${form.sex || 'patient'}` : `${form.first_name} ${form.last_name}`.trim()
    try {
      // Offline: kept on this device and sent when the connection returns (utils/offline.js).
      const res = await sendOrQueue({ url: '/triage/patients/register', label, data })
      if (res.queued) setQueued(true)
      else setDone(res.data)
    } catch (err) {
      const fields = err?.response?.data?.detail?.fields
      if (fields && typeof fields === 'object') setServerProblems(fields)
      setError(errorMessage(err, err?.response ? 'The patient was not registered. Try again.' : 'The patient was not registered: no response from the server. Check the connection and try again.'))
    } finally { setLoading(false) }
  }

  const reset = () => {
    setDone(null); setQueued(false); setForm(EMPTY); setVitals(EMPTY_VITALS); setSigns({}); setCategory(''); setReason(''); setSuggestion(null)
    setError(''); setServerProblems({}); setTried(false); setTouched({})
  }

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
    const tri = done.latest_triage || {}
    return (
      <div className="max-w-md mx-auto text-center py-12" role="status">
        <CheckCircle className="h-12 w-12 text-green-600 mx-auto mb-3" aria-hidden="true" />
        <h2 className="text-lg font-semibold text-slate-900">Patient registered</h2>
        <p className="mt-1 font-mono text-sm text-slate-600">{done.patient_id}</p>
        <div className="mt-2 flex items-center justify-center gap-2">
          <TriageChip category={tri.category} colour={tri.colour} size="lg" />
          <span className="text-sm text-slate-600">{tri.status}</span>
        </div>
        <p className="mt-3 text-sm text-slate-500">The patient is in the queue. Complete the rest of the record when you can.</p>
        <div className="mt-6 flex gap-2 justify-center flex-wrap">
          <button onClick={() => navigate(`/patients/${done.patient_id}?tab=record`)} className="btn-primary">
            <NotebookPen className="h-4 w-4" aria-hidden="true" /> Complete the record
          </button>
          <button onClick={async () => {
            try { openBlob(await getPatientCard(done.patient_id)) }
            catch (e) { alert(await blobErrorMessage(e, 'Could not create the ID card')) }
          }} className="btn-secondary"><Printer className="h-4 w-4" aria-hidden="true" /> ID card</button>
          <button onClick={reset} className="btn-secondary">Register another</button>
        </div>
      </div>
    )
  }

  return (
    <form onSubmit={submit} className="mx-auto max-w-3xl space-y-5">
      <FormError error={error} />

      <section className="card space-y-4 p-5" aria-labelledby="who">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="who" className="text-sm font-semibold text-slate-900">Who</h2>
          <Buttons label="Identification" options={['Identified', 'Unidentified']} size="sm"
            value={form.identification_status} onChange={v => set('identification_status')(v || 'Identified')} />
        </div>
        {!unidentified && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div><label className="label" htmlFor="fn">First name<span className="text-red-500 ml-0.5" aria-hidden="true">*</span></label>
              <input id="fn" className="input" autoFocus value={form.first_name} onChange={set('first_name')} aria-required="true" /></div>
            <div><label className="label" htmlFor="mn">Middle name</label><input id="mn" className="input" value={form.middle_name} onChange={set('middle_name')} /></div>
            <div><label className="label" htmlFor="ln">Last name</label><input id="ln" className="input" value={form.last_name} onChange={set('last_name')} /></div>
          </div>
        )}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div><p className="label">Sex</p><Buttons label="Sex" options={['Male', 'Female', 'Unknown']} value={form.sex} onChange={set('sex')} /></div>
          <div>
            <label className="label" htmlFor="age">Age</label>
            <div className="flex gap-2">
              <input id="age" className={`input w-20 ${problems.age ? 'border-red-400' : ''}`} type="number" min="0" max="130" inputMode="numeric" value={form.age} onChange={set('age')} onBlur={leave('age')}
                aria-invalid={problems.age ? 'true' : undefined} aria-describedby={problems.age ? 'age-problem' : undefined} />
              <select className="input" aria-label="Age unit" value={form.age_unit} onChange={set('age_unit')}>
                <option>Years</option><option>Months</option><option>Days</option>
              </select>
            </div>
            <FieldProblem id="age" problem={problems.age} visible={tried} />
          </div>
          {!unidentified && <div><label className="label" htmlFor="ph">Phone</label><input id="ph" className="input" type="tel" value={form.phone} onChange={set('phone')} /></div>}
        </div>
      </section>

      <section className="card space-y-4 p-5" aria-labelledby="why">
        <h2 id="why" className="text-sm font-semibold text-slate-900">Why and how sick</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="sm:col-span-2"><label className="label" htmlFor="cc">Presenting complaint</label>
            <input id="cc" className="input" value={form.complaints} onChange={set('complaints')} /></div>
          <div><label className="label" htmlFor="arr">Arrival</label>
            <select id="arr" className="input" value={form.arrival_type} onChange={set('arrival_type')}>
              {ARRIVALS.map(a => <option key={a}>{a}</option>)}
            </select></div>
        </div>
        <fieldset>
          <legend className="label flex items-center gap-1.5"><AlertTriangle className="h-3.5 w-3.5 text-red-500" aria-hidden="true" />Danger signs</legend>
          <div className="grid grid-cols-1 gap-1.5 min-[400px]:grid-cols-2 sm:grid-cols-5">
            {DANGER_SIGNS.map(([key, label]) => (
              <label key={key} className={`flex min-h-[44px] cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-2 text-sm font-medium transition sm:text-xs ${signs[key] ? 'border-red-300 bg-red-50 text-red-800' : 'border-slate-200 text-slate-600 hover:border-slate-300'}`}>
                <input type="checkbox" className="h-5 w-5 rounded border-slate-300 text-red-600 lg:h-4 lg:w-4" checked={!!signs[key]}
                  onChange={() => setSigns(s => ({ ...s, [key]: !s[key] }))} />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <NumberField id="t" label="Temp" unit="°C" step="0.1" value={vitals.temperature} onChange={setVital('temperature')} onBlur={leave('temperature')} problem={problems.temperature} showText={tried} />
          <NumberField id="sbp" label="Systolic" unit="mmHg" value={vitals.systolic} onChange={setVital('systolic')} onBlur={leave('systolic')} problem={problems.systolic} showText={tried} />
          <NumberField id="dbp" label="Diastolic" unit="mmHg" value={vitals.diastolic} onChange={setVital('diastolic')} onBlur={leave('diastolic')} problem={problems.diastolic} showText={tried} />
          <NumberField id="hr" label="Pulse" unit="bpm" value={vitals.pulse} onChange={setVital('pulse')} onBlur={leave('pulse')} problem={problems.pulse} showText={tried} />
          <NumberField id="rr" label="Resp. rate" unit="/min" value={vitals.respiratory_rate} onChange={setVital('respiratory_rate')} onBlur={leave('respiratory_rate')} problem={problems.respiratory_rate} showText={tried} />
          <NumberField id="o2" label="SpO₂" unit="%" value={vitals.spo2} onChange={setVital('spo2')} onBlur={leave('spo2')} problem={problems.spo2} showText={tried} />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="sm:col-span-2"><p className="label">Consciousness (AVPU)</p><Buttons label="Consciousness" size="sm" options={AVPU} value={vitals.consciousness} onChange={setVital('consciousness')} /></div>
          <div><p className="label">Injury / trauma</p><Buttons label="Injury or trauma" size="sm" options={['Yes', 'No']} value={vitals.trauma} onChange={setVital('trauma')} /></div>
          <div className="sm:col-span-3"><p className="label">Mobility</p><Buttons label="Mobility" size="sm" options={MOBILITY} value={vitals.mobility} onChange={setVital('mobility')} /></div>
        </div>
      </section>

      <section className="card space-y-3 p-5" aria-labelledby="cat">
        <h2 id="cat" className="text-sm font-semibold text-slate-900">Triage category</h2>
        {shownSuggestion?.category && (
          <p className="flex flex-wrap items-center gap-2 text-sm text-slate-700" role="status">
            <Sparkles className="h-4 w-4 text-primary-600" aria-hidden="true" />SATS suggests <TriageChip category={shownSuggestion.category} colour={shownSuggestion.colour} />
            <span className="text-xs text-slate-500">{shownSuggestion.reasons.join(' · ')}</span>
          </p>
        )}
        {shownSuggestion?.offline && <p className="text-xs text-slate-500">No connection, so no suggestion: choose the category from the SATS chart.</p>}
        {shownSuggestion?.failed && <p className="text-xs text-slate-500">No suggestion this time: choose the category from the SATS chart.</p>}
        <div role="radiogroup" aria-label="Triage category" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {CATEGORIES.map(c => {
            const on = chosen === c.category
            return (
              <button type="button" role="radio" aria-checked={on} key={c.category} onClick={() => setCategory(on && category ? '' : c.category)}
                className={`rounded-xl border-2 bg-white px-3 py-3 text-sm font-bold transition ${on ? c.cls : c.idle}`}>
                {on && <span aria-hidden="true">✓ </span>}{c.colour}<span className="block text-xs font-semibold">{c.category}</span>
              </button>
            )
          })}
        </div>
        {differs && (
          <div><label className="label" htmlFor="why-diff">Why a different category than suggested?</label>
            <input id="why-diff" className="input" value={reason} onChange={e => setReason(e.target.value)} /></div>
        )}
        {!chosen && <p className="text-xs text-slate-500">No category yet: the patient waits for triage.</p>}
      </section>

      <div className="flex justify-end">
        <button type="submit" disabled={loading} className="btn-primary px-6 py-2.5 text-base">
          {loading ? 'Registering…' : 'Register and send to queue'}
        </button>
      </div>
    </form>
  )
}
