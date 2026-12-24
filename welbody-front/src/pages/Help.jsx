import { useEffect, useState } from 'react'
import { Lock, Mail, MessageCircle, Phone } from 'lucide-react'
import { getSupport } from '../api/ops'

const PRIVACY = [
  'Open only the records of patients you are caring for. Every record you open is logged.',
  'Never send patient names, results or photos by WhatsApp, SMS or personal email.',
  'Do not take photos of the screen. Do not print records unless needed for care.',
  'If you think someone saw information they should not have, or a signed-in phone is lost, tell the administrator straight away.',
  'Patients may ask to see their record or have it corrected: send them to the records office.',
]

export default function Help() {
  const [support, setSupport] = useState(null)
  useEffect(() => { getSupport().then(r => setSupport(r.data)).catch(() => setSupport({})) }, [])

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
