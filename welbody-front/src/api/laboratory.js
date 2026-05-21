import client from './client'
export const getPending     = () => client.get('/lab-technician/requests/pending')
export const getInProgress  = () => client.get('/lab-technician/requests/in-progress')
export const getCompleted   = () => client.get('/lab-technician/completed')
export const startRequest   = (id) => client.put(`/lab-technician/requests/${id}/start`)
export const submitResult   = (d) => client.post('/lab-technician/results', d)
export const getDashboard   = () => client.get('/lab-technician/dashboard')
