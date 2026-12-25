// The Super Admin: every hospital, their status and their features. No patient data.
import client from './client'

const one = (id) => `/platform/hospitals/${encodeURIComponent(id)}`
export const platformSummary = () => client.get('/platform/summary')
export const platformFeatures = () => client.get('/platform/features')
export const platformHospitals = (params) => client.get('/platform/hospitals', { params })
export const platformHospital = (id) => client.get(one(id))
export const editHospital = (id, d) => client.put(one(id), d)
export const setHospitalStatus = (id, action, reason) => client.post(`${one(id)}/status`, { action, reason: reason || null })
export const setHospitalFeatures = (id, disabled) => client.put(`${one(id)}/features`, { disabled })
export const platformActivity = (params) => client.get('/platform/activity', { params })
