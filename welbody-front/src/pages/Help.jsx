import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { GraduationCap, Lock, Mail, MessageCircle, Phone, Printer } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { getSupport } from '../api/ops'

// One page per role: what to do, in the order it is done in a day. Everything named here
// is a real screen; keep it in step when screens change.
const EVERYONE = {
  title: 'Everyone',
  steps: [
    ['Sign in', 'Use your own username and password, or your staff ID card. On a new phone the card asks for your password once. Never share either.'],
    ['Put Welbody on your phone', 'Open it in the phone browser and choose Install (or Add to Home screen). Then allow notifications so urgent alerts reach you even when the app is closed.'],
    ['The bell', 'New tasks, critical results, handovers and reminders appear under the bell. Tap one to open it.'],
    ['Tasks', 'Tasks lists what you have been asked to do. Mark each one done when finished.'],
    ['Rota and leave', 'See your shifts under Rota. Ask for leave or a shift swap under Leave.'],
    ['Training', 'Courses given to you are under Training courses. Open each part, then choose Complete: a certificate is added to Licences & training.'],
    ['Licences', 'Licences & training shows your licences with expiry dates. Download them as a PDF when asked for proof.'],
    ['Leaving the computer', 'Sign out on shared computers. Welbody also signs you out after 30 minutes without use.'],
  ],
}

const GUIDES = {
  TRIAGE: {
    title: 'Triage and registration',
    steps: [
      ['Emergency first', 'If the patient has a danger sign (not breathing, fitting, unconscious, heavy bleeding), choose Emergency and send them on at once. Register the details afterwards.'],
      ['Find before you register', 'Search the patient list by name or phone first. A returning patient keeps the same hospital number. Register only when they are not found.'],
      ['Register', 'Register patient: name, sex, age or date of birth, phone and next of kin. Record allergies; write "None known" if there are none.'],
      ['Vital signs', 'Enter temperature, pulse, breathing rate, blood pressure, oxygen and consciousness. Impossible values are refused; check the reading again.'],
      ['Triage colour', 'Welbody suggests a colour from the vital signs and danger signs. You choose the final colour. Red goes to the doctor at once.'],
      ['Free Health Care', 'For pregnant women, children under five, lactating mothers and other eligible groups, record the programme and the card that proves it.'],
      ['The queue', 'The Queue shows waiting patients by urgency. Check it often, and tell the doctor at once about anyone who gets worse while waiting.'],
    ],
  },
  DOCTOR: {
    title: 'Doctor',
    steps: [
      ['My patients', 'My patients shows patients waiting for you and those under your care, most urgent first. Allergies are in red at the top of every record.'],
      ['Consultation', 'Open the patient, read the triage and history, then record the complaint, examination, diagnosis and plan.'],
      ['Tests', 'Order lab tests from the record. Results appear under Results; abnormal ones are flagged, and critical ones alert you by notification and SMS.'],
      ['Prescribe', 'Choose the medicine from the formulary. If it clashes with an allergy or another current medicine, Welbody warns you. To go ahead you must give a reason, which is recorded.'],
      ['Admit', 'Admit to a ward and bed from the record. The ward board shows every bed.'],
      ['Handover', 'At the end of a shift, write the handover (SBAR) for patients who need follow-up.'],
      ['Patient report', 'Download the patient report (PDF) for referrals or for the patient.'],
      ['Emergency access', 'You can open a patient who is not yours only in an emergency, with a reason. The administrator is alerted and reviews it.'],
    ],
  },
  NURSE: {
    title: 'Nurse',
    steps: [
      ['My patients', 'My patients lists the patients you are assigned to this shift.'],
      ['Observations', 'Record vital signs at the times set. If a patient gets worse, tell the doctor at once; do not wait for the next round.'],
      ['Medicines', 'Give medicines as prescribed and record each dose. If a dose is not given, record why.'],
      ['Care activities', 'Record wound care, feeding, turning and other care on the patient.'],
      ['Wards', 'The ward board shows beds, who is in them and each patient\'s triage colour.'],
      ['Handover', 'Read the handover at the start of your shift. Write it at the end.'],
    ],
  },
  LAB_TECHNICIAN: {
    title: 'Laboratory',
    steps: [
      ['The queue', 'The lab queue shows requests, urgent ones first. Start a request when the sample arrives.'],
      ['Enter results', 'Enter the value. The normal range and unit fill in from the test list, and values outside the range are flagged automatically.'],
      ['Critical results', 'A critical value (for example a very low haemoglobin, or a positive Lassa test) alerts the requesting doctor at once by notification and SMS. Still phone the ward.'],
      ['Completed', 'Finished tests move to Completed, where they can be looked up again.'],
    ],
  },
  PHARMACIST: {
    title: 'Pharmacy',
    steps: [
      ['Prescriptions', 'Prescriptions lists what doctors have prescribed. Check each one, then dispense it.'],
      ['Warnings', 'A prescription given despite an allergy or interaction warning shows the doctor\'s reason under precautions. Query it if in doubt.'],
      ['Free Health Care', 'Check whether the patient is covered by Free Health Care (shown on their record). What is dispensed is used for the claim.'],
      ['Stock', 'Drug Inventory shows stock, batches and expiry. Use Bulk upload for deliveries. Stock forecast warns before you run out.'],
    ],
  },
  ADMIN: {
    title: 'Administrator',
    steps: [
      ['Hospital details', 'Departments → Hospital details: the name, address and phone printed on reports, ID cards and certificates.'],
      ['Staff', 'Staff Users: add staff one by one or with Import from Excel. Print the password slips straight away; they are shown once.'],
      ['Forgotten passwords', 'Edit the person and set a New password. This unlocks the account and signs them out on every device.'],
      ['Leavers', 'Deactivate the account of anyone who leaves, on their last day.'],
      ['ID cards', 'Staff ID Cards: print a card for each person.'],
      ['Rota, wards, lab tests', 'Keep the rota, wards and beds, and the lab tests with their normal ranges up to date.'],
      ['Training', 'Training courses: add guides and videos, choose who must take them and by when, then Publish.'],
      ['Security', 'Check the Security page and the Audit log every week: emergency access, failed sign-ins and exports.'],
      ['Reports', 'Analytics and Export data give the figures for the Ministry and for management, as Excel or CSV.'],
    ],
  },
}
GUIDES.ATTENDING_DOCTOR = { ...GUIDES.DOCTOR, title: 'Attending doctor' }
GUIDES.SURGEON = { ...GUIDES.NURSE, title: 'Surgeon' }

const ORDER = ['TRIAGE', 'DOCTOR', 'NURSE', 'LAB_TECHNICIAN', 'PHARMACIST', 'ADMIN']

const PRIVACY = [
  'Open only the records of patients you are caring for. Every record you open is logged.',
  'Never send patient names, results or photos by WhatsApp, SMS or personal email.',
  'Do not take photos of the screen. Do not print records unless needed for care.',
  'If you think someone saw information they should not have, or a signed-in phone is lost, tell the administrator straight away.',
  'Patients may ask to see their record or have it corrected: send them to the records office.',
]

const esc = (s) => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))

function printGuide(guide, support) {
  const w = window.open('', '_blank', 'width=800,height=900')
  if (!w) return
  const section = (g) => `<h2>${esc(g.title)}</h2><ol>${g.steps.map(([h, t]) => `<li><b>${esc(h)}.</b> ${esc(t)}</li>`).join('')}</ol>`
  const contact = [support?.whatsapp && `WhatsApp ${esc(support.whatsapp)}`, support?.email && esc(support.email)].filter(Boolean).join(' · ')
  w.document.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><title>Welbody: ${esc(guide.title)}</title>
<style>body{font:14px/1.45 system-ui,sans-serif;color:#0f172a;margin:32px;max-width:720px}h1{font-size:20px;margin:0 0 4px}
h2{font-size:16px;margin:20px 0 6px;border-bottom:1px solid #cbd5e1;padding-bottom:4px}ol,ul{padding-left:20px;margin:0}li{margin:5px 0}
.muted{color:#475569;font-size:12px}</style></head><body>
<h1>Welbody guide: ${esc(guide.title)}</h1><p class="muted">One page to keep at the workstation.${contact ? ` Help: ${contact}` : ''}</p>
${section(guide)}${section(EVERYONE)}<h2>Patient privacy</h2><ul>${PRIVACY.map(p => `<li>${esc(p)}</li>`).join('')}</ul>
</body></html>`)
  w.document.close()
  w.focus()
  w.print()
}

function Steps({ steps }) {
  return (
    <ol className="space-y-3">
      {steps.map(([head, text], i) => (
        <li key={head} className="flex gap-3">
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary-50 text-xs font-semibold text-primary-700">{i + 1}</span>
          <p className="text-sm text-slate-700"><span className="font-semibold text-slate-900">{head}.</span> {text}</p>
        </li>
      ))}
    </ol>
  )
}

export default function Help() {
  const { user } = useAuth()
  const mine = GUIDES[user?.role] ? user.role : 'DOCTOR'
  const [role, setRole] = useState(mine)
  const [support, setSupport] = useState(null)
  useEffect(() => { getSupport().then(r => setSupport(r.data)).catch(() => setSupport({})) }, [])
  const guide = GUIDES[role]
  const tabs = ORDER.includes(mine) ? ORDER : [mine, ...ORDER]

  return (
    <div className="space-y-6">
      <section className="card p-5" aria-labelledby="get-help">
        <h2 id="get-help" className="font-semibold text-slate-900">Get help</h2>
        <p className="mt-1 text-sm text-slate-500">
          For a problem or a question. Never send patient names, results or photos: give the hospital number or the error code shown on screen.
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          {support?.whatsapp_link && (
            <a href={support.whatsapp_link} target="_blank" rel="noopener noreferrer" className="btn-primary">
              <MessageCircle className="h-4 w-4" aria-hidden="true" /> WhatsApp {support.whatsapp}
            </a>
          )}
          {support?.whatsapp && (
            <a href={`tel:${support.whatsapp.replace(/[^\d+]/g, '')}`} className="btn-secondary">
              <Phone className="h-4 w-4" aria-hidden="true" /> Call
            </a>
          )}
          {support?.email && (
            <a href={`mailto:${support.email}`} className="btn-secondary">
              <Mail className="h-4 w-4" aria-hidden="true" /> {support.email}
            </a>
          )}
          {support && !support.whatsapp && !support.email && (
            <p className="text-sm text-slate-600">Ask your hospital administrator.</p>
          )}
        </div>
        <p className="mt-3 text-sm text-slate-600">Forgotten password or locked out? Your hospital administrator can reset it.</p>
      </section>

      <section className="card p-5" aria-labelledby="guide-title">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="guide-title" className="font-semibold text-slate-900">Guide: {guide.title}</h2>
            <p className="mt-1 text-sm text-slate-500">
              Short videos for each role are under{' '}
              <Link to="/training" className="font-medium text-primary-700 hover:underline">
                <GraduationCap className="inline h-4 w-4 -mt-0.5" aria-hidden="true" /> Training courses
              </Link>.
            </p>
          </div>
          <button type="button" onClick={() => printGuide(guide, support)} className="btn-secondary">
            <Printer className="h-4 w-4" aria-hidden="true" /> Print one-page guide
          </button>
        </div>
        <div role="tablist" aria-label="Guides by role" className="mt-4 flex flex-wrap gap-2">
          {tabs.map(r => (
            <button key={r} type="button" role="tab" aria-selected={role === r} onClick={() => setRole(r)}
              className={`rounded-full border px-3 py-1 text-sm font-medium ${role === r ? 'border-primary-600 bg-primary-600 text-white' : 'border-slate-300 text-slate-700 hover:bg-slate-50'}`}>
              {GUIDES[r].title}{r === mine ? ' (you)' : ''}
            </button>
          ))}
        </div>
        <div className="mt-5" role="tabpanel"><Steps steps={guide.steps} /></div>
        <h3 className="mt-6 mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">For everyone</h3>
        <Steps steps={EVERYONE.steps} />
      </section>

      <section className="card p-5" aria-labelledby="privacy">
        <div className="flex items-center gap-2">
          <Lock className="h-5 w-5 text-primary-600" aria-hidden="true" />
          <h2 id="privacy" className="font-semibold text-slate-900">Patient privacy</h2>
        </div>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-700">
          {PRIVACY.map(p => <li key={p}>{p}</li>)}
        </ul>
      </section>
    </div>
  )
}
