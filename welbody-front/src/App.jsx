import { lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import { I18nProvider } from './i18n/I18nProvider'
import Layout from './components/Layout'
import Login from './pages/Login'
// Sign-in pages load with the app, so switching between them never shows a spinner.
import Signup from './pages/Signup'
import BadgeLogin from './pages/BadgeLogin'
import { PageLoader } from './components/LoadingSpinner'
import './App.css'

// Pages load on demand so the first screen arrives fast on a slow connection.
const SecurityCenter = lazy(() => import('./pages/admin/SecurityCenter'))
const AdminPatients = lazy(() => import('./pages/admin/Patients'))
const PatientAdminDetail = lazy(() => import('./pages/admin/PatientAdminDetail'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const PatientsList = lazy(() => import('./pages/triage/PatientsList'))
const PatientRegister = lazy(() => import('./pages/triage/PatientRegister'))
const PatientDetail = lazy(() => import('./pages/doctor/PatientDetail'))
const Assignments = lazy(() => import('./pages/nurse/Assignments'))
const LabQueue = lazy(() => import('./pages/lab/LabQueue'))
const Prescriptions = lazy(() => import('./pages/pharmacy/Prescriptions'))
const DrugInventory = lazy(() => import('./pages/pharmacy/DrugInventory'))
const Appointments = lazy(() => import('./pages/appointments/Appointments'))
const AdminUsers = lazy(() => import('./pages/admin/Users'))
const AdminDepartments = lazy(() => import('./pages/admin/Departments'))
const AuditLogs = lazy(() => import('./pages/admin/AuditLogs'))
const Analytics = lazy(() => import('./pages/admin/Analytics'))
const DataExport = lazy(() => import('./pages/admin/DataExport'))
const IdCards = lazy(() => import('./pages/admin/IdCards'))
const CareAssignments = lazy(() => import('./pages/admin/CareAssignments'))
const FeedbackInbox = lazy(() => import('./pages/admin/FeedbackInbox'))
const LabTests = lazy(() => import('./pages/admin/LabTests'))
const Feedback = lazy(() => import('./pages/Feedback'))
const Rota = lazy(() => import('./pages/ops/Rota'))
const Leave = lazy(() => import('./pages/ops/Leave'))
const Announcements = lazy(() => import('./pages/ops/Announcements'))
const Credentials = lazy(() => import('./pages/ops/Credentials'))
const Training = lazy(() => import('./pages/training/Training'))
const TrainingCourse = lazy(() => import('./pages/training/Course'))
const Help = lazy(() => import('./pages/Help'))
const Verify = lazy(() => import('./pages/Verify'))
const Workload = lazy(() => import('./pages/ops/Workload'))
const Wards = lazy(() => import('./pages/ops/Wards'))
const Handover = lazy(() => import('./pages/ops/Handover'))
const Tasks = lazy(() => import('./pages/ops/Tasks'))
const Notifications = lazy(() => import('./pages/ops/Notifications'))
const FreeCare = lazy(() => import('./pages/ops/FreeCare'))
const StockForecast = lazy(() => import('./pages/ops/StockForecast'))
const Equipment = lazy(() => import('./pages/ops/Equipment'))
const Results = lazy(() => import('./pages/ops/Results'))
const Hospitals = lazy(() => import('./pages/platform/Hospitals'))
const HospitalDetail = lazy(() => import('./pages/platform/HospitalDetail'))
const PlatformActivity = lazy(() => import('./pages/platform/Activity'))

function ProtectedRoute({ children, roles }) {
  const { isAuthenticated, user, restoring, pageOn } = useAuth()
  const { pathname } = useLocation()
  if (restoring) return <PageLoader />
  if (!isAuthenticated) return <Navigate to="/login" replace />
  // The Super Admin has pages of their own and no others.
  if (user.role === 'SUPER_ADMIN' && !roles?.includes('SUPER_ADMIN')) return <Navigate to="/platform" replace />
  if (!pageOn(pathname)) return <Navigate to="/dashboard" replace />
  if (roles && !roles.includes(user?.role)) return <Navigate to="/dashboard" replace />
  return <Layout>{children}</Layout>
}

function AppRoutes() {
  const { isAuthenticated, restoring } = useAuth()
  if (restoring) return <PageLoader />
  return (
    <Suspense fallback={<PageLoader />}>
    <Routes>
      <Route path="/verify/:code" element={<Verify />} />
      <Route path="/login"  element={isAuthenticated ? <Navigate to="/dashboard" replace /> : <Login />} />
      <Route path="/signup" element={isAuthenticated ? <Navigate to="/dashboard" replace /> : <Signup />} />
      <Route path="/badge-login" element={<BadgeLogin />} />
      <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
      <Route path="/patients" element={<ProtectedRoute roles={['DOCTOR','ATTENDING_DOCTOR','TRIAGE']}><PatientsList /></ProtectedRoute>} />
      <Route path="/patients/register" element={<ProtectedRoute roles={['TRIAGE']}><PatientRegister /></ProtectedRoute>} />
      <Route path="/patients/:id" element={<ProtectedRoute roles={['DOCTOR','ATTENDING_DOCTOR','NURSE','SURGEON','TRIAGE']}><PatientDetail /></ProtectedRoute>} />
      <Route path="/assignments" element={<ProtectedRoute roles={['NURSE','SURGEON']}><Assignments /></ProtectedRoute>} />
      <Route path="/lab" element={<ProtectedRoute roles={['LAB_TECHNICIAN']}><LabQueue /></ProtectedRoute>} />
      <Route path="/pharmacy" element={<ProtectedRoute roles={['PHARMACIST']}><Prescriptions /></ProtectedRoute>} />
      <Route path="/drugs" element={<ProtectedRoute roles={['PHARMACIST','ADMIN']}><DrugInventory /></ProtectedRoute>} />
      <Route path="/appointments" element={<ProtectedRoute><Appointments /></ProtectedRoute>} />
      <Route path="/admin/users" element={<ProtectedRoute roles={['ADMIN']}><AdminUsers /></ProtectedRoute>} />
      <Route path="/admin/departments" element={<ProtectedRoute roles={['ADMIN']}><AdminDepartments /></ProtectedRoute>} />
      <Route path="/admin/audit" element={<ProtectedRoute roles={['ADMIN']}><AuditLogs /></ProtectedRoute>} />
      <Route path="/admin/security" element={<ProtectedRoute roles={['ADMIN']}><SecurityCenter /></ProtectedRoute>} />
      <Route path="/admin/patients" element={<ProtectedRoute roles={['ADMIN']}><AdminPatients /></ProtectedRoute>} />
      <Route path="/admin/patients/:id" element={<ProtectedRoute roles={['ADMIN']}><PatientAdminDetail /></ProtectedRoute>} />
      <Route path="/admin/analytics" element={<ProtectedRoute roles={['ADMIN']}><Analytics /></ProtectedRoute>} />
      <Route path="/admin/export" element={<ProtectedRoute roles={['ADMIN']}><DataExport /></ProtectedRoute>} />
      <Route path="/admin/id-cards" element={<ProtectedRoute roles={['ADMIN']}><IdCards /></ProtectedRoute>} />
      <Route path="/admin/assignments" element={<ProtectedRoute roles={['ADMIN','DOCTOR']}><CareAssignments /></ProtectedRoute>} />
      <Route path="/admin/feedback" element={<ProtectedRoute roles={['ADMIN']}><FeedbackInbox /></ProtectedRoute>} />
      <Route path="/admin/lab-tests" element={<ProtectedRoute roles={['ADMIN']}><LabTests /></ProtectedRoute>} />
      <Route path="/feedback" element={<ProtectedRoute roles={['DOCTOR','ATTENDING_DOCTOR','NURSE','SURGEON','TRIAGE','LAB_TECHNICIAN','PHARMACIST']}><Feedback /></ProtectedRoute>} />
      <Route path="/results" element={<ProtectedRoute roles={['DOCTOR','ATTENDING_DOCTOR']}><Results /></ProtectedRoute>} />
      <Route path="/stock" element={<ProtectedRoute roles={['PHARMACIST','ADMIN']}><StockForecast /></ProtectedRoute>} />
      <Route path="/rota" element={<ProtectedRoute><Rota /></ProtectedRoute>} />
      <Route path="/leave" element={<ProtectedRoute><Leave /></ProtectedRoute>} />
      <Route path="/announcements" element={<ProtectedRoute><Announcements /></ProtectedRoute>} />
      <Route path="/credentials" element={<ProtectedRoute><Credentials /></ProtectedRoute>} />
      <Route path="/training" element={<ProtectedRoute><Training /></ProtectedRoute>} />
      <Route path="/training/:courseId" element={<ProtectedRoute><TrainingCourse /></ProtectedRoute>} />
      <Route path="/help" element={<ProtectedRoute><Help /></ProtectedRoute>} />
      <Route path="/tasks" element={<ProtectedRoute><Tasks /></ProtectedRoute>} />
      <Route path="/notifications" element={<ProtectedRoute><Notifications /></ProtectedRoute>} />
      <Route path="/equipment" element={<ProtectedRoute><Equipment /></ProtectedRoute>} />
      <Route path="/workload" element={<ProtectedRoute roles={['ADMIN','DOCTOR']}><Workload /></ProtectedRoute>} />
      <Route path="/wards" element={<ProtectedRoute roles={['ADMIN','DOCTOR','ATTENDING_DOCTOR','NURSE','SURGEON','TRIAGE']}><Wards /></ProtectedRoute>} />
      <Route path="/handover" element={<ProtectedRoute roles={['DOCTOR','ATTENDING_DOCTOR','NURSE','SURGEON','TRIAGE']}><Handover /></ProtectedRoute>} />
      <Route path="/free-care" element={<ProtectedRoute roles={['ADMIN','TRIAGE']}><FreeCare /></ProtectedRoute>} />
      <Route path="/platform" element={<ProtectedRoute roles={['SUPER_ADMIN']}><Hospitals /></ProtectedRoute>} />
      <Route path="/platform/hospitals/:id" element={<ProtectedRoute roles={['SUPER_ADMIN']}><HospitalDetail /></ProtectedRoute>} />
      <Route path="/platform/activity" element={<ProtectedRoute roles={['SUPER_ADMIN']}><PlatformActivity /></ProtectedRoute>} />
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
    </Suspense>
  )
}

export default function App() {
  return (
    <I18nProvider>
      <BrowserRouter>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </BrowserRouter>
    </I18nProvider>
  )
}
