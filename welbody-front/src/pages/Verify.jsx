// Public page: anyone holding a Welbody training certificate (or scanning its QR code) checks it is genuine.
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { BadgeCheck, CircleAlert, ShieldX } from 'lucide-react'
import Logo from '../components/Logo'
import { verifyCertificate } from '../api/training'
import { fmtDate } from '../utils/dates'

const LOOK = {
  Valid: { icon: BadgeCheck, box: 'border-green-200 bg-green-50 text-green-800', text: 'This certificate is genuine and valid.' },
  Expired: { icon: CircleAlert, box: 'border-amber-200 bg-amber-50 text-amber-800', text: 'This certificate is genuine but has expired.' },
  Revoked: { icon: ShieldX, box: 'border-red-200 bg-red-50 text-red-800', text: 'This certificate has been revoked and is no longer valid.' },
}

export default function Verify() {
  const { code } = useParams()
  const [state, setState] = useState({ loading: true })

  useEffect(() => {
    let live = true
    verifyCertificate(code)
      .then(r => live && setState({ data: r.data }))
      .catch(err => live && setState({ error: err?.response?.status === 404 ? 'No certificate matches this code. It may have been typed wrongly, or it is not genuine.' : 'Could not check the certificate. Try again in a moment.' }))
    return () => { live = false }
  }, [code])

  const d = state.data
  const look = d && LOOK[d.state]
  return (
    <main className="flex min-h-screen items-start justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-md space-y-4">
        <Logo className="mx-auto h-10 w-auto" />
        <h1 className="text-center text-lg font-bold text-slate-900">Certificate check</h1>
        {state.loading && <p className="text-center text-sm text-slate-500" role="status">Checking…</p>}
        {state.error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">{state.error}</p>}
        {d && (
          <div className="card space-y-3 p-4">
            <p role="status" className={`flex items-center gap-2 rounded-lg border p-3 text-sm font-semibold ${look.box}`}>
              <look.icon className="h-5 w-5 shrink-0" aria-hidden="true" />{look.text}
            </p>
            <dl className="grid grid-cols-[auto,1fr] gap-x-4 gap-y-1.5 text-sm">
              <dt className="text-slate-500">Name</dt><dd className="font-medium text-slate-900">{d.staff_name}</dd>
              <dt className="text-slate-500">Course</dt><dd className="text-slate-900">{d.course_title}</dd>
              {d.hospital_name && <><dt className="text-slate-500">Issued by</dt><dd className="text-slate-900">{d.hospital_name}</dd></>}
              <dt className="text-slate-500">Number</dt><dd className="font-mono text-slate-900">{d.number}</dd>
              <dt className="text-slate-500">Issued on</dt><dd className="text-slate-900">{fmtDate(d.issued_on)}</dd>
              {d.expires_on && <><dt className="text-slate-500">Valid until</dt><dd className="text-slate-900">{fmtDate(d.expires_on)}</dd></>}
              {d.score !== null && d.score !== undefined && <><dt className="text-slate-500">Score</dt><dd className="text-slate-900">{d.score}%</dd></>}
              {d.revoked_on && <><dt className="text-slate-500">Revoked on</dt><dd className="text-red-700">{fmtDate(d.revoked_on)}</dd></>}
            </dl>
          </div>
        )}
      </div>
    </main>
  )
}
