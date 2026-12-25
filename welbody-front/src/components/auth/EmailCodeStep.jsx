import { useState } from 'react'
import { AlertCircle, KeyRound, MailCheck } from 'lucide-react'
import LoadingSpinner from '../LoadingSpinner'
import { AuthField, AuthNotice, authPrimaryBtn } from './AuthShell'
import { errorMessage } from '../../utils/files'
import { useT } from '../../i18n/I18nProvider'

// Sign-up, second step: the code sent to the admin's email address. The account is created only
// when it is right. onSubmit(code) and onResend() throw what the server answered.
export default function EmailCodeStep({ email, onSubmit, onResend, onBack }) {
  const { t } = useT()
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState({ tone: 'info', text: '' })

  const run = async (fn, done) => {
    setBusy(true); setNotice({ tone: 'info', text: '' })
    try {
      await fn()
      if (done) setNotice({ tone: 'info', text: done })
    } catch (err) {
      setNotice({ tone: 'error', text: err.response ? errorMessage(err, t('common.error')) : t('common.serverDown') })
      setCode('')
    } finally { setBusy(false) }
  }

  return (
    <form onSubmit={(e) => { e.preventDefault(); run(() => onSubmit(code)) }} className="space-y-[var(--auth-gap)]" noValidate>
      <p className="text-center text-base leading-6 text-[#c9d6ec]">
        {t('verify.sentTo')} <strong className="break-all text-white">{email}</strong>. {t('verify.enter')}
      </p>
      <AuthNotice tone={notice.tone} icon={notice.tone === 'error' ? AlertCircle : MailCheck}>{notice.text}</AuthNotice>
      <AuthField icon={KeyRound} label={t('verify.code')} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
        inputMode="numeric" autoComplete="one-time-code" placeholder="123456" autoFocus />
      <button type="submit" disabled={busy || code.length !== 6} className={authPrimaryBtn}>
        {busy ? <LoadingSpinner size="sm" /> : <><MailCheck className="h-6 w-6" /> {t('verify.submit')}</>}
      </button>
      <div className="flex items-center justify-between text-sm">
        <button type="button" disabled={busy} onClick={() => { setCode(''); run(onResend, t('verify.resent')) }} className="text-[#2fa9f6] hover:underline disabled:opacity-60">{t('verify.resend')}</button>
        <button type="button" disabled={busy} onClick={onBack} className="text-[#b6c4dc] hover:text-white">{t('verify.change')}</button>
      </div>
      <p className="text-center text-xs leading-4 text-[#93a7c7]">{t('verify.spam')}</p>
    </form>
  )
}
