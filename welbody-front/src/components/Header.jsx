import { Link } from 'react-router-dom'
import { Bell, LogOut } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { LanguageSelect, useT } from '../i18n/I18nProvider'
import { useNotifications } from '../utils/notify'
import { useSignOut } from '../utils/useSignOut'
import Logo from './Logo'

export default function Header({ title }) {
  const { t } = useT()
  const { user } = useAuth()
  const { unread } = useNotifications()
  const signOut = useSignOut()

  return (
    <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white px-4 pb-2.5 pt-[calc(env(safe-area-inset-top)+0.625rem)] md:px-6 lg:py-3">
      <Logo className="h-6 w-auto lg:hidden" />
      <h1 className="flex-1 truncate text-base font-semibold text-slate-900">{title}</h1>

      <div className="flex items-center gap-1.5">
        {user?.role !== 'SUPER_ADMIN' && (
          <Link to="/notifications" className="relative rounded-full p-2.5 text-slate-600 hover:bg-slate-100"
            aria-label={unread ? t('header.notificationsUnread', { count: unread }) : t('nav.notifications')}>
            <Bell className="h-5 w-5" aria-hidden="true" />
            {unread > 0 && (
              <span className="absolute right-1 top-1 min-w-[18px] rounded-full bg-red-500 px-1 text-center text-[10px] font-bold leading-[18px] text-white ring-2 ring-white">
                {unread > 99 ? '99+' : unread}
              </span>
            )}
          </Link>
        )}
        <div className="hidden lg:block"><LanguageSelect /></div>
        <button onClick={signOut} className="btn-ghost hidden rounded-lg p-2 text-red-500 hover:bg-red-50 hover:text-red-600 lg:inline-flex"
          aria-label={t('header.logout')} title={t('header.logout')}>
          <LogOut className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
    </header>
  )
}
