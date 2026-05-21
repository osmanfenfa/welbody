import { useEffect, useState } from 'react'
import { useAuth } from '../contexts/AuthContext'
import StatCard from '../components/StatCard'
import { PageLoader } from '../components/LoadingSpinner'
import Badge from '../components/Badge'
import {
  Users, Calendar, FlaskConical, Pill, Activity,
  ClipboardList, Building2, ShieldCheck
} from 'lucide-react'
import { getDashboard } from '../api/laboratory'
import { getTodayAppts } from '../api/appointments'
import { listPatients } from '../api/patients'
import { getMyAssignments } from '../api/nursing'
import { listUsers } from '../api/admin'

function AdminDashboard() {
  const [stats, setStats] = useState({ users: 0, appts: 0 })
  const [appts, setAppts] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    Promise.all([listUsers({ limit: 1 }), getTodayAppts()])
      .then(([u, a]) => { setStats({ users: u.data.total, appts: a.data.total }); setAppts(a.data.appointments.slice(0, 5)) })
      .finally(() => setLoading(false))
  }, [])
  if (loading) return <PageLoader />
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <StatCard label="Total Staff" value={stats.users} icon={Users} color="primary" />
        <StatCard label="Appointments Today" value={stats.appts} icon={Calendar} color="blue" />
        <StatCard label="Departments" value="—" icon={Building2} color="green" />
        <StatCard label="Audit Events" value="—" icon={ShieldCheck} color="purple" />
      </div>
      <TodayAppointments appts={appts} />
    </>
  )
}

function DoctorDashboard() {
  const [appts, setAppts] = useState([])
  const [patients, setPatients] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    Promise.all([getTodayAppts(), listPatients({ limit: 5 })])
      .then(([a, p]) => { setAppts(a.data.appointments.slice(0, 5)); setPatients(p.data.patients || []) })
      .finally(() => setLoading(false))
  }, [])
  if (loading) return <PageLoader />
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        <StatCard label="Appointments Today" value={appts.length} icon={Calendar} color="blue" />
        <StatCard label="Patients" value={patients.length} icon={Users} color="primary" />
        <StatCard label="Pending Results" value="—" icon={FlaskConical} color="orange" />
      </div>
      <TodayAppointments appts={appts} />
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
  useEffect(() => { getMyAssignments().then(r => setAssignments(r.data?.assignments || [])).finally(() => setLoading(false)) }, [])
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
        <div className="divide-y divide-slate-100">
          {assignments.slice(0, 8).map(a => (
            <div key={a.assignment_id} className="px-5 py-3 flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-slate-800">{a.patient_id}</p>
                <p className="text-xs text-slate-500">{a.task_description || 'No task description'}</p>
              </div>
              <Badge status={a.status} />
            </div>
          ))}
          {assignments.length === 0 && <p className="px-5 py-8 text-center text-sm text-slate-400">No assignments yet</p>}
        </div>
      </div>
    </>
  )
}

function PharmacistDashboard() {
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
      <StatCard label="Pending Prescriptions" value="—" icon={Pill} color="primary" />
      <StatCard label="Dispensed Today" value="—" icon={ClipboardList} color="green" />
      <StatCard label="Low Stock Drugs" value="—" icon={Activity} color="orange" />
    </div>
  )
}

function TriageDashboard() {
  const [patients, setPatients] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => { listPatients({ limit: 100 }).then(r => setPatients(r.data.patients || [])).finally(() => setLoading(false)) }, [])
  if (loading) return <PageLoader />
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        <StatCard label="Total Patients" value={patients.length} icon={Users} color="primary" />
        <StatCard label="Today's Registrations" value="—" icon={Activity} color="blue" />
        <StatCard label="Appointments Today" value="—" icon={Calendar} color="green" />
      </div>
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
        <div className="divide-y divide-slate-100">
          {appts.map(a => (
            <div key={a.appointment_id} className="px-5 py-3 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-800 truncate">{a.patient_id}</p>
                <p className="text-xs text-slate-500">
                  {new Date(a.scheduled_date).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  {' · '}{a.appointment_type?.replace('_', ' ')}
                </p>
              </div>
              <Badge status={a.status} />
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

const dashboardByRole = {
  ADMIN: AdminDashboard,
  DOCTOR: DoctorDashboard,
  LAB_TECHNICIAN: LabDashboard,
  NURSE: NurseDashboard,
  SURGEON: NurseDashboard,
  PHARMACIST: PharmacistDashboard,
  TRIAGE: TriageDashboard,
}

export default function Dashboard() {
  const { user } = useAuth()
  const RoleDashboard = dashboardByRole[user?.role] || (() => <p className="text-slate-500">Welcome, {user?.username}</p>)
  return (
    <div>
      <div className="mb-6">
        <h2 className="text-xl font-bold text-slate-900">Good {getGreeting()}, {user?.username}</h2>
        <p className="text-sm text-slate-500 mt-0.5">{new Date().toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}</p>
      </div>
      <RoleDashboard />
    </div>
  )
}

function getGreeting() {
  const h = new Date().getHours()
  if (h < 12) return 'morning'
  if (h < 17) return 'afternoon'
  return 'evening'
}
