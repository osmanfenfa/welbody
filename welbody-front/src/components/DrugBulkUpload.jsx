import { useState } from 'react'
import { Upload, FileSpreadsheet, Download, CheckCircle2, AlertTriangle, ArrowRight } from 'lucide-react'
import { drugImport, drugImportTemplate } from '../api/pharmacy'
import { downloadBlob, blobErrorMessage, errorMessage } from '../utils/files'

const MODES = [
  { value: 'add', label: 'Add to stock', hint: 'A delivery: quantities are added to what is on the shelf.' },
  { value: 'replace', label: 'Replace stock', hint: 'A stock count: quantities become the new stock level.' },
]

function Stat({ value, label, tone }) {
  const tones = { green: 'bg-green-50 text-green-700 border-green-200', blue: 'bg-blue-50 text-blue-700 border-blue-200', red: 'bg-red-50 text-red-700 border-red-200' }
  return (
    <div className={`flex-1 rounded-lg border px-3 py-2 ${tones[tone]}`}>
      <p className="text-lg font-bold leading-tight">{value}</p>
      <p className="text-xs">{label}</p>
    </div>
  )
}

function Outcome({ row }) {
  if (row.action === 'error') {
    return <span className="text-red-600">{row.errors.join('; ')}</span>
  }
  if (row.action === 'create') {
    return <span className="text-green-700">New medicine · stock {row.new_stock}</span>
  }
  return (
    <span className="text-blue-700 inline-flex items-center gap-1">
      Stock {row.current_stock} <ArrowRight className="h-3 w-3" /> {row.new_stock}
    </span>
  )
}

// Upload many medicines at once from an Excel or CSV file: check first, then import.
export default function DrugBulkUpload({ onDone, onClose }) {
  const [file, setFile] = useState(null)
  const [mode, setMode] = useState('add')
  const [check, setCheck] = useState(null)
  const [onlyProblems, setOnlyProblems] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  const reset = () => { setCheck(null); setResult(null); setError('') }

  const template = async (format) => {
    try { downloadBlob(await drugImportTemplate(format), `medicines-template.${format}`) }
    catch (e) { setError(await blobErrorMessage(e, 'Could not download the template')) }
  }

  const run = async (dryRun) => {
    if (!file) return
    setBusy(true); setError('')
    try {
      const { data } = await drugImport(file, { dry_run: dryRun, mode })
      if (dryRun) setCheck(data)
      else { setResult(data.imported); setCheck(null); onDone?.() }
    } catch (e) {
      setError(errorMessage(e, 'Could not read the file'))
    } finally { setBusy(false) }
  }

  if (result) {
    return (
      <div className="text-center py-6 space-y-3">
        <CheckCircle2 className="h-12 w-12 text-green-500 mx-auto" />
        <p className="text-lg font-semibold text-slate-900">Upload complete</p>
        <p className="text-sm text-slate-600">
          {result.created} new medicine{result.created === 1 ? '' : 's'} added, {result.updated} updated
          {result.skipped ? `, ${result.skipped} row${result.skipped === 1 ? '' : 's'} skipped` : ''}.
        </p>
        <div className="flex justify-center gap-3 pt-2">
          <button onClick={() => { setFile(null); reset() }} className="btn-secondary">Upload another file</button>
          <button onClick={onClose} className="btn-primary">Done</button>
        </div>
      </div>
    )
  }

  const s = check?.summary
  const rows = (check?.rows || []).filter(r => !onlyProblems || r.action === 'error')
  const valid = s ? s.create + s.update : 0

  return (
    <div className="space-y-5">
      <div className="rounded-lg bg-slate-50 border border-slate-200 p-4 text-sm text-slate-600 space-y-2">
        <p><b className="text-slate-800">1.</b> Download the template, fill one medicine per row (only <b>Name</b> is required), and save it.</p>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => template('xlsx')} className="btn-secondary text-xs py-1.5"><Download className="h-3.5 w-3.5" />Excel template</button>
          <button type="button" onClick={() => template('csv')} className="btn-secondary text-xs py-1.5"><Download className="h-3.5 w-3.5" />CSV template</button>
        </div>
        <p className="text-xs text-slate-500">A row updates an existing medicine when its name, strength and formulation match.</p>
      </div>

      <div>
        <p className="label"><b>2.</b> Choose the file</p>
        <label className={`flex items-center gap-3 rounded-lg border-2 border-dashed px-4 py-4 cursor-pointer transition ${file ? 'border-primary-300 bg-primary-50' : 'border-slate-200 hover:border-primary-300'}`}>
          <FileSpreadsheet className={`h-8 w-8 shrink-0 ${file ? 'text-primary-600' : 'text-slate-400'}`} />
          <div className="min-w-0">
            <p className="text-sm font-medium text-slate-800 truncate">{file ? file.name : 'Select an .xlsx or .csv file'}</p>
            <p className="text-xs text-slate-500">{file ? `${(file.size / 1024).toFixed(0)} KB · click to change` : 'Up to 5 MB and 5,000 medicines'}</p>
          </div>
          <input type="file" className="sr-only" accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
            onChange={e => { setFile(e.target.files?.[0] || null); e.target.value = ''; reset() }} />
        </label>
      </div>

      <div>
        <p className="label"><b>3.</b> Quantities in the file</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {MODES.map(m => (
            <label key={m.value} className={`rounded-lg border px-3 py-2 cursor-pointer ${mode === m.value ? 'border-primary-400 bg-primary-50' : 'border-slate-200'}`}>
              <span className="flex items-center gap-2 text-sm font-medium text-slate-800">
                <input type="radio" name="mode" checked={mode === m.value} onChange={() => { setMode(m.value); reset() }} />{m.label}
              </span>
              <span className="block text-xs text-slate-500 mt-0.5 ml-5">{m.hint}</span>
            </label>
          ))}
        </div>
      </div>

      {error && <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}

      {s && (
        <div className="space-y-3">
          <div className="flex gap-2">
            <Stat value={s.create} label="new medicines" tone="green" />
            <Stat value={s.update} label="stock updates" tone="blue" />
            <Stat value={s.errors} label="rows with problems" tone="red" />
          </div>
          {s.ignored_columns.length > 0 && (
            <p className="text-xs text-slate-500">Columns not used: {s.ignored_columns.join(', ')}</p>
          )}
          {s.errors > 0 && (
            <div className="flex items-center justify-between text-xs">
              <span className="flex items-center gap-1 text-amber-700"><AlertTriangle className="h-3.5 w-3.5" />Rows with problems will be skipped. Fix them in the file and check again, or import the rest.</span>
              <label className="flex items-center gap-1 text-slate-600 shrink-0 ml-2"><input type="checkbox" checked={onlyProblems} onChange={e => setOnlyProblems(e.target.checked)} />Only problems</label>
            </div>
          )}
          <div className="max-h-64 overflow-y-auto border border-slate-200 rounded-lg">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 sticky top-0">
                <tr><th className="table-th w-14">Row</th><th className="table-th">Medicine</th><th className="table-th w-20">Qty</th><th className="table-th">Result</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map(r => (
                  <tr key={r.row} className={r.action === 'error' ? 'bg-red-50/50' : ''}>
                    <td className="px-4 py-2 text-slate-400">{r.row}</td>
                    <td className="px-4 py-2 text-slate-800">{r.name || <span className="text-slate-400">—</span>} <span className="text-xs text-slate-500">{[r.strength, r.formulation].filter(Boolean).join(' · ')}</span></td>
                    <td className="px-4 py-2 text-slate-600">{r.quantity ?? '—'}</td>
                    <td className="px-4 py-2 text-xs"><Outcome row={r} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-3 pt-1">
        {!s ? (
          <button onClick={() => run(true)} disabled={!file || busy} className="btn-primary"><Upload className="h-4 w-4" />{busy ? 'Checking…' : 'Check file'}</button>
        ) : (
          <button onClick={() => run(false)} disabled={!valid || busy} className="btn-primary">
            <CheckCircle2 className="h-4 w-4" />{busy ? 'Importing…' : `Import ${valid} medicine${valid === 1 ? '' : 's'}`}
          </button>
        )}
        <button onClick={onClose} className="btn-secondary">Cancel</button>
      </div>
    </div>
  )
}
