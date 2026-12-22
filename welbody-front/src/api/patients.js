import client from './client'
export const listPatients       = (p) => client.get('/triage/patients', { params: p })
export const getPatient         = (id) => client.get(`/triage/patients/${id}`)
export const registerPatient    = (d) => client.post('/triage/patients/register', d)
export const updatePatient      = (id, d) => client.put(`/triage/patients/${id}`, d)
export const getPatientCard     = (id) => client.get(`/triage/patients/${id}/id-card`, { responseType: 'blob' })
