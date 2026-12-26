// Everything sent to me: lab results, long waits, tasks, swaps, leave, announcements...
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BellRing, CheckCheck, FlaskConical, Hourglass, ListTodo, Megaphone, CalendarDays, BadgeCheck, Wrench, Bell } from 'lucide-react'
import { useNotifications } from '../../utils/notify'
import { enablePhoneNotifications, notificationsSupported } from '../../utils/pwa'
import { fmtDateTime } from '../../utils/dates'
import { Paged } from '../../components/ui'

const ICONS = {
  lab_result: FlaskConical, long_wait: Hourglass, task: ListTodo, task_due: ListTodo, announcement: Megaphone,
  rota: CalendarDays, swap: CalendarDays, leave: CalendarDays, credential: BadgeCheck, equipment: Wrench,
}

export default function Notifications() {
  const navigate = useNavigate()
  const { latest, unread, markRead } = useNotifications()
  const [permission, setPermission] = useState(notificationsSupported() ? Notification.permission : 'unsupported')

  return (
    <div className="mx-auto max-w-2xl space-y-3">
      {permission === 'default' && (
        <div className="card flex flex-wrap items-center gap-3 p-4">
          <BellRing className="h-6 w-6 text-primary-600" aria-hidden="true" />
          <p className="min-w-0 flex-1 text-sm text-slate-700">Get alerts on this phone even when Welbody is in the background.</p>
          <button type="button" className="btn-primary" onClick={async () => setPermission(await enablePhoneNotifications())}>Turn on</button>
        </div>
      )}
      {permission === 'denied' && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">Phone notifications are blocked for this site. Allow them in the browser's site settings to get alerts.</p>
      )}
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-600">{unread ? `${unread} unread` : 'All read'}</p>
        {unread > 0 && <button type="button" className="btn-ghost" onClick={() => markRead('all')}><CheckCheck className="h-4 w-4" aria-hidden="true" />Mark all read</button>}
      </div>
      <Paged as="ul" className="card divide-y divide-slate-100">
        {latest.length === 0 && <li className="px-4 py-10 text-center text-sm text-slate-500">No notifications yet.</li>}
        {latest.map(n => {
          const Icon = ICONS[n.kind] || Bell
          return (
            <li key={n.notification_id}>
              <button type="button" onClick={() => { markRead(n.notification_id); if (n.link) navigate(n.link) }}
                className={`flex w-full items-start gap-3 px-4 py-3 text-left active:bg-slate-50 ${n.read_at ? '' : 'bg-primary-50/40'}`}>
                <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${n.read_at ? 'bg-slate-100 text-slate-500' : 'bg-primary-100 text-primary-700'}`}>
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className={`block text-sm ${n.read_at ? 'text-slate-700' : 'font-semibold text-slate-900'}`}>{n.title}</span>
                  {n.body && <span className="block truncate text-xs text-slate-500">{n.body}</span>}
                  <span className="block text-[11px] text-slate-400">{fmtDateTime(n.created_at)}</span>
                </span>
                {!n.read_at && <span className="mt-2 h-2.5 w-2.5 shrink-0 rounded-full bg-primary-600" aria-label="Unread" />}
              </button>
            </li>
          )
        })}
      </Paged>
    </div>
  )
}
