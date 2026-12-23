// Helpers for the record forms drawn from the server's definition (GET /records/forms).
import { useEffect, useState } from 'react'
import { getForms } from '../../api/records'
import { cacheGet, cacheSet } from '../../utils/offline'

let formsPromise = null

// The definitions, fetched once per page load (and kept for offline use).
export function useForms() {
  const [forms, setForms] = useState(() => cacheGet('record-forms'))
  useEffect(() => {
    if (!formsPromise) {
      formsPromise = getForms().then(r => { cacheSet('record-forms', r.data); return r.data })
        .catch(err => { formsPromise = null; throw err })
    }
    let live = true
    formsPromise.then(data => { if (live) setForms(data) }).catch(() => {})
    return () => { live = false }
  }, [])
  return forms
}

export function choicesFor(field, values) {
  if (field.options) return field.options
  const src = field.options_from
  return src ? (src.map[values[src.field]] || []) : []
}

export function isShown(field, values) {
  const cond = field.show_if
  if (!cond) return true
  const other = values[cond.field]
  return Array.isArray(other) ? other.some(v => cond.in.includes(v)) : cond.in.includes(other)
}

export function formatValue(field, value) {
  if (value === undefined || value === null || value === '') return null
  if (Array.isArray(value)) return value.join(', ')
  if (field.type === 'datetime') {
    const d = new Date(value)
    return Number.isNaN(d.getTime()) ? value : d.toLocaleString()
  }
  return field.unit ? `${value} ${field.unit}` : String(value)
}

// Answers for the server: only questions that are asked, without blanks.
export function answersFor(section, values) {
  const out = {}
  for (const field of section.fields) {
    if (field.computed || !isShown(field, values)) continue
    const v = values[field.key]
    if (v === undefined || v === null || v === '' || (Array.isArray(v) && !v.length)) continue
    out[field.key] = typeof v === 'string' ? v.trim() : v
  }
  return out
}
