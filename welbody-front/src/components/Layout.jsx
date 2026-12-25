import { Fragment, Suspense } from 'react'
import Sidebar from './Sidebar'
import Header from './Header'
import BottomNav from './BottomNav'
import IdleGuard from './IdleGuard'
import OfflineBanner from './OfflineBanner'
import NotificationProvider from './NotificationProvider'
import { PageLoader } from './LoadingSpinner'
import { useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { useT } from '../i18n/I18nProvider'

// Longest prefix first, so "/patients/register" wins over "/patients".
const titles = [
  ['/platform/activity', 'nav.activity'],
  ['/platform', 'nav.hospitals'],
  ['/patients/register', 'nav.register'],
  ['/patients', 'nav.patients'],
  ['/dashboard', 'nav.dashboard'],
  ['/assignments', 'nav.myAssignments'],
  ['/results', 'nav.results'],
  ['/lab', 'nav.labQueue'],
  ['/pharmacy', 'nav.prescriptions'],
  ['/drugs', 'nav.drugs'],
  ['/stock', 'nav.stockForecast'],
  ['/appointments', 'nav.appointments'],
  ['/admin/patients', 'nav.patients'],
  ['/admin/users', 'nav.staff'],
  ['/admin/departments', 'nav.departments'],
  ['/admin/audit', 'nav.audit'],
  ['/admin/security', 'nav.security'],
  ['/admin/analytics', 'nav.analytics'],
  ['/admin/export', 'nav.export'],
  ['/admin/id-cards', 'nav.idCards'],
  ['/admin/assignments', 'nav.careAssignments'],
  ['/admin/feedback', 'nav.feedback'],
  ['/admin/lab-tests', 'nav.labTests'],
  ['/feedback', 'nav.feedback'],
  ['/rota', 'nav.rota'],
  ['/leave', 'nav.leave'],
  ['/announcements', 'nav.announcements'],
  ['/credentials', 'nav.credentials'],
  ['/training', 'nav.training'],
  ['/help', 'nav.help'],
  ['/workload', 'nav.workload'],
  ['/wards', 'nav.wards'],
  ['/handover', 'nav.handover'],
  ['/tasks', 'nav.tasks'],
  ['/notifications', 'nav.notifications'],
  ['/free-care', 'nav.freeCare'],
  ['/equipment', 'nav.equipment'],
]

export default function Layout({ children }) {
  const { pathname } = useLocation()
  const { t } = useT()
  const { user } = useAuth()
  // The Super Admin belongs to no hospital and has no notifications.
  const Alerts = user?.role === 'SUPER_ADMIN' ? Fragment : NotificationProvider
  const key = titles.find(([k]) => pathname.startsWith(k))?.[1]
  const title = key ? t(key) : 'Welbody'

  return (
    <Alerts>
      <div className="flex h-[100dvh] overflow-hidden bg-slate-50">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-primary-700 focus:shadow-lg">
          {t('nav.skip')}
        </a>
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <Header title={title} />
          <OfflineBanner />
          <main id="main" tabIndex={-1}
            className="flex-1 overflow-y-auto overscroll-contain p-3 pb-[calc(env(safe-area-inset-bottom)+5.5rem)] focus:outline-none sm:p-4 sm:pb-[calc(env(safe-area-inset-bottom)+5.5rem)] md:p-6 lg:pb-6">
            <Suspense fallback={<PageLoader />}>{children}</Suspense>
          </main>
        </div>
        <BottomNav />
        <IdleGuard />
      </div>
    </Alerts>
  )
}
