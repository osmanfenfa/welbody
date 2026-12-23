import { Menu, LogOut } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { useNavigate } from 'react-router-dom'
import { LanguageSelect, useT } from '../i18n/I18nProvider'
import { outbox } from '../utils/offline'

export default function Header({ onMenuClick, title }) {
  const { logout } = useAuth()
  const { t } = useT()
  const navigate = useNavigate()

  const handleLogout = async () => {
    const waiting = outbox().filter((i) => !i.error).length
    if (waiting && !window.confirm(t('offline.logoutWarning', { count: waiting }))) return
    await logout()
    navigate('/login')
  }

  return (
    <header className="sticky top-0 z-20 bg-white border-b border-slate-200 px-4 md:px-6 py-3 flex items-center gap-4">
      <button onClick={onMenuClick} className="lg:hidden btn-ghost p-2 rounded-lg" aria-label={t('nav.open')}>
        <Menu className="h-5 w-5" aria-hidden="true" />
      </button>

      <h1 className="text-base font-semibold text-slate-900 flex-1 truncate">{title}</h1>

      <div className="flex items-center gap-2">
        <LanguageSelect />
        <button
          onClick={handleLogout}
          className="btn-ghost p-2 rounded-lg text-red-500 hover:text-red-600 hover:bg-red-50"
          aria-label={t('header.logout')} title={t('header.logout')}
        >
          <LogOut className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
    </header>
  )
}
