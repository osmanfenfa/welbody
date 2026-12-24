// Phones and small tablets: a bottom bar with the role's four main tasks and "More"
// (everything else, language, install, notifications, sign out). No sidebar.
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { BellRing, Download, LayoutGrid, LogOut, Share, Smartphone, X } from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { LanguageSelect, useT } from '../i18n/I18nProvider'
import { isActive, menuFor, tabsFor } from './nav'
import { useNotifications } from '../utils/notify'
import { enablePhoneNotifications, notificationsSupported, useInstall } from '../utils/pwa'
import { useSignOut } from '../utils/useSignOut'

function Tab({ to, icon, label, active, badge }) {
  const Icon = icon
  return (
    <Link to={to} aria-current={active ? 'page' : undefined}
      className="group relative flex min-h-[56px] flex-1 flex-col items-center justify-center gap-0.5 pt-1.5 pb-1 text-[11px] font-medium">
      <span className={`flex h-8 w-14 items-center justify-center rounded-full transition-colors ${active ? 'bg-primary-100 text-primary-700' : 'text-slate-500 group-active:bg-slate-100'}`}>
        <Icon className="h-[22px] w-[22px]" strokeWidth={active ? 2.4 : 2} aria-hidden="true" />
      </span>
      <span className={`max-w-full truncate px-1 ${active ? 'text-primary-700' : 'text-slate-500'}`}>{label}</span>
      {badge > 0 && (
        <span className="absolute left-1/2 top-1 ml-2 min-w-[18px] rounded-full bg-red-500 px-1 text-center text-[10px] font-bold leading-[18px] text-white ring-2 ring-white">
          {badge > 99 ? '99+' : badge}
        </span>
      )}
    </Link>
  )
}

function MoreSheet({ onClose, tabIds }) {
  const { user } = useAuth()
  const { t } = useT()
  const { pathname } = useLocation()
  const signOut = useSignOut()
  const { mode, install } = useInstall()
  const [permission, setPermission] = useState(notificationsSupported() ? Notification.permission : 'unsupported')
  const groups = menuFor(user?.role)
    .map(g => ({ ...g, items: g.items.filter(i => !tabIds.has(i.id)) }))
    .filter(g => g.items.length)

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = '' }
  }, [onClose])

  return (
    <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label={t('nav.more')}>
      <button type="button" className="absolute inset-0 h-full w-full bg-slate-900/40" onClick={onClose} aria-label={t('nav.close')} />
      <div className="absolute inset-x-0 bottom-0 max-h-[85dvh] overflow-y-auto rounded-t-3xl bg-white pb-[calc(env(safe-area-inset-bottom)+1rem)] shadow-2xl">
        <div className="sticky top-0 z-10 flex items-center gap-3 border-b border-slate-100 bg-white px-5 pb-3 pt-2">
          <span className="absolute left-1/2 top-1.5 h-1 w-10 -translate-x-1/2 rounded-full bg-slate-200" aria-hidden="true" />
          <div className="mt-3 flex h-10 w-10 items-center justify-center rounded-full bg-primary-600 text-sm font-bold text-white" aria-hidden="true">
            {(user?.full_name || user?.username || '?')[0].toUpperCase()}
          </div>
          <div className="mt-3 min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-slate-900">{user?.full_name || user?.username}</p>
            <p className="truncate text-xs text-slate-500">{user?.role?.replace('_', ' ')}</p>
          </div>
          <button type="button" onClick={onClose} className="mt-3 rounded-full p-2 text-slate-500 hover:bg-slate-100" aria-label={t('nav.close')}>
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <nav className="space-y-4 px-4 pt-3" aria-label={t('nav.more')}>
          {groups.map(g => (
            <div key={g.group}>
              <p className="mb-1.5 px-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">{t(g.group)}</p>
              <div className="grid grid-cols-4 gap-1">
                {g.items.map(item => {
                  const Icon = item.icon
                  const on = isActive(item.to, pathname)
                  return (
                    <Link key={item.id} to={item.to} onClick={onClose} aria-current={on ? 'page' : undefined}
                      className={`flex min-h-[76px] flex-col items-center justify-center gap-1.5 rounded-2xl px-1 text-center text-[11px] font-medium leading-tight ${on ? 'bg-primary-50 text-primary-700' : 'text-slate-600 active:bg-slate-100'}`}>
                      <span className={`flex h-10 w-10 items-center justify-center rounded-2xl ${on ? 'bg-primary-600 text-white' : 'bg-slate-100 text-slate-600'}`}>
                        <Icon className="h-5 w-5" aria-hidden="true" />
                      </span>
                      {t(item.label)}
                    </Link>
                  )
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="mt-4 space-y-2 border-t border-slate-100 px-4 pt-4">
          {mode === 'install' && (
            <button type="button" onClick={() => install().then(onClose)} className="btn-primary w-full justify-center">
              <Download className="h-4 w-4" aria-hidden="true" />{t('pwa.install')}
            </button>
          )}
          {mode === 'ios' && (
            <p className="flex items-start gap-2 rounded-xl bg-slate-50 px-3 py-2.5 text-xs text-slate-600">
              <Smartphone className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{t('pwa.iosHint')} <Share className="inline h-3.5 w-3.5" aria-label="Share" /></span>
            </p>
          )}
          {permission === 'default' && (
            <button type="button" onClick={async () => setPermission(await enablePhoneNotifications())} className="btn-secondary w-full justify-center">
              <BellRing className="h-4 w-4" aria-hidden="true" />{t('pwa.enableNotifications')}
            </button>
          )}
          <div className="flex items-center gap-2">
            <LanguageSelect className="flex-1" />
            <button type="button" onClick={signOut} className="btn-secondary flex-1 justify-center text-red-600">
              <LogOut className="h-4 w-4" aria-hidden="true" />{t('header.logout')}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function BottomNav() {
  const { user } = useAuth()
  const { t } = useT()
  const { pathname } = useLocation()
  const { unread } = useNotifications()
  const [open, setOpen] = useState(false)
  const tabs = tabsFor(user?.role)
  const tabIds = new Set(tabs.map(x => x.id))
  const inTabs = tabs.some(x => isActive(x.to, pathname))

  return (
    <>
      <nav aria-label={t('nav.main')}
        className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur supports-[backdrop-filter]:bg-white/80 lg:hidden">
        <div className="mx-auto flex max-w-xl">
          {tabs.map(x => <Tab key={x.id} to={x.to} icon={x.icon} label={t(x.label)} active={isActive(x.to, pathname)} />)}
          <button type="button" onClick={() => setOpen(true)} aria-expanded={open} aria-haspopup="dialog"
            className="group relative flex min-h-[56px] flex-1 flex-col items-center justify-center gap-0.5 pt-1.5 pb-1 text-[11px] font-medium">
            <span className={`flex h-8 w-14 items-center justify-center rounded-full ${!inTabs || open ? 'bg-primary-100 text-primary-700' : 'text-slate-500 group-active:bg-slate-100'}`}>
              <LayoutGrid className="h-[22px] w-[22px]" aria-hidden="true" />
            </span>
            <span className={!inTabs || open ? 'text-primary-700' : 'text-slate-500'}>{t('nav.more')}</span>
            {unread > 0 && <span className="absolute left-1/2 top-1.5 ml-3 h-2.5 w-2.5 rounded-full bg-red-500 ring-2 ring-white" aria-hidden="true" />}
          </button>
        </div>
      </nav>
      {open && <MoreSheet onClose={() => setOpen(false)} tabIds={tabIds} />}
    </>
  )
}
