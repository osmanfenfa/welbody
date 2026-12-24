// Small building blocks so every form in the app looks and behaves the same:
// labels above fields, two columns on wider screens, actions bottom-right.
import { Children, cloneElement, isValidElement, useId } from 'react'
import { AlertCircle } from 'lucide-react'

export function FormGrid({ children, cols = 2 }) {
  const grid = cols === 3 ? 'sm:grid-cols-3' : cols === 1 ? '' : 'sm:grid-cols-2'
  return <div className={`grid grid-cols-1 ${grid} gap-x-4 gap-y-4`}>{children}</div>
}

const FIELD_TAGS = new Set(['input', 'select', 'textarea'])

// Ties the label (and hint) to the field inside, so screen readers announce them.
function linkField(children, id, hintId, required) {
  const only = Children.count(children) === 1 ? Children.only(children) : null
  if (!isValidElement(only) || !FIELD_TAGS.has(only.type)) return { children, htmlFor: undefined }
  const fieldId = only.props.id || id
  return {
    htmlFor: fieldId,
    children: cloneElement(only, {
      id: fieldId,
      // Phones show the number keypad for number fields.
      ...(only.type === 'input' && only.props.type === 'number' && !only.props.inputMode
        ? { inputMode: /any|\./.test(String(only.props.step ?? '')) ? 'decimal' : 'numeric' } : {}),
      'aria-describedby': only.props['aria-describedby'] || hintId,
      'aria-required': only.props['aria-required'] ?? (required || undefined),
    }),
  }
}

export function Field({ label, required, full, span, children, hint }) {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const linked = linkField(children, id, hintId, required)
  // Written out in full so Tailwind sees the class names.
  const width = full ? 'sm:col-span-full' : span === 2 ? 'sm:col-span-2' : ''
  return (
    <div className={width}>
      {label && (
        <label className="label" htmlFor={linked.htmlFor}>
          {label}{required && <span className="text-red-500 ml-0.5" aria-hidden="true">*</span>}
        </label>
      )}
      {linked.children}
      {hint && <p id={hintId} className="mt-1 text-xs text-slate-400">{hint}</p>}
    </div>
  )
}

export function FormError({ error }) {
  if (!error) return null
  return (
    <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
      <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" /><span>{error}</span>
    </div>
  )
}

export function FormActions({ saving, label = 'Save', savingLabel = 'Saving…', onCancel, disabled, icon }) {
  const Icon = icon
  return (
    <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
      {onCancel && <button type="button" onClick={onCancel} className="btn-secondary">Cancel</button>}
      <button type="submit" disabled={saving || disabled} className="btn-primary">
        {Icon && <Icon className="h-4 w-4" />}{saving ? savingLabel : label}
      </button>
    </div>
  )
}

// A row of equal buttons for a small set of choices (priority, role, category).
export function Segmented({ options, value, onChange, size = 'md' }) {
  const pad = size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-3 py-2 text-sm'
  return (
    <div role="group" className="flex rounded-lg border border-slate-200 bg-slate-50 p-0.5">
      {options.map(o => {
        const opt = typeof o === 'string' ? { value: o, label: o } : o
        const active = value === opt.value
        return (
          <button type="button" key={opt.value} onClick={() => onChange(opt.value)} aria-pressed={active}
            className={`flex-1 inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition ${pad} ${active ? 'bg-white text-primary-700 shadow-sm ring-1 ring-slate-200' : 'text-slate-500 hover:text-slate-700'}`}>
            {opt.icon && <opt.icon className="h-4 w-4" />}{opt.label}
          </button>
        )
      })}
    </div>
  )
}
