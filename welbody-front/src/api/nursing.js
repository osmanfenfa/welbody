import client from './client'
export const getMyAssignments   = (params) => client.get('/nursing/my-assignments', { params })
export const getAssignedPatient = (id) => client.get(`/nursing/assigned-patients/${id}`)
export const logCareActivity    = (id, d) => client.post(`/nursing/assigned-patients/${id}/care-activities`, d)
export const getCareActivities  = (id) => client.get(`/nursing/assigned-patients/${id}/care-activities`)
