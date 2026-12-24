// The parts of a module (documents, videos, recordings, pictures, links, readings): adding and editing them.
import { useState } from 'react'
import { Download, ExternalLink, Upload } from 'lucide-react'
import { addDocument, addLink, addMedia, addText, updateMaterial, uploadToCloudinary } from '../../api/training'
import Modal from '../../components/Modal'
import { Field, FormActions, FormError, FormGrid } from '../../components/form'
import { attempt } from '../../utils/useApi'
import { blobErrorMessage } from '../../utils/files'
import { openDocument } from './helpers'
import { KIND_NAMES } from './labels'

const ACCEPT = {
  document: '.pdf,.ppt,.pptx,application/pdf,application/vnd.ms-powerpoint,application/vnd.openxmlformats-officedocument.presentationml.presentation',
  video: 'video/mp4,video/quicktime,video/webm,video/3gpp,.mp4,.mov,.webm,.m4v,.3gp',
  audio: 'audio/mpeg,audio/mp4,audio/aac,audio/wav,audio/ogg,.mp3,.m4a,.aac,.wav,.ogg,.opus',
  image: 'image/jpeg,image/png,image/webp',
}
const HINT = {
  document: 'PDF, PPT or PPTX, up to 20 MB.',
  video: 'MP4, MOV or WebM, up to 100 MB. Short videos (under 10 minutes) play best on phones.',
  audio: 'MP3, M4A, AAC, WAV or OGG.',
  image: 'JPEG, PNG or WebP.',
}
const TITLES = {
  document: 'Add a PDF or PowerPoint', video: 'Add a video', audio: 'Add an audio recording', image: 'Add a picture',
  link: 'Add a link', text: 'Add a reading',
}

export function OpenButton({ m, onError }) {
  if (m.kind === 'pdf' || m.kind === 'ppt') {
    return (
      <button type="button" className="btn-ghost px-2" aria-label={`Open ${m.title}`} onClick={() => openDocument(m, onError)}>
        {m.kind === 'pdf' ? <ExternalLink className="h-4 w-4" aria-hidden="true" /> : <Download className="h-4 w-4" aria-hidden="true" />}
      </button>
    )
  }
  if (!m.url) return null
  return <a className="btn-ghost px-2" href={m.url} target="_blank" rel="noopener noreferrer" aria-label={`Open ${m.title}`}><ExternalLink className="h-4 w-4" aria-hidden="true" /></a>
}

function Flags({ flags, set }) {
  return (
    <FormGrid cols={3}>
      <label className="flex min-h-[2.75rem] items-center gap-2 text-sm">
        <input type="checkbox" className="h-4 w-4" checked={flags.mandatory} onChange={e => set({ ...flags, mandatory: e.target.checked })} />Required
      </label>
      <label className="flex min-h-[2.75rem] items-center gap-2 text-sm">
        <input type="checkbox" className="h-4 w-4" checked={flags.allow_download} onChange={e => set({ ...flags, allow_download: e.target.checked })} />Can be downloaded
      </label>
      <Field label="Minutes it takes">
        <input type="number" min={1} max={1000} className="input" value={flags.est_minutes} onChange={e => set({ ...flags, est_minutes: e.target.value })} />
      </Field>
    </FormGrid>
  )
}

const flagBody = (f) => ({ mandatory: f.mandatory, allow_download: f.allow_download, est_minutes: f.est_minutes === '' ? null : Number(f.est_minutes) })

export function AddPart({ kind, courseId, moduleId, cloudinary, onClose, onSaved }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [file, setFile] = useState(null)
  const [url, setUrl] = useState('')
  const [body, setBody] = useState('')
  const [flags, setFlags] = useState({ mandatory: true, allow_download: true, est_minutes: '' })
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState('')
  const media = kind === 'video' || kind === 'audio' || kind === 'image'
  const needsCloud = media && !cloudinary
  const hasFile = kind === 'document' || media

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (hasFile && !file) { setError('Choose a file.'); return }
    setProgress(0)
    try {
      const name = title.trim() || (file ? file.name.replace(/\.[^.]+$/, '') : '')
      const common = { title: name, description: description || null, module_id: moduleId, ...flagBody(flags) }
      if (kind === 'document') {
        const params = Object.fromEntries(Object.entries(common).filter(([, v]) => v !== null && v !== undefined))
        await addDocument(courseId, file, params, setProgress)
      } else if (kind === 'link') await addLink(courseId, { ...common, url: url.trim() })
      else if (kind === 'text') await addText(courseId, { ...common, body })
      else {
        const uploaded = await uploadToCloudinary(file, kind, setProgress)
        await addMedia(courseId, { ...uploaded, ...common, kind })
      }
      onSaved()
    } catch (err) {
      setError(err?.response ? (await blobErrorMessage(err, 'Could not add it')) : (err?.message || 'Could not add it'))
      setProgress(null)
    }
  }

  return (
    <Modal open onClose={onClose} title={TITLES[kind]} size={kind === 'text' ? 'lg' : 'md'}>
      <form className="space-y-4" onSubmit={submit}>
        <FormError error={error} />
        {needsCloud ? (
          <p className="text-sm text-amber-700">Uploads of videos, recordings and pictures are not set up on this server yet (Cloudinary). Add the video as a link instead, for example a YouTube address.</p>
        ) : (
          <>
            {kind === 'link' && (
              <Field label="Address" required hint="Starts with https://">
                <input className="input" type="url" value={url} onChange={e => setUrl(e.target.value)} required placeholder="https://" />
              </Field>
            )}
            {hasFile && (
              <Field label="File" required hint={HINT[kind]}>
                <input className="input" type="file" accept={ACCEPT[kind]} onChange={e => setFile(e.target.files?.[0] || null)} required />
              </Field>
            )}
            <Field label="Title" required={!hasFile} hint={hasFile ? 'Empty: the file name.' : undefined}>
              <input className="input" value={title} onChange={e => setTitle(e.target.value)} required={!hasFile} minLength={2} />
            </Field>
            {kind === 'text' && (
              <Field label="Text" required>
                <textarea className="input min-h-[12rem]" value={body} onChange={e => setBody(e.target.value)} required />
              </Field>
            )}
            <Field label="Note for staff (optional)">
              <textarea className="input min-h-[3rem]" value={description} onChange={e => setDescription(e.target.value)} />
            </Field>
            <Flags flags={flags} set={setFlags} />
            {progress !== null && hasFile && (
              <div aria-live="polite">
                <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full bg-primary-600 transition-all" style={{ width: `${Math.round(progress * 100)}%` }} /></div>
                <p className="mt-1 text-xs text-slate-500">{progress < 1 ? `Uploading… ${Math.round(progress * 100)}%` : 'Saving…'}</p>
              </div>
            )}
          </>
        )}
        <FormActions saving={progress !== null} savingLabel="Adding…" label="Add" icon={Upload} onCancel={onClose} disabled={needsCloud} />
      </form>
    </Modal>
  )
}

export function EditPart({ part, modules, onClose, onSaved }) {
  const [form, setForm] = useState({
    title: part.title, description: part.description || '', body: part.body || '', module_id: part.module_id,
  })
  const [flags, setFlags] = useState({ mandatory: part.mandatory, allow_download: part.allow_download, est_minutes: part.est_minutes ?? '' })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }))
  return (
    <Modal open onClose={onClose} title={`Edit ${KIND_NAMES[part.kind]?.toLowerCase() || 'part'}`} size={part.kind === 'text' ? 'lg' : 'md'}>
      <form className="space-y-4" onSubmit={async (e) => {
        e.preventDefault()
        setSaving(true)
        const r = await attempt(() => updateMaterial(part.material_id, {
          title: form.title, description: form.description || null, body: part.kind === 'text' ? form.body : null,
          module_id: form.module_id, ...flagBody(flags),
        }), setError, 'Could not save')
        setSaving(false)
        if (r) onSaved()
      }}>
        <FormError error={error} />
        <Field label="Title" required><input className="input" value={form.title} onChange={set('title')} required minLength={2} /></Field>
        {part.kind === 'text' && <Field label="Text" required><textarea className="input min-h-[12rem]" value={form.body} onChange={set('body')} required /></Field>}
        <Field label="Note for staff"><textarea className="input min-h-[3rem]" value={form.description} onChange={set('description')} /></Field>
        <Flags flags={flags} set={setFlags} />
        {modules.length > 1 && (
          <Field label="Module">
            <select className="input" value={form.module_id} onChange={set('module_id')}>
              {modules.map(m => <option key={m.module_id} value={m.module_id}>{m.title}</option>)}
            </select>
          </Field>
        )}
        <FormActions saving={saving} onCancel={onClose} />
      </form>
    </Modal>
  )
}
