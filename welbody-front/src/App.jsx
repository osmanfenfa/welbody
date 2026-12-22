import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './contexts/AuthContext'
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
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}
