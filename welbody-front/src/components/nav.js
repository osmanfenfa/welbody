// Where everyone can go. Phones show each role's four main tasks in the bottom bar (plus
// "More"); computers show the grouped list in the sidebar. One list, so they never differ.
import {
  Activity, BadgeCheck, BarChart3, BedDouble, Bell, Building2, Calendar, CalendarDays, CalendarOff,
  CircleHelp, ClipboardList, Download, FileText, FlaskConical, Gauge, GraduationCap, HeartHandshake, Hospital, IdCard, LayoutDashboard,
  ListTodo, Megaphone, MessageSquare, Microscope, Pill, Repeat, ShieldAlert, ShieldCheck, TestTubes,
  TrendingDown, UserRound, Users, Wrench,
} from 'lucide-react'
import { pageIsOff } from '../utils/features'

export const ITEMS = {
  dashboard: { to: '/dashboard', icon: LayoutDashboard, label: 'nav.dashboard' },
  patients: { to: '/patients', icon: Users, label: 'nav.patients' },
  queue: { to: '/patients', icon: Users, label: 'nav.queue' },
  register: { to: '/patients/register', icon: Activity, label: 'nav.register' },
  assignments: { to: '/assignments', icon: ClipboardList, label: 'nav.myAssignments' },
  results: { to: '/results', icon: Microscope, label: 'nav.results' },
  lab: { to: '/lab', icon: FlaskConical, label: 'nav.labQueue' },
  pharmacy: { to: '/pharmacy', icon: Pill, label: 'nav.prescriptions' },
  drugs: { to: '/drugs', icon: FileText, label: 'nav.drugs' },
  stock: { to: '/stock', icon: TrendingDown, label: 'nav.stockForecast' },
  appointments: { to: '/appointments', icon: Calendar, label: 'nav.appointments' },
  careAssignments: { to: '/admin/assignments', icon: ClipboardList, label: 'nav.careAssignments' },
  adminPatients: { to: '/admin/patients', icon: UserRound, label: 'nav.patients' },
  staff: { to: '/admin/users', icon: Users, label: 'nav.staff' },
  idCards: { to: '/admin/id-cards', icon: IdCard, label: 'nav.idCards' },
  departments: { to: '/admin/departments', icon: Building2, label: 'nav.departments' },
  analytics: { to: '/admin/analytics', icon: BarChart3, label: 'nav.analytics' },
  labTests: { to: '/admin/lab-tests', icon: TestTubes, label: 'nav.labTests' },
  feedback: { to: '/feedback', icon: MessageSquare, label: 'nav.feedback' },
  feedbackInbox: { to: '/admin/feedback', icon: MessageSquare, label: 'nav.feedback' },
  exportData: { to: '/admin/export', icon: Download, label: 'nav.export' },
  security: { to: '/admin/security', icon: ShieldAlert, label: 'nav.security' },
  audit: { to: '/admin/audit', icon: ShieldCheck, label: 'nav.audit' },
  rota: { to: '/rota', icon: CalendarDays, label: 'nav.rota' },
  leave: { to: '/leave', icon: CalendarOff, label: 'nav.leave' },
  announcements: { to: '/announcements', icon: Megaphone, label: 'nav.announcements' },
  credentials: { to: '/credentials', icon: BadgeCheck, label: 'nav.credentials' },
  training: { to: '/training', icon: GraduationCap, label: 'nav.training' },
  workload: { to: '/workload', icon: Gauge, label: 'nav.workload' },
  wards: { to: '/wards', icon: BedDouble, label: 'nav.wards' },
  handover: { to: '/handover', icon: Repeat, label: 'nav.handover' },
  tasks: { to: '/tasks', icon: ListTodo, label: 'nav.tasks' },
  notifications: { to: '/notifications', icon: Bell, label: 'nav.notifications' },
  freeCare: { to: '/free-care', icon: HeartHandshake, label: 'nav.freeCare' },
  equipment: { to: '/equipment', icon: Wrench, label: 'nav.equipment' },
  hospitals: { to: '/platform', icon: Hospital, label: 'nav.hospitals' },
  activity: { to: '/platform/activity', icon: ShieldCheck, label: 'nav.activity' },
  help: { to: '/help', icon: CircleHelp, label: 'nav.help' },
}

// The bottom bar: [item, short label]. The fifth button is always "More".
const TABS = {
  SUPER_ADMIN: [['hospitals', 'nav.hospitals'], ['activity', 'nav.activity']],
  ADMIN: [['dashboard', 'nav.home'], ['staff', 'nav.staffShort'], ['rota', 'nav.rota'], ['wards', 'nav.wards']],
  DOCTOR: [['patients', 'nav.myPatients'], ['results', 'nav.results'], ['wards', 'nav.wards'], ['tasks', 'nav.tasks']],
  ATTENDING_DOCTOR: [['patients', 'nav.myPatients'], ['results', 'nav.results'], ['wards', 'nav.wards'], ['tasks', 'nav.tasks']],
  NURSE: [['assignments', 'nav.myPatients'], ['wards', 'nav.wards'], ['handover', 'nav.handover'], ['tasks', 'nav.tasks']],
  SURGEON: [['assignments', 'nav.myPatients'], ['wards', 'nav.wards'], ['handover', 'nav.handover'], ['tasks', 'nav.tasks']],
  TRIAGE: [['register', 'nav.registerShort'], ['queue', 'nav.queue'], ['wards', 'nav.wards'], ['tasks', 'nav.tasks']],
  LAB_TECHNICIAN: [['lab', 'nav.queue'], ['tasks', 'nav.tasks'], ['rota', 'nav.rota'], ['announcements', 'nav.newsShort']],
  PHARMACIST: [['pharmacy', 'nav.prescriptionsShort'], ['drugs', 'nav.stockShort'], ['stock', 'nav.forecastShort'], ['tasks', 'nav.tasks']],
}

const MY_WORK = ['tasks', 'notifications', 'rota', 'leave', 'announcements', 'training', 'credentials', 'equipment', 'feedback', 'help']

// Grouped lists: [group label, items].
const MENUS = {
  SUPER_ADMIN: [['nav.groupSystem', ['hospitals', 'activity']]],
  ADMIN: [
    ['nav.groupOverview', ['dashboard', 'analytics', 'workload']],
    ['nav.groupPatients', ['adminPatients', 'wards', 'appointments', 'careAssignments', 'freeCare']],
    ['nav.groupStaff', ['staff', 'rota', 'leave', 'announcements', 'training', 'credentials', 'idCards', 'departments']],
    ['nav.groupSupplies', ['drugs', 'stock', 'labTests', 'equipment']],
    ['nav.groupSystem', ['tasks', 'notifications', 'feedbackInbox', 'exportData', 'security', 'audit', 'help']],
  ],
  DOCTOR: [
    ['nav.groupPatients', ['dashboard', 'patients', 'results', 'wards', 'handover', 'appointments', 'careAssignments', 'workload']],
    ['nav.groupMyWork', MY_WORK],
  ],
  ATTENDING_DOCTOR: [
    ['nav.groupPatients', ['dashboard', 'patients', 'results', 'wards', 'handover', 'appointments']],
    ['nav.groupMyWork', MY_WORK],
  ],
  NURSE: [
    ['nav.groupPatients', ['dashboard', 'assignments', 'wards', 'handover', 'appointments']],
    ['nav.groupMyWork', MY_WORK],
  ],
  SURGEON: [
    ['nav.groupPatients', ['dashboard', 'assignments', 'wards', 'handover', 'appointments']],
    ['nav.groupMyWork', MY_WORK],
  ],
  TRIAGE: [
    ['nav.groupPatients', ['dashboard', 'register', 'patients', 'wards', 'handover', 'appointments', 'freeCare']],
    ['nav.groupMyWork', MY_WORK],
  ],
  LAB_TECHNICIAN: [
    ['nav.groupPatients', ['dashboard', 'lab']],
    ['nav.groupMyWork', MY_WORK],
  ],
  PHARMACIST: [
    ['nav.groupPatients', ['dashboard', 'pharmacy', 'drugs', 'stock']],
    ['nav.groupMyWork', MY_WORK],
  ],
}

// Pages of a feature the Super Admin switched off for this hospital are left out.
export function tabsFor(user) {
  return (TABS[user?.role] || []).map(([id, label]) => ({ id, ...ITEMS[id], label })).filter(i => !pageIsOff(user, i.to))
}

export function menuFor(user) {
  return (MENUS[user?.role] || [])
    .map(([group, ids]) => ({ group, items: ids.map(id => ({ id, ...ITEMS[id] })).filter(i => !pageIsOff(user, i.to)) }))
    .filter(g => g.items.length)
}

// Is this link the current page? "/patients" must not light up on "/patients/register".
export function isActive(to, pathname) {
  if (to === '/platform') return pathname === to || pathname.startsWith('/platform/hospitals')
  if (to === '/patients') return pathname === '/patients' || (/^\/patients\/[^/]+$/.test(pathname) && pathname !== '/patients/register')
  return pathname === to || pathname.startsWith(`${to}/`)
}
