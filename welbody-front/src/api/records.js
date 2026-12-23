import client from './client'

// The patient record beyond quick registration (sections defined by the server).
export const getForms        = () => client.get('/records/forms')
export const scoreTriage     = (d) => client.post('/records/score', d)
export const getRecord       = (pid) => client.get(`/records/patients/${pid}`)
export const saveSection     = (pid, key, data, encounterId) =>
  client.put(`/records/patients/${pid}/sections/${key}`, data, { params: { encounter_id: encounterId || undefined } })
export const addItem         = (pid, key, data, encounterId) =>
  client.post(`/records/patients/${pid}/sections/${key}/items`, data, { params: { encounter_id: encounterId || undefined } })
export const updateItem      = (pid, key, itemId, data, encounterId) =>
  client.put(`/records/patients/${pid}/sections/${key}/items/${itemId}`, data, { params: { encounter_id: encounterId || undefined } })
export const deleteItem      = (pid, key, itemId, encounterId) =>
  client.delete(`/records/patients/${pid}/sections/${key}/items/${itemId}`, { params: { encounter_id: encounterId || undefined } })
export const newVisit        = (pid, d) => client.post(`/records/patients/${pid}/visits`, d)
export const setVisitStatus  = (encounterId, status) => client.put(`/records/visits/${encounterId}/status`, { status })

export const listDocuments   = (pid) => client.get(`/records/patients/${pid}/documents`)
export const uploadDocument  = (pid, file, { documentType, description, encounterId }) =>
  client.post(`/records/patients/${pid}/documents`, file, {
    params: { document_type: documentType, filename: file.name, description: description || undefined, encounter_id: encounterId || undefined },
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
  })
export const getDocument     = (docId) => client.get(`/records/documents/${docId}`, { responseType: 'blob' })
export const getPatientPhoto = (pid) => client.get(`/records/patients/${pid}/photo`, { responseType: 'blob' })

// Admin: identity, contacts, payment and staff involved (no clinical detail).
export const adminListPatients = (p) => client.get('/admin/patients', { params: p })
export const adminGetPatient   = (pid) => client.get(`/admin/patients/${pid}`)
