import { useCallback, useEffect, useMemo, useState } from 'react'
import { IdCard, Printer, Ban, Search, Info } from 'lucide-react'
import { listBadges, printBadgeCards, revokeBadge } from '../../api/admin'
import Badge from '../../components/Badge'
import { PageLoader } from '../../components/LoadingSpinner'
import EmptyState from '../../components/EmptyState'
import { fmtDate, fmtDateTime } from '../../utils/dates'
import { blobErrorMessage, errorMessage, openBlob } from '../../utils/files'

// What the card would print as blank: photo, phone, address.
function missingDetails(s) {
  const missing = [!s.has_photo && 'photo', !s.phone && 'phone', !s.address && 'address'].filter(Boolean)
  if (!missing.length) return ''
  return missing.length === 1 ? missing[0] : `${missing.slice(0, -1).join(', ')} and ${missing.at(-1)}`
}

export default function IdCards() {
  const [staff, setStaff] = useState([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState([])
  const [search, setSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    listBadges().then(r => setStaff(r.data.staff || [])).finally(() => setLoading(false))
  }, [])
  useEffect(() => { load() }, [load])

  const eligible = useMemo(() => staff.filter(s => s.can_have_badge && s.is_active), [staff])
  const shown = eligible.filter(s => `${s.name} ${s.username} ${s.role}`.toLowerCase().includes(search.toLowerCase()))
  const toggle = (id) => setSelected(s => (s.includes(id) ? s.filter(x => x !== id) : [...s, id]))

  const print = async (ids) => {
    const reprints = staff.filter(s => ids.includes(s.user_id) && s.badge).length
    if (reprints && !confirm(`${reprints} of these staff already have a card. Their old card will stop working. Continue?`)) return
    setBusy(true); setMessage(null)
    try {
      openBlob(await printBadgeCards({ user_ids: ids, login_url: window.location.origin }))
      setMessage({ ok: true, text: `${ids.length} card(s) ready. Print on A4 and cut along the borders.` })
      setSelected([])
      load()
    } catch (e) {
      setMessage({ ok: false, text: await blobErrorMessage(e, 'Could not create the cards') })
    } finally { setBusy(false) }
  }

  const revoke = async (s) => {
    if (!confirm(`Revoke ${s.name}'s ID card? It will stop signing in immediately.`)) return
    try { await revokeBadge(s.user_id); load() } catch (e) { alert(errorMessage(e, 'Could not revoke')) }
  }

  if (loading) return <PageLoader />

  return (
    <div>
      <div className="card p-4 mb-4 flex gap-3 bg-blue-50 border-blue-200">
        <Info className="h-5 w-5 text-blue-600 shrink-0 mt-0.5" />
        <div className="text-sm text-blue-900 space-y-1">
          <p>Each card has a QR code that signs its holder in: scan it with the phone camera or with <b>Sign in with ID card</b> on the login page.</p>
          <p>Treat a card like a door key. If one is lost, revoke it here. Printing a new card cancels the old one. Admin accounts sign in with a password only.</p>
          <p>On a phone or computer the card holder has not used before, the card also asks for their password once.</p>
        </div>
      </div>

      <div className="flex flex-col sm:flex-row gap-3 mb-4">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search staff…" value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <button onClick={() => setSelected(selected.length === shown.length ? [] : shown.map(s => s.user_id))} className="btn-secondary">
          {selected.length === shown.length && shown.length ? 'Clear selection' : 'Select all'}
        </button>
        <button onClick={() => print(selected)} disabled={busy || !selected.length} className="btn-primary">
          <Printer className="h-4 w-4" />{busy ? 'Preparing…' : `Print ${selected.length || ''} card${selected.length === 1 ? '' : 's'}`}
        </button>
      </div>

      {message && (
        <p className={`text-sm rounded-lg px-3 py-2 mb-4 border ${message.ok ? 'text-green-700 bg-green-50 border-green-200' : 'text-red-600 bg-red-50 border-red-200'}`}>{message.text}</p>
      )}

      <div className="card overflow-hidden">
        {shown.length === 0 ? <EmptyState title="No staff" description="Add staff in Staff Users first." /> : (
          <div className="divide-y divide-slate-100">
            {shown.map(s => (
              <div key={s.user_id} className="px-5 py-3 flex flex-col sm:flex-row sm:items-center gap-3">
                <label className="flex items-center gap-3 flex-1 min-w-0 cursor-pointer">
                  <input type="checkbox" checked={selected.includes(s.user_id)} onChange={() => toggle(s.user_id)} className="rounded" />
                  <div className="p-2 bg-slate-100 rounded-lg"><IdCard className="h-4 w-4 text-slate-500" /></div>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900">{s.name} <span className="text-xs text-slate-400 font-mono">{s.user_id}</span></p>
                    <p className="text-xs text-slate-500">{s.role.replace(/_/g, ' ')}{s.department_name ? ` · ${s.department_name}` : ''}</p>
                    {missingDetails(s) && (
                      <p className="text-xs text-amber-700 mt-0.5">Not on the card yet: {missingDetails(s)} (add in Staff Users)</p>
                    )}
                  </div>
                </label>
                <div className="flex items-center gap-2 shrink-0 text-xs">
                  {s.badge ? (
                    <>
                      <span className="text-slate-500">Card issued {fmtDate(s.badge.issued_at)}{s.badge.last_used_at ? ` · last used ${fmtDateTime(s.badge.last_used_at)}` : ' · not used yet'}</span>
                      <Badge label="active card" color="green" />
                      <button onClick={() => print([s.user_id])} className="btn-ghost text-xs py-1 px-2"><Printer className="h-3 w-3" />Reprint</button>
                      <button onClick={() => revoke(s)} className="text-xs py-1 px-2 rounded-lg text-red-600 hover:bg-red-50 flex items-center gap-1"><Ban className="h-3 w-3" />Revoke</button>
                    </>
                  ) : (
                    <>
                      <Badge label="no card" color="gray" />
                      <button onClick={() => print([s.user_id])} className="btn-ghost text-xs py-1 px-2"><Printer className="h-3 w-3" />Print</button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
