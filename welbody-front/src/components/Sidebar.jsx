import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, Users, Building2, ClipboardList, Stethoscope,
  FlaskConical, Pill, Calendar, Activity, FileText, X, ShieldCheck,
  BarChart3, Download, IdCard, MessageSquare, TestTubes, ShieldAlert, UserRound
} from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import Logo from './Logo'
import { useT } from '../i18n/I18nProvider'

const navByRole = {
  ADMIN: [
    { to: '/dashboard',    icon: LayoutDashboard, label: 'nav.dashboard' },
    { to: '/admin/analytics', icon: BarChart3,     label: 'nav.analytics' },
    { to: '/admin/patients', icon: UserRound,      label: 'nav.patients' },
    { to: '/admin/users',  icon: Users,            label: 'nav.staff' },
    { to: '/admin/id-cards', icon: IdCard,         label: 'nav.idCards' },
    { to: '/admin/departments', icon: Building2,   label: 'nav.departments' },
    { to: '/appointments', icon: Calendar,         label: 'nav.appointments' },
    { to: '/admin/assignments', icon: ClipboardList, label: 'nav.careAssignments' },
    { to: '/admin/lab-tests', icon: TestTubes,     label: 'nav.labTests' },
    { to: '/drugs',        icon: FileText,         label: 'nav.drugs' },
    { to: '/admin/feedback', icon: MessageSquare,  label: 'nav.feedback' },
    { to: '/admin/export', icon: Download,         label: 'nav.export' },
    { to: '/admin/security', icon: ShieldAlert,    label: 'nav.security' },
    { to: '/admin/audit',  icon: ShieldCheck,      label: 'nav.audit' },
  ],
  DOCTOR: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'nav.dashboard' },
    { to: '/patients',     icon: Users,            label: 'nav.patients' },
    { to: '/appointments', icon: Calendar,         label: 'nav.appointments' },
    { to: '/admin/assignments', icon: ClipboardList, label: 'nav.careAssignments' },
  ],
  ATTENDING_DOCTOR: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'nav.dashboard' },
    { to: '/patients',     icon: Users,            label: 'nav.patients' },
    { to: '/appointments', icon: Calendar,         label: 'nav.appointments' },
  ],
  NURSE: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'nav.dashboard' },
    { to: '/assignments',  icon: ClipboardList,    label: 'nav.myAssignments' },
    { to: '/appointments', icon: Calendar,         label: 'nav.appointments' },
  ],
  SURGEON: [
    { to: '/dashboard',    icon: LayoutDashboard,  label: 'nav.dashboard' },
    { to: '/assignments',  icon: ClipboardList,    label: 'nav.myAssignments' },
    { to: '/appointments', icon: Calendar,         label: 'nav.appointments' },
  ],
  TRIAGE: [
    { to: '/dashboard',      icon: LayoutDashboard, label: 'nav.dashboard' },
    { to: '/patients',       icon: Users,           label: 'nav.patients' },
    { to: '/patients/register', icon: Activity,     label: 'nav.register' },
    { to: '/appointments',   icon: Calendar,        label: 'nav.appointments' },
  ],
  LAB_TECHNICIAN: [
    { to: '/dashboard',   icon: LayoutDashboard,    label: 'nav.dashboard' },
    { to: '/lab',         icon: FlaskConical,       label: 'nav.labQueue' },
  ],
  PHARMACIST: [
    { to: '/dashboard',   icon: LayoutDashboard,    label: 'nav.dashboard' },
    { to: '/pharmacy',    icon: Pill,               label: 'nav.prescriptions' },
    { to: '/drugs',       icon: FileText,           label: 'nav.drugs' },
  ],
}

function NavItem({ to, icon, label, onClick }) {
  const { t } = useT()
  const Icon = icon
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
      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
      <span>{t(label)}</span>
    </NavLink>
  )
}

export default function Sidebar({ open, onClose }) {
  const { user } = useAuth()
  const { t } = useT()
  const base = navByRole[user?.role] || []
  // Every staff member (not the admin, who receives them) can send complaints and suggestions.
  const items = user?.role && user.role !== 'ADMIN'
    ? [...base, { to: '/feedback', icon: MessageSquare, label: 'nav.feedback' }]
    : base

  return (
    <>
      {/* Mobile overlay */}
      {open && (
        <div className="fixed inset-0 bg-black/50 z-30 lg:hidden" onClick={onClose} aria-hidden="true" />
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
          <button onClick={onClose} className="lg:hidden text-slate-400 hover:text-white p-1" aria-label={t('nav.close')}>
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1" aria-label={t('nav.main')}>
          {items.map((item) => (
            <NavItem key={item.to} {...item} onClick={onClose} />
          ))}
        </nav>

        {/* User info */}
        <div className="px-4 py-4 border-t border-slate-700">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 rounded-full bg-primary-600 flex items-center justify-center text-white text-sm font-bold shrink-0" aria-hidden="true">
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
