import { useState } from 'react'
import Sidebar from './Sidebar'
import Header from './Header'
import { useLocation } from 'react-router-dom'

const titles = {
  '/dashboard':           'Dashboard',
  '/patients':            'Patients',
  '/patients/register':   'Register Patient',
  '/assignments':         'My Assignments',
  '/lab':                 'Lab Queue',
  '/pharmacy':            'Prescriptions',
  '/drugs':               'Drug Inventory',
  '/appointments':        'Appointments',
  '/admin/users':         'Staff Users',
  '/admin/departments':   'Departments',
  '/admin/audit':         'Audit Logs',
}

export default function Layout({ children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const { pathname } = useLocation()

  const title = Object.entries(titles).find(([k]) => pathname.startsWith(k))?.[1] || 'Welbody'

  return (
    <div className="flex h-screen bg-slate-50 overflow-hidden">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Header onMenuClick={() => setSidebarOpen(true)} title={title} />
        <main className="flex-1 overflow-y-auto p-4 md:p-6">
          {children}
        </main>
      </div>
    </div>
  )
}
