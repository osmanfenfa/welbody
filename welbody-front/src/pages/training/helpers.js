// Shared non-component helpers for the training pages.
import { AlignLeft, FileText, Film, Image as ImageIcon, Link2, Mic, Presentation } from 'lucide-react'
import { materialFile } from '../../api/training'
import { credentialPdf } from '../../api/ops'
import { blobErrorMessage, downloadBlob, openBlob } from '../../utils/files'

export const KIND_ICON = { pdf: FileText, ppt: Presentation, video: Film, audio: Mic, image: ImageIcon, link: Link2, text: AlignLeft }

export const ADD_KINDS = [
  { kind: 'document', label: 'PDF or PowerPoint', icon: FileText },
  { kind: 'video', label: 'Video', icon: Film },
  { kind: 'audio', label: 'Audio', icon: Mic },
  { kind: 'image', label: 'Picture', icon: ImageIcon },
  { kind: 'link', label: 'Link', icon: Link2 },
  { kind: 'text', label: 'Reading', icon: AlignLeft },
]

// Open (PDF) or download (slides) a course document.
export async function openDocument(m, onError) {
  try {
    const r = await materialFile(m.material_id)
    if (m.kind === 'pdf') openBlob(r)
    else downloadBlob(r, m.filename || 'slides.pptx')
    return true
  } catch (err) {
    onError(await blobErrorMessage(err, 'Could not open the file'))
    return false
  }
}

export async function downloadCertificate(credentialId, name, onError) {
  try { downloadBlob(await credentialPdf(credentialId), `certificate-${name}.pdf`) }
  catch (err) { onError(await blobErrorMessage(err, 'Download failed')) }
}
