// The API stores and returns times as UTC without a zone suffix ("2026-12-22T10:00:00").
// JavaScript would read such a string as local time, so mark it as UTC first.
export function parseServerDate(value) {
  if (!value) return null
  if (value instanceof Date) return value
  const s = String(value)
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`)
}

export const fmtDate = (v) => { const d = parseServerDate(v); return d ? d.toLocaleDateString() : '—' }
export const fmtTime = (v) => { const d = parseServerDate(v); return d ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '' }
export const fmtDateTime = (v) => { const d = parseServerDate(v); return d ? `${d.toLocaleDateString()} ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : '—' }
