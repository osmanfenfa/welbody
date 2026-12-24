import { useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { useT } from '../i18n/I18nProvider'
import { outbox } from './offline'
import { unsubscribePush } from './push'

// Sign out, warning first if work saved offline has not been sent yet.
export function useSignOut() {
  const { logout } = useAuth()
  const { t } = useT()
  const navigate = useNavigate()
  return async () => {
    const waiting = outbox().filter((i) => !i.error).length
    if (waiting && !window.confirm(t('offline.logoutWarning', { count: waiting }))) return
    await unsubscribePush()
    await logout()
    navigate('/login')
  }
}
