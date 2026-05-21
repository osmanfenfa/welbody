import client from './client'
export const listAppointments   = (p) => client.get('/appointments', { params: p })
export const getTodayAppts      = (p) => client.get('/appointments/today', { params: p })
export const getAppointment     = (id) => client.get(`/appointments/${id}`)
export const createAppointment  = (d) => client.post('/appointments', d)
export const updateAppointment  = (id, d) => client.put(`/appointments/${id}`, d)
export const updateStatus       = (id, d) => client.patch(`/appointments/${id}/status`, d)
