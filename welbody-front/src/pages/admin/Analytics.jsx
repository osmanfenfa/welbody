import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Users, UserPlus, Calendar, Stethoscope, FlaskConical, Pill, ClipboardList, AlertTriangle, MessageSquareWarning, Download } from 'lucide-react'
import { getAnalytics } from '../../api/admin'
import { useAuth } from '../../contexts/AuthContext'
import StatCard from '../../components/StatCard'
import { PageLoader } from '../../components/LoadingSpinner'
import { BarList, DailyLineChart, DataTable } from '../../components/charts'

const RANGES = [7, 30, 90, 365]

function Panel({ title, subtitle, children }) {
  return (
    <div className="card p-5">
      <h3 className="font-semibold text-slate-900 text-sm">{title}</h3>
      {subtitle && <p className="text-xs text-slate-400 mb-3">{subtitle}</p>}
      <div className={subtitle ? '' : 'mt-3'}>{children}</div>
    </div>
  )
}

const pct = (v) => (v == null ? '—' : `${v}%`)
const sum = (series) => series.reduce((s, d) => s + d.count, 0)

export default function Analytics() {
  const { pageOn } = useAuth()
  const [days, setDays] = useState(30)
  const [result, setResult] = useState({ days: null, data: null, error: '' })
  const [asTable, setAsTable] = useState(false)

  useEffect(() => {
    getAnalytics({ days })
      .then(r => setResult({ days, data: r.data, error: '' }))
      .catch(() => setResult({ days, data: null, error: 'Could not load analytics.' }))
  }, [days])
  const loading = result.days !== days
  const { data, error } = result

  const k = data?.kpis
  const daily = data?.daily
  const b = data?.breakdown

  return (
    <div>
      <div className="flex flex-col sm:flex-row sm:items-center gap-3 mb-6">
        <div className="flex gap-2 flex-1">
          {RANGES.map(r => (
            <button key={r} onClick={() => setDays(r)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${days === r ? 'bg-primary-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'}`}>
              {r === 365 ? '12 months' : `${r} days`}
            </button>
          ))}
        </div>
        <button onClick={() => setAsTable(t => !t)} className="btn-secondary text-xs">{asTable ? 'Show charts' : 'Show as tables'}</button>
        {pageOn('/admin/export') && <Link to="/admin/export" className="btn-secondary text-xs"><Download className="h-4 w-4" />Export data</Link>}
      </div>

      {loading ? <PageLoader /> : error ? <p className="text-red-600 text-sm">{error}</p> : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
            <StatCard label="Patients (all time)" value={k.patients_total} icon={Users} color="primary" trend={`${k.patients_new} new in period`} />
            <StatCard label="Appointments in period" value={k.appointments} icon={Calendar} color="blue"
              trend={`${k.appointments_today} today · ${pct(k.appointment_completion_rate)} completed · ${pct(k.no_show_rate)} no-show`} />
            <StatCard label="Consultations in period" value={k.consultations} icon={Stethoscope} color="green" />
            <StatCard label="Active staff" value={k.staff_active} icon={UserPlus} color="purple" trend={`${k.departments} departments`} />
            <StatCard label="Lab requests in period" value={k.lab_requests} icon={FlaskConical} color="orange"
              trend={`${k.lab_open} open now · avg turnaround ${k.lab_avg_turnaround_hours ?? '—'} h`} />
            <StatCard label="Prescriptions in period" value={k.prescriptions} icon={Pill} color="primary" trend={`${k.prescriptions_pending} waiting at pharmacy`} />
            <StatCard label="Active care assignments" value={k.assignments_active} icon={ClipboardList} color="blue" />
            <StatCard label="Open complaints" value={k.open_complaints} icon={MessageSquareWarning} color={k.open_complaints ? 'red' : 'green'}
              trend={`${k.open_suggestions} open suggestions`} />
          </div>

          {asTable ? (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <Panel title="Daily activity">
                <DataTable columns={['Date', 'New patients', 'Appointments', 'Consultations', 'Lab requests']}
                  rows={daily.patients.map((d, i) => [d.date, d.count, daily.appointments[i].count, daily.consultations[i].count, daily.lab_requests[i].count])} />
              </Panel>
              {[
                ['Top diagnoses', b.top_diagnoses], ['Most requested lab tests', b.top_lab_tests], ['Most prescribed medications', b.top_medications],
                ['Doctor workload (appointments)', b.doctor_workload], ['Triage priority', b.triage_priority], ['Appointments by status', b.appointments_by_status],
                ['Lab requests by status', b.lab_by_status], ['Prescriptions by status', b.prescriptions_by_status],
                ['Patients by department', b.patients_by_department], ['Active staff by role', b.staff_by_role],
              ].map(([title, items]) => (
                <Panel key={title} title={title}><DataTable columns={['', 'Count']} rows={items.map(i => [String(i.label).replace(/_/g, ' '), i.count])} /></Panel>
              ))}
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
                <Panel title="New patients per day" subtitle={`${sum(daily.patients)} in the last ${days} days`}><DailyLineChart data={daily.patients} label="New patients per day" /></Panel>
                <Panel title="Appointments per day" subtitle={`${sum(daily.appointments)} scheduled in the period`}><DailyLineChart data={daily.appointments} label="Appointments per day" /></Panel>
                <Panel title="Consultations per day" subtitle={`${sum(daily.consultations)} in the period`}><DailyLineChart data={daily.consultations} label="Consultations per day" /></Panel>
                <Panel title="Lab requests per day" subtitle={`${sum(daily.lab_requests)} in the period`}><DailyLineChart data={daily.lab_requests} label="Lab requests per day" /></Panel>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                <Panel title="Top diagnoses"><BarList items={b.top_diagnoses} /></Panel>
                <Panel title="Most requested lab tests"><BarList items={b.top_lab_tests} /></Panel>
                <Panel title="Most prescribed medications"><BarList items={b.top_medications} /></Panel>
                <Panel title="Doctor workload" subtitle="Appointments in the period"><BarList items={b.doctor_workload} /></Panel>
                <Panel title="Triage priority"><BarList items={b.triage_priority} /></Panel>
                <Panel title="Appointments by status"><BarList items={b.appointments_by_status} /></Panel>
                <Panel title="Lab requests by status"><BarList items={b.lab_by_status} /></Panel>
                <Panel title="Patients by department" subtitle="All time"><BarList items={b.patients_by_department} /></Panel>
                <Panel title="Active staff by role"><BarList items={b.staff_by_role} /></Panel>
              </div>
            </>
          )}

          <div className="card mt-4">
            <div className="px-5 py-4 border-b border-slate-100 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-orange-500" />
              <h3 className="font-semibold text-slate-900 text-sm">Drugs at or below reorder level ({k.low_stock_drugs})</h3>
            </div>
            {data.low_stock.length === 0 ? <p className="px-5 py-6 text-sm text-slate-400">Stock levels are healthy.</p> : (
              <DataTable columns={['Drug', 'Strength', 'In stock', 'Reorder level']}
                rows={data.low_stock.map(d => [d.name, d.strength || '—', d.quantity_in_stock, d.reorder_level])} />
            )}
          </div>
        </>
      )}
    </div>
  )
}
