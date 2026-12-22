import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, Users, Building2, ClipboardList, Stethoscope,
  FlaskConical, Pill, Calendar, Activity, FileText, X, ShieldCheck,
  BarChart3, Download, IdCard, MessageSquare, TestTubes
} from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import Logo from './Logo'

const navByRole = {
  ADMIN: [
    { to: '/dashboard',    icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/admin/analytics', icon: BarChart3,     label: 'Analytics' },
    { to: '/admin/users',  icon: Users,            label: 'Staff Users' },
    { to: '/admin/id-cards', icon: IdCard,         label: 'Staff ID Cards' },
    { to: '/admin/departments', icon: Building2,   label: 'Departments' },
    { to: '/appointments', icon: Calendar,         label: 'Appointments' },
    { to: '/admin/assignments', icon: ClipboardList, label: 'Care Assignments' },
    { to: '/admin/lab-tests', icon: TestTubes,     label: 'Lab Tests' },
    { to: '/drugs',        icon: FileText,         label: 'Drug Inventory' },
    { to: '/admin/feedback', icon: MessageSquare,  label: 'Complaints & Ideas' },
    { to: '/admin/export', icon: Download,         label: 'Export Data' },
    { to: '/admin/audit',  icon: ShieldCheck,      label: 'Audit Logs' },
  ],
  DOCTOR: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'Dashboard' },
    { to: '/patients',     icon: Users,            label: 'Patients' },
    { to: '/appointments', icon: Calendar,         label: 'Appointments' },
    { to: '/admin/assignments', icon: ClipboardList, label: 'Care Assignments' },
  ],
  ATTENDING_DOCTOR: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'Dashboard' },
    { to: '/patients',     icon: Users,            label: 'Patients' },
    { to: '/appointments', icon: Calendar,         label: 'Appointments' },
  ],
  NURSE: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'Dashboard' },
    { to: '/assignments',  icon: ClipboardList,    label: 'My Assignments' },
    { to: '/appointments', icon: Calendar,         label: 'Appointments' },
  ],
  SURGEON: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'Dashboard' },
    { to: '/assignments',  icon: ClipboardList,    label: 'My Assignments' },
    { to: '/appointments', icon: Calendar,         label: 'Appointments' },
  ],
  TRIAGE: [
    { to: '/dashboard',      icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/patients',       icon: Users,           label: 'Patients' },
    { to: '/patients/register', icon: Activity,     label: 'Register Patient' },
    { to: '/appointments',   icon: Calendar,        label: 'Appointments' },
  ],
  LAB_TECHNICIAN: [
    { to: '/dashboard',   icon: LayoutDashboard,    label: 'Dashboard' },
    { to: '/lab',         icon: FlaskConical,       label: 'Lab Queue' },
  ],
  PHARMACIST: [
    { to: '/dashboard',   icon: LayoutDashboard,    label: 'Dashboard' },
    { to: '/pharmacy',    icon: Pill,               label: 'Prescriptions' },
    { to: '/drugs',       icon: FileText,           label: 'Drug Inventory' },
  ],
}

function NavItem({ to, icon: Icon, label, onClick }) {
  return (
    <NavLink
      to={to}
      onClick={onClick}
      end={to === '/dashboard'}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-150 ${
          isActive
            ? 'bg-primary-600 text-white shadow-sm'
            : 'text-slate-300 hover:bg-slate-700 hover:text-white'
        }`
      }
    >
      <Icon className="h-4 w-4 shrink-0" />
      <span>{label}</span>
    </NavLink>
  )
}

export default function Sidebar({ open, onClose }) {
  const { user } = useAuth()
  const base = navByRole[user?.role] || []
  // Every staff member (not the admin, who receives them) can send complaints and suggestions.
  const items = user?.role && user.role !== 'ADMIN'
    ? [...base, { to: '/feedback', icon: MessageSquare, label: 'Complaints & Ideas' }]
    : base

  return (
    <>
      {/* Mobile overlay */}
      {open && (
        <div className="fixed inset-0 bg-black/50 z-30 lg:hidden" onClick={onClose} />
      )}

      <aside
        className={`fixed top-0 left-0 h-full w-64 bg-slate-800 z-40 flex flex-col transition-transform duration-300
          ${open ? 'translate-x-0' : '-translate-x-full'} lg:translate-x-0 lg:static lg:z-auto`}
      >
        {/* Logo */}
        <div className="flex items-center justify-between px-5 py-5 border-b border-slate-700">
          <div className="flex items-center gap-2.5">
            <Logo tone="dark" className="h-7 w-auto" />
            <span className="text-white font-bold text-lg tracking-tight">Welbody</span>
          </div>
          <button onClick={onClose} className="lg:hidden text-slate-400 hover:text-white p-1">
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {items.map((item) => (
            <NavItem key={item.to} {...item} onClick={onClose} />
          ))}
        </nav>

        {/* User info */}
        <div className="px-4 py-4 border-t border-slate-700">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 rounded-full bg-primary-600 flex items-center justify-center text-white text-sm font-bold shrink-0">
              {user?.username?.[0]?.toUpperCase()}
            </div>
            <div className="min-w-0">
              <p className="text-sm font-medium text-white truncate">{user?.username}</p>
              <p className="text-xs text-slate-400 truncate">{user?.role?.replace('_', ' ')}</p>
            </div>
          </div>
        </div>
      </aside>
    </>
  )
}
