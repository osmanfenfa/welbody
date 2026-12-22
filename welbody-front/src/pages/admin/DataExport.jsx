import { useEffect, useState } from 'react'
import { Download, FileSpreadsheet, FileText, ShieldAlert } from 'lucide-react'
import { exportData, exportDatasets } from '../../api/admin'
import { blobErrorMessage, downloadBlob } from '../../utils/files'

export default function DataExport() {
  const [datasets, setDatasets] = useState([])
  const [selected, setSelected] = useState([])
  const [format, setFormat] = useState('xlsx')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    exportDatasets().then(r => { setDatasets(r.data.datasets); setSelected(r.data.datasets.map(d => d.key)) })
  }, [])

  const toggle = (key) => setSelected(s => (s.includes(key) ? s.filter(k => k !== key) : [...s, key]))
  const all = selected.length === datasets.length

  const download = async () => {
    setBusy(true); setError('')
    try {
      const res = await exportData({ format, datasets: all ? 'all' : selected.join(',') })
      downloadBlob(res, format === 'xlsx' ? 'welbody-export.xlsx' : selected.length === 1 ? `${selected[0]}.csv` : 'welbody-export.zip')
    } catch (e) {
      setError(await blobErrorMessage(e, 'Export failed'))
    } finally { setBusy(false) }
  }

  const output = format === 'xlsx'
    ? 'One Excel workbook: a summary sheet plus one formatted sheet per dataset (frozen header row, filters).'
    : selected.length === 1 ? 'One CSV file.' : 'A ZIP file with one CSV per dataset.'

  return (
    <div className="max-w-3xl">
      <div className="card p-5 mb-4 flex gap-3 bg-orange-50 border-orange-200">
        <ShieldAlert className="h-5 w-5 text-orange-600 shrink-0 mt-0.5" />
        <p className="text-sm text-orange-800">
          Exports contain patient health information. Store the file securely and share it only with people
          entitled to see it. Every export is recorded in the audit log. Passwords and sign-in secrets are never exported.
        </p>
      </div>

      <div className="card p-5 space-y-5">
        <div>
          <p className="label">Format</p>
          <div className="flex gap-2">
            {[{ key: 'xlsx', label: 'Excel (.xlsx)', icon: FileSpreadsheet }, { key: 'csv', label: 'CSV', icon: FileText }].map(f => (
              <button key={f.key} onClick={() => setFormat(f.key)}
                className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border ${format === f.key ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'}`}>
                <f.icon className="h-4 w-4" />{f.label}
              </button>
            ))}
          </div>
          <p className="text-xs text-slate-500 mt-2">{output}</p>
        </div>

        <div>
          <div className="flex items-center justify-between mb-2">
            <p className="label mb-0">Data</p>
            <button onClick={() => setSelected(all ? [] : datasets.map(d => d.key))} className="text-xs text-primary-600 hover:underline">
              {all ? 'Clear all' : 'Select all'}
            </button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {datasets.map(d => (
              <label key={d.key} className="flex items-center gap-2 text-sm text-slate-700 px-3 py-2 rounded-lg border border-slate-200 hover:bg-slate-50 cursor-pointer">
                <input type="checkbox" checked={selected.includes(d.key)} onChange={() => toggle(d.key)} className="rounded" />
                {d.title}
              </label>
            ))}
          </div>
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}
        <button onClick={download} disabled={busy || !selected.length} className="btn-primary">
          <Download className="h-4 w-4" />{busy ? 'Preparing…' : 'Download'}
        </button>
      </div>
    </div>
  )
}
