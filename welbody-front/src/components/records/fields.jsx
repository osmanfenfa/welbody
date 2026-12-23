// Draws record sections from the server's definition (GET /records/forms):
// one form engine for every section, so choice lists live in one place.
import { useId, useState } from 'react'
import { FormActions, FormError } from '../form'
import { answersFor, choicesFor, formatValue, isShown } from './logic'

const BUTTON_CHOICE_LIMIT = 4

function Choice({ options, value, onChange, label }) {
  // Short choice lists as buttons: one tap, and tapping the chosen one clears it.
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {options.map(o => {
        const on = value === o
        return (
          <button type="button" key={o} aria-pressed={on} onClick={() => onChange(on ? '' : o)}
            className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition ${on
              ? 'border-primary-600 bg-primary-600 text-white'
              : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'}`}>
            {o}
          </button>
        )
      })}
    </div>
  )
}

function MultiChoice({ options, value, onChange, label }) {
  const picked = Array.isArray(value) ? value : []
  const toggle = (o) => onChange(picked.includes(o) ? picked.filter(x => x !== o) : [...picked, o])
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {options.map(o => {
        const on = picked.includes(o)
        return (
          <label key={o} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-sm transition ${on
            ? 'border-primary-300 bg-primary-50 text-primary-800' : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'}`}>
            <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-primary-600" checked={on} onChange={() => toggle(o)} />
            {o}
          </label>
        )
      })}
    </div>
  )
}

export function FieldInput({ field, values, onChange, error }) {
  const id = useId()
  const value = values[field.key] ?? ''
  const set = (v) => onChange(field.key, v)
  const listId = field.suggestions ? `${id}-list` : undefined
  const errId = error ? `${id}-err` : undefined
  const common = { id, 'aria-invalid': error ? true : undefined, 'aria-describedby': errId }
  let control
  let grouped = ['yesno', 'multiselect'].includes(field.type)

  if (field.type === 'yesno') {
    control = <Choice options={['Yes', 'No']} value={value} onChange={set} label={field.label} />
  } else if (field.type === 'select') {
    const options = choicesFor(field, values)
    if (!options.length) {
      control = <input {...common} className="input" value={value} onChange={e => set(e.target.value)} />
    } else if (options.length <= BUTTON_CHOICE_LIMIT && options.every(o => o.length <= 22)) {
      grouped = true
      control = <Choice options={options} value={value} onChange={set} label={field.label} />
    } else {
      control = (
        <select {...common} className="input" value={value} onChange={e => set(e.target.value)}>
          <option value="">—</option>
          {options.map(o => <option key={o} value={o}>{o}</option>)}
        </select>
      )
    }
  } else if (field.type === 'multiselect') {
    control = <MultiChoice options={choicesFor(field, values)} value={value} onChange={set} label={field.label} />
  } else if (field.type === 'textarea') {
    control = <textarea {...common} className="input" rows={2} value={value} onChange={e => set(e.target.value)} />
  } else {
    const type = { number: 'number', integer: 'number', date: 'date', time: 'time', datetime: 'datetime-local' }[field.type] || 'text'
    control = (
      <div className="relative">
        <input {...common} className={`input ${field.unit ? 'pr-14' : ''}`} type={type} value={value}
          step={field.type === 'integer' ? 1 : field.type === 'number' ? 'any' : undefined}
          min={field.min} max={field.max} inputMode={field.type === 'integer' ? 'numeric' : field.type === 'number' ? 'decimal' : undefined}
          placeholder={field.placeholder} list={listId} onChange={e => set(e.target.value)} />
        {field.unit && <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-slate-400">{field.unit}</span>}
        {listId && <datalist id={listId}>{field.suggestions.map(s => <option key={s} value={s} />)}</datalist>}
      </div>
    )
  }

  return (
    <div className={field.full || field.type === 'multiselect' ? 'sm:col-span-full' : ''}>
      {grouped
        ? <p className="label">{field.label}{field.required && <span className="text-red-500 ml-0.5" aria-hidden="true">*</span>}</p>
        : <label className="label" htmlFor={id}>{field.label}{field.required && <span className="text-red-500 ml-0.5" aria-hidden="true">*</span>}</label>}
      {control}
      {error && <p id={errId} className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  )
}

export function SectionForm({ section, initial, onSave, onCancel, saveLabel = 'Save' }) {
  const [values, setValues] = useState(() => ({ ...(initial || {}) }))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const change = (key, v) => setValues(prev => ({ ...prev, [key]: v }))

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true); setError(''); setFieldErrors({})
    try {
      await onSave(answersFor(section, values))
    } catch (err) {
      const detail = err?.response?.data?.detail
      if (detail?.fields) { setFieldErrors(detail.fields); setError(detail.message) }
      else setError(typeof detail === 'string' ? detail : 'Could not save. Check the connection and try again.')
    } finally { setSaving(false) }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError error={error} />
      <div className="grid grid-cols-1 gap-x-4 gap-y-4 sm:grid-cols-2">
        {section.fields.filter(f => !f.computed && isShown(f, values)).map(f => (
          <FieldInput key={f.key} field={f} values={values} onChange={change} error={fieldErrors[f.key]} />
        ))}
      </div>
      <FormActions saving={saving} onCancel={onCancel} label={saveLabel} />
    </form>
  )
}

export function SectionView({ section, data }) {
  const rows = section.fields
    .map(f => [f, formatValue(f, data?.[f.key])])
    .filter(([, v]) => v !== null)
  if (!rows.length) return <p className="text-sm text-slate-400">Nothing recorded yet.</p>
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
      {rows.map(([f, v]) => (
        <div key={f.key} className={f.full || f.type === 'textarea' ? 'sm:col-span-2' : ''}>
          <dt className="text-xs text-slate-500">{f.label}</dt>
          <dd className="whitespace-pre-wrap text-sm text-slate-900">{v}</dd>
        </div>
      ))}
    </dl>
  )
}
