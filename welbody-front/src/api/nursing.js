import client from './client'
export const getMyAssignments   = () => client.get('/nursing/my-assignments')
export const getAssignedPatient = (id) => client.get(`/nursing/assigned-patients/${id}`)
export const logCareActivity    = (id, d) => client.post(`/nursing/assigned-patients/${id}/care-activities`, d)
export const getCareActivities  = (id) => client.get(`/nursing/assigned-patients/${id}/care-activities`)
