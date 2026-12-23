import { useState } from 'react'
import Sidebar from './Sidebar'
import Header from './Header'
import IdleGuard from './IdleGuard'
import OfflineBanner from './OfflineBanner'
import { useLocation } from 'react-router-dom'
import { useT } from '../i18n/I18nProvider'

const titles = {
  '/dashboard':           'nav.dashboard',
  '/patients/register':   'nav.register',
  '/patients':            'nav.patients',
  '/assignments':         'nav.myAssignments',
  '/lab':                 'nav.labQueue',
  '/pharmacy':            'nav.prescriptions',
  '/drugs':               'nav.drugs',
  '/appointments':        'nav.appointments',
  '/admin/patients':      'nav.patients',
  '/admin/users':         'nav.staff',
  '/admin/departments':   'nav.departments',
  '/admin/audit':         'nav.audit',
  '/admin/security':      'nav.security',
  '/admin/analytics':     'nav.analytics',
  '/admin/export':        'nav.export',
  '/admin/id-cards':      'nav.idCards',
  '/admin/assignments':   'nav.careAssignments',
  '/admin/feedback':      'nav.feedback',
  '/admin/lab-tests':     'nav.labTests',
  '/feedback':            'nav.feedback',
}

export default function Layout({ children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const { pathname } = useLocation()
  const { t } = useT()

  const key = Object.entries(titles).find(([k]) => pathname.startsWith(k))?.[1]
  const title = key ? t(key) : 'Welbody'

  return (
    <div className="flex h-screen bg-slate-50 overflow-hidden">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-700 focus:shadow-lg">
        {t('nav.skip')}
      </a>
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Header onMenuClick={() => setSidebarOpen(true)} title={title} />
        <OfflineBanner />
        <main id="main" tabIndex={-1} className="flex-1 overflow-y-auto p-4 md:p-6 focus:outline-none">
          {children}
        </main>
      </div>
      <IdleGuard />
    </div>
  )
}
