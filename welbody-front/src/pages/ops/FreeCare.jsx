// Free Health Care: check and enrol patients, and the monthly claim of medicines given free.
import { useState } from 'react'
import { Download } from 'lucide-react'
import { freeCareClaims, freeCareClaimsCsv } from '../../api/ops'
import { useAuth } from '../../contexts/AuthContext'
import PatientPicker from '../../components/PatientPicker'
import FreeCarePanel from '../../components/FreeCarePanel'
import { FormError } from '../../components/form'
import { LoadError, SectionTitle, Stat, Table, Tabs } from '../../components/ui'
import { PageLoader } from '../../components/LoadingSpinner'
import { attempt, todayISO, useApi } from '../../utils/useApi'
import { downloadBlob } from '../../utils/files'
import { fmtDate } from '../../utils/dates'

const money = (n) => (n == null ? '—' : Number(n).toLocaleString(undefined, { maximumFractionDigits: 2 }))

function Check() {
  const [pid, setPid] = useState('')
  return (
    <div className="card mx-auto max-w-2xl space-y-3 p-4">
      <SectionTitle hint="Pregnant women, breastfeeding mothers and children under five get care free.">Check a patient</SectionTitle>
      <PatientPicker value={pid} onChange={setPid} required={false} />
      {pid && <FreeCarePanel key={pid} patientId={pid} />}
    </div>
  )
}

function Claims() {
  const [month, setMonth] = useState(todayISO().slice(0, 7))
  const { data, error, loading, reload } = useApi(() => freeCareClaims(month), month)
  const [dlError, setDlError] = useState('')
  const [view, setView] = useState('programmes')
  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <div><label className="label" htmlFor="fc-month">Month</label><input id="fc-month" type="month" className="input" value={month} onChange={e => e.target.value && setMonth(e.target.value)} /></div>
        <button type="button" className="btn-secondary" disabled={!data?.lines?.length} onClick={() => attempt(async () => downloadBlob(await freeCareClaimsCsv(month), `free-care-claims-${month}.csv`), setDlError, 'Download failed')}>
          <Download className="h-4 w-4" aria-hidden="true" />Download claim (CSV)
        </button>
      </div>
      <LoadError error={error} onRetry={reload} /><FormError error={dlError} />
      {loading ? <PageLoader /> : data && (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat label="Medicines given" value={data.lines.length} />
            <Stat label="Patients" value={new Set(data.lines.map(l => l.patient_id)).size} />
            <Stat label="Claim value" value={money(data.total_cost)} tone="blue" />
            <Stat label="Enrolled now" value={data.enrolled_now} tone="green" />
          </div>
          <Tabs value={view} onChange={setView} tabs={[{ value: 'programmes', label: 'By programme' }, { value: 'medicines', label: 'By medicine' }, { value: 'lines', label: 'Every item' }]} />
          {view === 'programmes' && (
            <Table head={['Programme', 'Patients', 'Items', 'Value']} empty={data.programmes.length ? null : 'No free-care medicines given this month.'}>
              {data.programmes.map(p => (
                <tr key={p.programme}><td className="table-td font-medium text-slate-900">{p.programme}</td><td className="table-td tabular-nums">{p.patients}</td>
                  <td className="table-td tabular-nums">{p.items}</td><td className="table-td tabular-nums">{money(p.cost)}{p.uncosted_items ? <span className="block text-[10px] text-amber-600">{p.uncosted_items} without a price</span> : null}</td></tr>
              ))}
            </Table>
          )}
          {view === 'medicines' && (
            <Table head={['Medicine', 'Quantity', 'Value']} empty={data.medicines.length ? null : 'Nothing this month.'}>
              {data.medicines.map(m => <tr key={m.medicine}><td className="table-td font-medium text-slate-900">{m.medicine}</td><td className="table-td tabular-nums">{m.quantity}</td><td className="table-td tabular-nums">{money(m.cost)}</td></tr>)}
            </Table>
          )}
          {view === 'lines' && (
            <Table head={['Date', 'Patient no.', 'Medicine', 'Qty', ['Programme', 'hidden sm:table-cell'], 'Value']} empty={data.lines.length ? null : 'Nothing this month.'}>
              {data.lines.map(l => (
                <tr key={l.prescription_id}><td className="table-td whitespace-nowrap">{fmtDate(l.date)}</td><td className="table-td">{l.hospital_number || '—'}</td>
                  <td className="table-td">{l.medicine}{l.strength ? <span className="text-slate-400"> {l.strength}</span> : null}</td><td className="table-td tabular-nums">{l.quantity}</td>
                  <td className="table-td hidden sm:table-cell">{l.programme}</td><td className="table-td tabular-nums">{money(l.line_cost)}</td></tr>
              ))}
            </Table>
          )}
          <p className="text-xs text-slate-500">Values use each medicine's unit cost from the drug list. Set a unit cost on any medicine marked “without a price”.</p>
        </>
      )}
    </div>
  )
}

export default function FreeCare() {
  const { can } = useAuth()
  const tabs = [...(can('freecare.enrol') ? [{ value: 'check', label: 'Check & enrol' }] : []), ...(can('freecare.claims') ? [{ value: 'claims', label: 'Monthly claim' }] : [])]
  const [tab, setTab] = useState(tabs[0]?.value || 'check')
  return (
    <div className="space-y-3">
      {tabs.length > 1 && <div className="mx-auto max-w-5xl"><Tabs tabs={tabs} value={tab} onChange={setTab} label="Free care" /></div>}
      {tab === 'claims' ? <Claims /> : <Check />}
    </div>
  )
}
