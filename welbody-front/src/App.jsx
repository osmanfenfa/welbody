import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import { I18nProvider } from './i18n/I18nProvider'
import SecurityCenter from './pages/admin/SecurityCenter'
import AdminPatients from './pages/admin/Patients'
import PatientAdminDetail from './pages/admin/PatientAdminDetail'
import Layout from './components/Layout'
import Login from './pages/Login'
import Signup from './pages/Signup'
import Dashboard from './pages/Dashboard'
import PatientsList from './pages/triage/PatientsList'
import PatientRegister from './pages/triage/PatientRegister'
import PatientDetail from './pages/doctor/PatientDetail'
import Assignments from './pages/nurse/Assignments'
import LabQueue from './pages/lab/LabQueue'
import Prescriptions from './pages/pharmacy/Prescriptions'
import DrugInventory from './pages/pharmacy/DrugInventory'
import Appointments from './pages/appointments/Appointments'
import AdminUsers from './pages/admin/Users'
import AdminDepartments from './pages/admin/Departments'
import AuditLogs from './pages/admin/AuditLogs'
import Analytics from './pages/admin/Analytics'
import DataExport from './pages/admin/DataExport'
import IdCards from './pages/admin/IdCards'
import CareAssignments from './pages/admin/CareAssignments'
import FeedbackInbox from './pages/admin/FeedbackInbox'
import LabTests from './pages/admin/LabTests'
import Feedback from './pages/Feedback'
import BadgeLogin from './pages/BadgeLogin'
import { PageLoader } from './components/LoadingSpinner'
import './App.css'

function ProtectedRoute({ children, roles }) {
  const { isAuthenticated, user, restoring } = useAuth()
  if (restoring) return <PageLoader />
  if (!isAuthenticated) return <Navigate to="/login" replace />
  if (roles && !roles.includes(user?.role)) return <Navigate to="/dashboard" replace />
  return <Layout>{children}</Layout>
}

function AppRoutes() {
  const { isAuthenticated, restoring } = useAuth()
  if (restoring) return <PageLoader />
  return (
    <Routes>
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
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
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
