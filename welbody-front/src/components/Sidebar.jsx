// Computers and large tablets only (phones use the bottom bar in BottomNav).
import { Link, useLocation } from 'react-router-dom'
import { Download } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import Logo from './Logo'
import { useT } from '../i18n/I18nProvider'
import { isActive, menuFor } from './nav'
import { useInstall } from '../utils/pwa'

export default function Sidebar() {
  const { user } = useAuth()
  const { t } = useT()
  const { pathname } = useLocation()
  const { mode, install } = useInstall()
  const groups = menuFor(user)

  return (
    <aside className="hidden h-full w-64 shrink-0 flex-col bg-slate-800 lg:flex">
      <div className="flex items-center gap-2.5 border-b border-slate-700 px-5 py-5">
        <Logo tone="dark" className="h-7 w-auto" />
        <span className="text-lg font-bold tracking-tight text-white">Welbody</span>
      </div>

      <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-4" aria-label={t('nav.main')}>
        {groups.map(g => (
          <div key={g.group}>
            {groups.length > 1 && <p className="mb-1 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">{t(g.group)}</p>}
            <div className="space-y-0.5">
              {g.items.map(item => {
                const Icon = item.icon
                const on = isActive(item.to, pathname)
                return (
                  <Link key={item.id} to={item.to} aria-current={on ? 'page' : undefined}
                    className={`flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-all duration-150 ${on ? 'bg-primary-600 text-white shadow-sm' : 'text-slate-300 hover:bg-slate-700 hover:text-white'}`}>
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{t(item.label)}</span>
                  </Link>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {mode === 'install' && (
        <div className="px-3 pb-2">
          <button type="button" onClick={install} className="flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-slate-300 hover:bg-slate-700 hover:text-white">
            <Download className="h-4 w-4" aria-hidden="true" />{t('pwa.install')}
          </button>
        </div>
      )}
      <div className="border-t border-slate-700 px-4 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary-600 text-sm font-bold text-white" aria-hidden="true">
            {user?.username?.[0]?.toUpperCase()}
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium text-white">{user?.full_name || user?.username}</p>
            <p className="truncate text-xs text-slate-400">{user?.role?.replace('_', ' ')}{user?.hospital_name ? ` · ${user.hospital_name}` : ''}</p>
          </div>
        </div>
      </div>
    </aside>
  )
}
