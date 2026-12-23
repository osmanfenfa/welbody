import client from './client'
export const getPending     = (params) => client.get('/lab-technician/requests/pending', { params })
export const getInProgress  = (params) => client.get('/lab-technician/requests/in-progress', { params })
export const getCompleted   = (params) => client.get('/lab-technician/completed', { params })
export const startRequest   = (id) => client.put(`/lab-technician/requests/${id}/start`)
export const submitResult   = (d) => client.post('/lab-technician/results', d)
export const getDashboard   = () => client.get('/lab-technician/dashboard')
