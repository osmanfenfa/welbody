// Training courses: the admin builds and gives courses; staff work through them.
import client from './client'

// Admin: courses
export const trainingOptions = () => client.get('/training/options')
export const listCourses = () => client.get('/training/courses')
export const getCourse = (id) => client.get(`/training/courses/${id}`)
export const createCourse = (d) => client.post('/training/courses', d)
export const updateCourse = (id, d) => client.put(`/training/courses/${id}`, d)
export const deleteCourse = (id) => client.delete(`/training/courses/${id}`)
export const publishCourse = (id) => client.post(`/training/courses/${id}/publish`)
export const unpublishCourse = (id) => client.post(`/training/courses/${id}/unpublish`)
export const archiveCourse = (id) => client.post(`/training/courses/${id}/archive`)
export const assignCourse = (id, userIds) => client.post(`/training/courses/${id}/assign`, { user_ids: userIds })
export const setCover = (id, media) => client.put(`/training/courses/${id}/cover`, media)

// Admin: modules
export const addModule = (id, d) => client.post(`/training/courses/${id}/modules`, d)
export const updateModule = (mid, d) => client.put(`/training/modules/${mid}`, d)
export const deleteModule = (mid) => client.delete(`/training/modules/${mid}`)
export const reorderModules = (id, ids) => client.put(`/training/courses/${id}/modules/order`, { module_ids: ids })

// Admin: parts
export const addDocument = (id, file, fields, onProgress) =>
  client.post(`/training/courses/${id}/materials/file`, file, {
    params: { filename: file.name, ...fields },
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
    onUploadProgress: (e) => onProgress?.(e.total ? e.loaded / e.total : 0),
  })
export const addMedia = (id, d) => client.post(`/training/courses/${id}/materials/media`, d)
export const addLink = (id, d) => client.post(`/training/courses/${id}/materials/link`, d)
export const addText = (id, d) => client.post(`/training/courses/${id}/materials/text`, d)
export const updateMaterial = (mid, d) => client.put(`/training/materials/${mid}`, d)
export const reorderMaterials = (moduleId, ids) => client.put(`/training/modules/${moduleId}/materials/order`, { material_ids: ids })
export const deleteMaterial = (mid) => client.delete(`/training/materials/${mid}`)
export const mediaSignature = (kind) => client.post('/training/media/signature', { kind })

// Admin: quizzes
export const addAssessment = (id, d) => client.post(`/training/courses/${id}/assessments`, d)
export const getAssessment = (aid) => client.get(`/training/assessments/${aid}`)
export const updateAssessment = (aid, d) => client.put(`/training/assessments/${aid}`, d)
export const deleteAssessment = (aid) => client.delete(`/training/assessments/${aid}`)
export const addQuestion = (aid, d) => client.post(`/training/assessments/${aid}/questions`, d)
export const updateQuestion = (qid, d) => client.put(`/training/questions/${qid}`, d)
export const deleteQuestion = (qid) => client.delete(`/training/questions/${qid}`)

// Admin: people
export const enrolmentDetail = (eid) => client.get(`/training/enrolments/${eid}`)
export const removeEnrolment = (eid) => client.delete(`/training/enrolments/${eid}`)
export const withdrawEnrolment = (eid, text) => client.post(`/training/enrolments/${eid}/withdraw`, { text })
export const reinstateEnrolment = (eid) => client.post(`/training/enrolments/${eid}/reinstate`)
export const signPractical = (eid, d) => client.post(`/training/enrolments/${eid}/practical`, d)
export const approveEnrolment = (eid) => client.post(`/training/enrolments/${eid}/approve`)
export const returnEnrolment = (eid, text) => client.post(`/training/enrolments/${eid}/return`, { text })
export const resetAttempts = (eid, aid) => client.post(`/training/enrolments/${eid}/assessments/${aid}/reset`)
export const revokeCertificate = (cid, reason) => client.post(`/training/certificates/${cid}/revoke`, { reason })

// Staff
export const myTraining = () => client.get('/training/mine')
export const myCourse = (id) => client.get(`/training/mine/${id}`)
export const openPart = (eid, mid) => client.post(`/training/enrolments/${eid}/materials/${mid}/open`)
export const markDone = (eid, mid) => client.post(`/training/enrolments/${eid}/materials/${mid}/done`)
export const startAttempt = (eid, aid) => client.post(`/training/enrolments/${eid}/assessments/${aid}/start`)
export const submitAttempt = (atid, answers) => client.post(`/training/attempts/${atid}/submit`, { answers })
export const completeCourse = (eid) => client.post(`/training/enrolments/${eid}/complete`)
export const materialFile = (mid) => client.get(`/training/materials/${mid}/file`, { responseType: 'blob' })

// Anyone (no sign-in)
export const verifyCertificate = (code) => client.get(`/training/verify/${encodeURIComponent(code)}`)

// Sends a video, recording or picture straight to Cloudinary with the server's signature, then
// returns what the server needs to attach it (it checks Cloudinary's own signature on the result).
export async function uploadToCloudinary(file, kind, onProgress) {
  const { data: sig } = await mediaSignature(kind)
  const form = new FormData()
  form.append('file', file)
  for (const k of ['api_key', 'timestamp', 'signature', 'folder', 'allowed_formats']) form.append(k, sig[k])
  const result = await new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', sig.upload_url)
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress?.(e.loaded / e.total) }
    xhr.onload = () => {
      let body = {}
      try { body = JSON.parse(xhr.responseText) } catch { /* not JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body)
      else reject(new Error(body?.error?.message || 'The upload to Cloudinary failed.'))
    }
    xhr.onerror = () => reject(new Error('The upload stopped. Check the connection and try again.'))
    xhr.send(form)
  })
  return {
    public_id: result.public_id, version: String(result.version), signature: result.signature,
    format: result.format, duration: result.duration ?? null,
  }
}
