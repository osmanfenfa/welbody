import client from './client'
export const listCareAssignments   = (p) => client.get('/care-assignments', { params: p })
export const createCareAssignment  = (d) => client.post('/care-assignments', d)
export const setAssignmentStatus   = (id, status) => client.patch(`/care-assignments/${id}/status`, { status })
