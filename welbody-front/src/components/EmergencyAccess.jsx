import { useState } from 'react'
import { Siren } from 'lucide-react'
import { requestEmergencyAccess } from '../api/doctors'
import { Field, FormError } from './form'
import { errorMessage } from '../utils/files'
import { useT } from '../i18n/I18nProvider'

// Shown instead of a record the doctor may not open (403 care_team_only).
export default function EmergencyAccess({ denied, hours = 4, onGranted }) {
  const { t } = useT()
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true); setError('')
    try { await requestEmergencyAccess(denied.patient_id, reason.trim()); onGranted() }
    catch (err) { setError(errorMessage(err, t('common.error'))) }
    finally { setSaving(false) }
  }

  return (
    <div className="mx-auto max-w-lg card p-6">
      <div className="flex items-start gap-3">
        <div className="rounded-full bg-red-50 p-2"><Siren className="h-5 w-5 text-red-600" aria-hidden="true" /></div>
        <div>
          <h2 className="text-base font-semibold text-slate-900">{denied.patient_name || denied.patient_id}</h2>
          <p className="text-sm text-slate-600">{t('emergency.notInCare')}</p>
        </div>
      </div>
      <form onSubmit={submit} className="mt-4 space-y-3">
        <p className="text-sm text-slate-600">{t('emergency.explain', { hours })}</p>
        <FormError error={error} />
        <Field label={t('emergency.reason')} required>
          <textarea className="input" rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
            placeholder={t('emergency.reasonPlaceholder')} minLength={10} maxLength={500} required />
        </Field>
        <div className="flex justify-end">
          <button type="submit" className="btn-danger" disabled={saving || reason.trim().length < 10}>
            <Siren className="h-4 w-4" aria-hidden="true" />{t('emergency.open')}
          </button>
        </div>
      </form>
    </div>
  )
}
