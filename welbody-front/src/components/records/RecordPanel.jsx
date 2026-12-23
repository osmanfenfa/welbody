import { useEffect, useMemo, useState } from 'react'
import { ClipboardPlus, Sparkles } from 'lucide-react'
import {
  addItem, deleteItem, getRecord, newVisit, saveSection, setVisitStatus, updateItem,
} from '../../api/records'
import { PageLoader } from '../LoadingSpinner'
import SectionCard, { TriageChip } from './SectionCard'
import { useForms } from './logic'
import { errorMessage } from '../../utils/files'
import { fmtDateTime } from '../../utils/dates'

// Emergency essentials first; the rest can be completed once the patient is safe.
const VISIT_ORDER = ['danger_signs', 'vitals', 'classification', 'assessment', 'symptoms', 'interventions',
  'investigations', 'pregnancy', 'paediatric', 'reassessments', 'visit', 'disposition', 'referral']
const PATIENT_ORDER = ['identification', 'allergies', 'next_of_kin', 'medical_history', 'medications', 'administrative']

function notApplicable(key, record, encounter) {
  const p = record.patient
  if (key === 'pregnancy') return p.sex === 'Male' || (p.age_years != null && p.age_years < 10)
  if (key === 'paediatric') return p.age_years != null && p.age_years >= 13
  if (key === 'referral') {
    const d = encounter?.sections?.disposition?.data?.disposition
    return !['Referral', 'Transfer'].includes(d) && !encounter?.sections?.referral
  }
  return false
}

export default function RecordPanel({ patientId, onChanged }) {
  const forms = useForms()
  const [version, setVersion] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: '' })
  const [picked, setPicked] = useState(null)
  const [showAll, setShowAll] = useState(false)
  const [busy, setBusy] = useState('')
  const [lastSaved, setLastSaved] = useState('') // keeps the card just saved open after the reload
  const key = `${patientId}:${version}`

  useEffect(() => {
    let live = true
    getRecord(patientId)
      .then(r => { if (live) setResult({ key, data: r.data, error: '' }) })
      .catch(e => { if (live) setResult(prev => ({ key, data: prev.data, error: errorMessage(e, 'Could not load the record') })) })
    return () => { live = false }
  }, [patientId, key])

  const record = result.data
  const sections = useMemo(() => Object.fromEntries((forms?.sections || []).map(s => [s.key, s])), [forms])
  if (!forms || !record) return result.error ? <p className="text-sm text-red-600">{result.error}</p> : <PageLoader />

  const encounter = record.encounters.find(e => e.encounter_id === picked) || record.encounters[0]
  const canEdit = new Set(record.can_edit)
  const refresh = () => { setVersion(v => v + 1); onChanged?.() }

  const handlers = (sectionKey, scope) => {
    const enc = scope === 'visit' ? encounter?.encounter_id : undefined
    const refresh = () => { setLastSaved(sectionKey); setVersion(v => v + 1); onChanged?.() }
    return {
      onSave: async (answers) => { await saveSection(patientId, sectionKey, answers, enc); refresh() },
      onAdd: async (answers) => { await addItem(patientId, sectionKey, answers, enc); refresh() },
      onUpdate: async (itemId, answers) => { await updateItem(patientId, sectionKey, itemId, answers, enc); refresh() },
      onDelete: async (itemId) => {
        try { await deleteItem(patientId, sectionKey, itemId, enc); refresh() }
        catch (e) { alert(errorMessage(e, 'Could not remove')) }
      },
    }
  }

  const visitKeys = VISIT_ORDER.filter(k => sections[k] && encounter?.sections !== undefined)
  const patientKeys = PATIENT_ORDER.filter(k => sections[k] && (record.sections[k] !== undefined || canEdit.has(k)))
  const shownVisit = visitKeys.filter(k => showAll || !notApplicable(k, record, encounter))
  const hiddenCount = visitKeys.length - shownVisit.length
  const doneCount = [...shownVisit.map(k => encounter?.sections?.[k]), ...patientKeys.map(k => record.sections[k])]
    .filter(p => p && (Array.isArray(p.data) ? p.data.length : Object.keys(p.data || {}).length)).length
  const totalCount = shownVisit.length + patientKeys.length

  const suggestion = encounter?.suggestion
  const classified = encounter?.sections?.classification?.data
  const useSuggestion = async () => {
    setBusy('suggest')
    try {
      await saveSection(patientId, 'classification', {
        ...(classified || {}), scale: 'SATS', category: suggestion.category,
        ...(suggestion.tews != null ? { score: suggestion.tews } : {}),
        reason: suggestion.reasons.join('; '),
      }, encounter.encounter_id)
      refresh()
    } catch (e) { alert(errorMessage(e, 'Could not save')) } finally { setBusy('') }
  }
  const changeStatus = async (status) => {
    setBusy('status')
    try { await setVisitStatus(encounter.encounter_id, status); refresh() }
    catch (e) { alert(errorMessage(e, 'Could not change the status')) } finally { setBusy('') }
  }
  const openVisit = async () => {
    setBusy('visit')
    try { const r = await newVisit(patientId, { visit_type: 'Follow-up' }); setPicked(r.data.encounter_id); refresh() }
    catch (e) { alert(errorMessage(e, 'Could not open a visit')) } finally { setBusy('') }
  }

  return (
    <div className="space-y-6">
      {/* The visit */}
      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-3">
          {record.encounters.length > 1 ? (
            <select className="input w-auto" aria-label="Visit" value={encounter?.encounter_id || ''} onChange={e => setPicked(e.target.value)}>
              {record.encounters.map(e => (
                <option key={e.encounter_id} value={e.encounter_id}>{e.encounter_number} · {fmtDateTime(e.created_at)}</option>
              ))}
            </select>
          ) : encounter && <p className="font-mono text-sm text-slate-700">{encounter.encounter_number}</p>}
          {encounter && <TriageChip category={encounter.category} colour={encounter.colour} size="lg" />}
          {encounter?.tews != null && <span className="text-xs text-slate-500">TEWS {encounter.tews}</span>}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {encounter && (canEdit.has('disposition')) && (
              <select className="input w-auto py-1.5 text-sm" aria-label="Visit status" value={encounter.status}
                disabled={busy === 'status'} onChange={e => changeStatus(e.target.value)}>
                {forms.statuses.map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            )}
            {!canEdit.has('disposition') && encounter && <span className="text-sm text-slate-600">{encounter.status}</span>}
            {canEdit.has('visit') && (
              <button type="button" onClick={openVisit} disabled={busy === 'visit'} className="btn-secondary py-1.5 text-sm">
                <ClipboardPlus className="h-4 w-4" aria-hidden="true" />New visit
              </button>
            )}
          </div>
        </div>
        {encounter && (
          <p className="mt-2 text-xs text-slate-500">
            Arrived {fmtDateTime(encounter.created_at)}{encounter.triaged_by ? ` · triage by ${encounter.triaged_by}` : ''}
            {encounter.arrival_type ? ` · ${encounter.arrival_type}` : ''}
          </p>
        )}

        {suggestion?.category && (
          <div className="mt-3 flex flex-wrap items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
            <Sparkles className="mt-0.5 h-4 w-4 text-primary-600" aria-hidden="true" />
            <div className="min-w-0 flex-1 text-sm">
              <p className="font-medium text-slate-800">SATS suggests <TriageChip category={suggestion.category} colour={suggestion.colour} /></p>
              <p className="text-xs text-slate-500">{suggestion.reasons.join(' · ')}. The triage officer decides.</p>
            </div>
            {canEdit.has('classification') && classified?.category !== suggestion.category && (
              <button type="button" onClick={useSuggestion} disabled={busy === 'suggest'} className="btn-secondary py-1.5 text-xs">
                Use {suggestion.category.toLowerCase()}
              </button>
            )}
          </div>
        )}
      </div>

      <p className="text-sm text-slate-600" role="status">
        <span className="font-semibold text-slate-900">{doneCount} of {totalCount}</span> sections recorded.
        {' '}Essentials are at the top; the rest can be completed when the patient is stable.
      </p>

      {encounter && (
        <div className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">This visit</h2>
          {shownVisit.map((k, i) => (
            <SectionCard key={`${encounter.encounter_id}-${k}-${version}`} section={sections[k]} payload={encounter.sections?.[k]}
              canEdit={canEdit.has(k)} defaultOpen={k === lastSaved || (i < 3 && !!encounter.sections?.[k])} {...handlers(k, 'visit')} />
          ))}
          {hiddenCount > 0 && (
            <button type="button" onClick={() => setShowAll(true)} className="text-sm font-medium text-primary-600 hover:underline">
              Show {hiddenCount} more section{hiddenCount === 1 ? '' : 's'} (pregnancy, paediatric, referral)
            </button>
          )}
        </div>
      )}

      <div className="space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">The patient (all visits)</h2>
        {patientKeys.map(k => (
          <SectionCard key={`${k}-${version}`} section={sections[k]} payload={record.sections[k]}
            canEdit={canEdit.has(k)} defaultOpen={k === lastSaved} {...handlers(k, 'patient')} />
        ))}
      </div>
    </div>
  )
}
