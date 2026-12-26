import { useEffect, useRef, useState } from 'react'
import { FileText, Image as ImageIcon, Upload } from 'lucide-react'
import { getDocument, listDocuments, uploadDocument } from '../../api/records'
import { useForms } from './logic'
import { FormError } from '../form'
import EmptyState from '../EmptyState'
import { PageLoader } from '../LoadingSpinner'
import { blobErrorMessage, errorMessage, openBlob } from '../../utils/files'
import { fmtDateTime } from '../../utils/dates'
import { Paged } from '../ui'

const MAX_MB = 10

export default function DocumentsPanel({ patientId, canUpload, encounterId }) {
  const forms = useForms()
  const [version, setVersion] = useState(0)
  const [result, setResult] = useState({ key: null, docs: [] })
  const [type, setType] = useState('')
  const [description, setDescription] = useState('')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef(null)
  const key = `${patientId}:${version}`

  useEffect(() => {
    let live = true
    listDocuments(patientId)
      .then(r => { if (live) setResult({ key, docs: r.data.documents }) })
      .catch(() => { if (live) setResult({ key, docs: [] }) })
    return () => { live = false }
  }, [patientId, key])

  const upload = async (e) => {
    e.preventDefault()
    if (!file || !type) return
    if (file.size > MAX_MB * 1024 * 1024) { setError(`The file is larger than ${MAX_MB} MB.`); return }
    setBusy(true); setError('')
    try {
      await uploadDocument(patientId, file, { documentType: type, description, encounterId })
      setFile(null); setDescription(''); setType('')
      if (input.current) input.current.value = ''
      setVersion(v => v + 1)
    } catch (err) { setError(errorMessage(err, 'Upload failed')) } finally { setBusy(false) }
  }

  const open = async (doc) => {
    try { openBlob(await getDocument(doc.document_id)) }
    catch (err) { alert(await blobErrorMessage(err, 'Could not open the document')) }
  }

  return (
    <div className="space-y-4">
      {canUpload && (
        <form onSubmit={upload} className="card space-y-3 p-4">
          <FormError error={error} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="label" htmlFor="doc-type">Type</label>
              <select id="doc-type" className="input" value={type} onChange={e => setType(e.target.value)} required>
                <option value="">Choose…</option>
                {(forms?.document_types || []).map(t => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="doc-desc">Description</label>
              <input id="doc-desc" className="input" value={description} onChange={e => setDescription(e.target.value)} maxLength={1000} />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <input ref={input} type="file" accept="application/pdf,image/jpeg,image/png,image/webp" aria-label="File"
              onChange={e => setFile(e.target.files?.[0] || null)} className="text-sm" />
            <span className="text-xs text-slate-400">PDF, JPEG, PNG or WebP, up to {MAX_MB} MB. Stored encrypted.</span>
            <button type="submit" disabled={busy || !file || !type} className="btn-primary ml-auto">
              <Upload className="h-4 w-4" aria-hidden="true" />{busy ? 'Uploading…' : 'Upload'}
            </button>
          </div>
        </form>
      )}

      {result.key !== key && !result.docs.length ? <PageLoader /> : result.docs.length === 0 ? (
        <div className="card"><EmptyState title="No documents yet" /></div>
      ) : (
        <Paged as="ul" className="card divide-y divide-slate-100">
          {result.docs.map(d => {
            const Icon = d.content_type === 'application/pdf' ? FileText : ImageIcon
            return (
              <li key={d.document_id}>
                <button type="button" onClick={() => open(d)} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-slate-50">
                  <Icon className="h-5 w-5 shrink-0 text-slate-400" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-900">{d.document_type}{d.description ? ` — ${d.description}` : ''}</p>
                    <p className="text-xs text-slate-500">{d.filename} · {(d.size / 1024).toFixed(0)} KB · {d.uploaded_by} · {fmtDateTime(d.created_at)}</p>
                  </div>
                </button>
              </li>
            )
          })}
        </Paged>
      )}
    </div>
  )
}
