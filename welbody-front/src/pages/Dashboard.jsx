import { useEffect, useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import StatCard from '../components/StatCard'
import { PageLoader } from '../components/LoadingSpinner'
import Badge from '../components/Badge'
import { Paged } from '../components/ui'
import {
  Users, Calendar, FlaskConical, Pill, Activity,
  ClipboardList, Building2, MessageSquareWarning, BarChart3, Download
} from 'lucide-react'
import { getDashboard } from '../api/laboratory'
import { getTodayAppts } from '../api/appointments'
import { listPatients } from '../api/patients'
import { getMyAssignments } from '../api/nursing'
import { getAnalytics } from '../api/admin'
import { pharmacySummary } from '../api/pharmacy'
import { Link } from 'react-router-dom'
import { parseServerDate, fmtTime } from '../utils/dates'

// Appointments switched off for this hospital: nothing to ask the server for.
const todaysAppointments = (on) => (on ? getTodayAppts() : Promise.resolve({ data: { appointments: [] } }))

function AdminDashboard() {
  const { pageOn } = useAuth()
  const showAppts = pageOn('/appointments')
  const [k, setK] = useState(null)
  const [appts, setAppts] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    Promise.all([getAnalytics({ days: 30 }), todaysAppointments(showAppts)])
      .then(([an, a]) => { setK(an.data.kpis); setAppts(a.data.appointments.slice(0, 5)) })
      .finally(() => setLoading(false))
  }, [showAppts])
  if (loading) return <PageLoader />
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <StatCard label="Active Staff" value={k?.staff_active} icon={Users} color="primary" trend={`${k?.departments ?? 0} departments`} />
        {showAppts && <StatCard label="Appointments Today" value={k?.appointments_today} icon={Calendar} color="blue" />}
        <StatCard label="Patients" value={k?.patients_total} icon={Building2} color="green" trend={`${k?.patients_new ?? 0} new in 30 days`} />
        <StatCard label="Open Complaints" value={k?.open_complaints} icon={MessageSquareWarning} color={k?.open_complaints ? 'red' : 'purple'} trend={`${k?.open_suggestions ?? 0} open suggestions`} />
      </div>
      <div className="flex gap-2 mb-4">
        <Link to="/admin/analytics" className="btn-secondary text-xs"><BarChart3 className="h-4 w-4" />Full analytics</Link>
        {pageOn('/admin/export') && <Link to="/admin/export" className="btn-secondary text-xs"><Download className="h-4 w-4" />Export data</Link>}
      </div>
      {showAppts && <TodayAppointments appts={appts} />}
    </>
  )
}

function DoctorDashboard() {
  const { pageOn } = useAuth()
  const showAppts = pageOn('/appointments')
  const [appts, setAppts] = useState([])
  const [patients, setPatients] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    Promise.all([todaysAppointments(showAppts), listPatients({ limit: 5 })])
      .then(([a, p]) => { setAppts(a.data.appointments.slice(0, 5)); setPatients(p.data.patients || []) })
      .finally(() => setLoading(false))
  }, [showAppts])
  if (loading) return <PageLoader />
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        {showAppts && <StatCard label="Appointments Today" value={appts.length} icon={Calendar} color="blue" />}
        <StatCard label="Patients" value={patients.length} icon={Users} color="primary" />
        <StatCard label="Pending Results" value="—" icon={FlaskConical} color="orange" />
      </div>
      {showAppts && <TodayAppointments appts={appts} />}
    </>
  )
}

function LabDashboard() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => { getDashboard().then(r => setData(r.data)).finally(() => setLoading(false)) }, [])
  if (loading) return <PageLoader />
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
      <StatCard label="Pending Tests" value={data?.pending ?? 0} icon={FlaskConical} color="orange" />
      <StatCard label="In Progress" value={data?.in_progress ?? 0} icon={Activity} color="blue" />
      <StatCard label="Completed Today" value={data?.completed_today ?? 0} icon={ClipboardList} color="green" />
    </div>
  )
}

function NurseDashboard() {
  const [assignments, setAssignments] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => { getMyAssignments({ limit: 500 }).then(r => setAssignments(r.data?.assignments || [])).finally(() => setLoading(false)) }, [])
  if (loading) return <PageLoader />
  return (
    <>
      <div className="grid grid-cols-2 gap-4 mb-6">
        <StatCard label="Assigned Patients" value={assignments.length} icon={Users} color="primary" />
        <StatCard label="Active Assignments" value={assignments.filter(a => a.status === 'active').length} icon={Activity} color="green" />
      </div>
      <div className="card">
        <div className="px-5 py-4 border-b border-slate-100">
          <h2 className="font-semibold text-slate-900">My Patients</h2>
        </div>
        <Paged step={8} className="divide-y divide-slate-100">
          {assignments.map(a => (
            <div key={a.assignment_id} className="px-5 py-3 flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-slate-800">{a.patient_name || a.patient_id}</p>
                <p className="text-xs text-slate-500">{a.task_description || 'No task description'}</p>
              </div>
              <Badge status={a.status} />
            </div>
          ))}
          {assignments.length === 0 && <p className="px-5 py-8 text-center text-sm text-slate-400">No assignments yet</p>}
        </Paged>
      </div>
    </>
  )
}

function PharmacistDashboard() {
  const [data, setData] = useState(null)
  useEffect(() => { pharmacySummary().then(r => setData(r.data)).catch(() => setData({})) }, [])
  if (!data) return <PageLoader />
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-4">
        <StatCard label="Pending Prescriptions" value={data.pending} icon={Pill} color="primary" />
        <StatCard label="Dispensed Today" value={data.dispensed_today} icon={ClipboardList} color="green" />
        <StatCard label="Low Stock Drugs" value={data.low_stock} icon={Activity} color="orange" />
      </div>
      <Link to="/pharmacy" className="btn-primary">Open prescription queue</Link>
    </>
  )
}

function TriageDashboard() {
  const { pageOn } = useAuth()
  const showAppts = pageOn('/appointments')
  const [patients, setPatients] = useState([])
  const [total, setTotal] = useState(0)
  const [appts, setAppts] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    Promise.all([listPatients({ limit: 100 }), todaysAppointments(showAppts)])
      .then(([p, a]) => { setPatients(p.data.patients || []); setTotal(p.data.total || 0); setAppts(a.data.appointments || []) })
      .finally(() => setLoading(false))
  }, [showAppts])
  if (loading) return <PageLoader />
  const today = new Date().toDateString()
  const registeredToday = patients.filter(p => parseServerDate(p.created_at)?.toDateString() === today).length
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        <StatCard label="Total Patients" value={total} icon={Users} color="primary" />
        <StatCard label="Today's Registrations" value={registeredToday} icon={Activity} color="blue" />
        {showAppts && <StatCard label="Appointments Today" value={appts.length} icon={Calendar} color="green" />}
      </div>
      {showAppts && <TodayAppointments appts={appts.slice(0, 8)} />}
    </>
  )
}

function TodayAppointments({ appts }) {
  return (
    <div className="card">
      <div className="px-5 py-4 border-b border-slate-100">
        <h2 className="font-semibold text-slate-900">Today's Appointments</h2>
      </div>
      {appts.length === 0 ? (
        <p className="px-5 py-8 text-center text-sm text-slate-400">No appointments today</p>
      ) : (
        <Paged step={8} className="divide-y divide-slate-100">
          {appts.map(a => (
            <div key={a.appointment_id} className="px-5 py-3 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-800 truncate">{a.patient_name || a.patient_id}</p>
                <p className="text-xs text-slate-500">
                  {fmtTime(a.scheduled_date)}
                  {' · '}{a.appointment_type?.replace('_', ' ')}{a.doctor_name ? ` · ${a.doctor_name}` : ''}
                </p>
              </div>
              <Badge status={a.status} />
            </div>
          ))}
        </Paged>
      )}
    </div>
  )
}

const dashboardByRole = {
  ADMIN: AdminDashboard,
  DOCTOR: DoctorDashboard,
  ATTENDING_DOCTOR: DoctorDashboard,
  LAB_TECHNICIAN: LabDashboard,
  NURSE: NurseDashboard,
  SURGEON: NurseDashboard,
  PHARMACIST: PharmacistDashboard,
  TRIAGE: TriageDashboard,
}

export default function Dashboard() {
  const { user, pageOn } = useAuth()
  const RoleDashboard = dashboardByRole[user?.role]
  const off = (user?.role === 'LAB_TECHNICIAN' && !pageOn('/lab')) || (user?.role === 'PHARMACIST' && !pageOn('/pharmacy'))
  return (
    <div>
      <div className="mb-6">
        <h2 className="text-xl font-bold text-slate-900">Good {getGreeting()}, {user?.username}</h2>
        <p className="text-sm text-slate-500 mt-0.5">{new Date().toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}</p>
      </div>
      {off ? <p className="card px-5 py-8 text-center text-sm text-slate-500">Your main page is switched off for this hospital. Ask your administrator.</p>
        : RoleDashboard ? <RoleDashboard /> : <p className="text-slate-500">Welcome, {user?.username}</p>}
    </div>
  )
}

function getGreeting() {
  const h = new Date().getHours()
  if (h < 12) return 'morning'
  if (h < 17) return 'afternoon'
  return 'evening'
}
