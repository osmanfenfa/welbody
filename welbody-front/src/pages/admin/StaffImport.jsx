// Adding many staff at once from Excel or CSV: check the file, then create the accounts and
// hand out the temporary passwords (shown once, with a printable list).
import { useState } from 'react'
import { Download, FileSpreadsheet, Printer, Upload } from 'lucide-react'
import { staffImport, staffImportTemplate } from '../../api/admin'
import Modal from '../../components/Modal'
import { FormError } from '../../components/form'
import { Pill } from '../../components/ui'
import { blobErrorMessage, downloadBlob, errorMessage } from '../../utils/files'

const ROLE = { DOCTOR: 'Doctor', ATTENDING_DOCTOR: 'Attending doctor', NURSE: 'Nurse', SURGEON: 'Surgeon', TRIAGE: 'Triage officer', LAB_TECHNICIAN: 'Lab technician', PHARMACIST: 'Pharmacist' }

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]))

function printSlips(created) {
  const rows = created.map(c => `<tr><td>${esc(c.full_name)}</td><td>${esc(ROLE[c.role] || c.role)}</td><td><b>${esc(c.username)}</b></td><td><code>${esc(c.temporary_password)}</code></td></tr>`).join('')
  const win = window.open('', '_blank')
  if (!win) return
  win.document.write(`<!doctype html><title>Welbody sign-in details</title><style>body{font:14px system-ui;margin:24px}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:10px 6px;text-align:left}code{font-size:15px}</style>
<h2>Welbody sign-in details</h2><p>Cut along the lines and give each person their own row. Keep this paper safe and destroy it once everyone has signed in.</p>
<table><tr><th>Name</th><th>Role</th><th>Username</th><th>Temporary password</th></tr>${rows}</table>`)
  win.document.close()
  win.print()
}

export default function StaffImport({ onClose, onDone }) {
  const [file, setFile] = useState(null)
  const [check, setCheck] = useState(null)
  const [created, setCreated] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const run = async (dryRun) => {
    setBusy(true); setError('')
    try {
      const { data } = await staffImport(file, { dry_run: dryRun })
      if (dryRun) setCheck(data)
      else { setCreated(data.created || []); onDone() }
    } catch (e) { setError(errorMessage(e, 'The file could not be read')) }
    finally { setBusy(false) }
  }
  const template = async (format) => {
    try { downloadBlob(await staffImportTemplate(format), `staff-template.${format}`) }
    catch (e) { setError(await blobErrorMessage(e, 'Download failed')) }
  }

  return (
    <Modal open onClose={onClose} title="Add staff from Excel or CSV" size="xl">
      <div className="space-y-4">
        <FormError error={error} />
        {created ? (
          <>
            <p className="text-sm font-semibold text-green-700">{created.length} account{created.length === 1 ? '' : 's'} created.</p>
            <p className="text-sm text-red-600 font-semibold">These temporary passwords are shown only now. Print them or write them down before closing.</p>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr><th className="table-th">Name</th><th className="table-th">Role</th><th className="table-th">Username</th><th className="table-th">Temporary password</th></tr></thead>
                <tbody>{created.map(c => (
                  <tr key={c.username}><td className="table-td">{c.full_name}</td><td className="table-td">{ROLE[c.role] || c.role}</td>
                    <td className="table-td font-semibold">{c.username}</td><td className="table-td font-mono">{c.temporary_password}</td></tr>
                ))}</tbody>
              </table>
            </div>
            <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
              <button type="button" className="btn-secondary" onClick={() => printSlips(created)}><Printer className="h-4 w-4" aria-hidden="true" />Print sign-in slips</button>
              <button type="button" className="btn-primary" onClick={onClose}>Done</button>
            </div>
          </>
        ) : (
          <>
            <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-600">
              <li>Download the template and fill one row per person (Full name and Role are required).</li>
              <li>Upload it and check the result. Nothing is saved until you press "Create accounts".</li>
              <li>Each new account gets a temporary password to hand to the person, or print ID cards for card sign-in.</li>
            </ol>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary" onClick={() => template('xlsx')}><Download className="h-4 w-4" aria-hidden="true" />Template (Excel)</button>
              <button type="button" className="btn-secondary" onClick={() => template('csv')}><Download className="h-4 w-4" aria-hidden="true" />Template (CSV)</button>
            </div>
            <div>
              <label className="label" htmlFor="staff-file">Staff file (.xlsx or .csv)</label>
              <input id="staff-file" type="file" className="input" accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={e => { setFile(e.target.files?.[0] || null); setCheck(null) }} />
            </div>
            {check && (
              <>
                <p className="text-sm">
                  <span className="font-semibold">{check.summary.rows} rows:</span>{' '}
                  <span className="font-semibold text-green-700">{check.summary.create} ready</span>
                  {check.summary.errors > 0 && <>, <span className="font-semibold text-red-600">{check.summary.errors} with problems (skipped)</span></>}
                </p>
                <div className="max-h-[40vh] overflow-auto">
                  <table className="w-full text-sm">
                    <thead><tr><th className="table-th">Row</th><th className="table-th">Name</th><th className="table-th">Role</th><th className="table-th">Username</th><th className="table-th">Check</th></tr></thead>
                    <tbody>{check.rows.map(r => (
                      <tr key={r.row}>
                        <td className="table-td text-slate-400">{r.row}</td><td className="table-td">{r.full_name || '—'}</td>
                        <td className="table-td">{ROLE[r.role] || '—'}</td><td className="table-td">{r.username || '—'}</td>
                        <td className="table-td">
                          {r.errors.length ? <span className="text-red-600 font-semibold">{r.errors.join('; ')}</span> : <Pill tone="green">Ready</Pill>}
                          {r.warnings.length > 0 && <span className="block text-xs text-amber-700">{r.warnings.join('; ')}</span>}
                        </td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              </>
            )}
            <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
              <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button>
              {!check ? (
                <button type="button" className="btn-primary" disabled={!file || busy} onClick={() => run(true)}><FileSpreadsheet className="h-4 w-4" aria-hidden="true" />{busy ? 'Checking…' : 'Check file'}</button>
              ) : (
                <button type="button" className="btn-primary" disabled={!check.summary.create || busy} onClick={() => run(false)}><Upload className="h-4 w-4" aria-hidden="true" />{busy ? 'Creating…' : `Create ${check.summary.create} accounts`}</button>
              )}
            </div>
          </>
        )}
      </div>
    </Modal>
  )
}
