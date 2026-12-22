import client from './client'
export const listLabTests   = (p) => client.get('/lab-catalog', { params: p })
export const addLabTest     = (d) => client.post('/lab-catalog', d)
export const updateLabTest  = (id, d) => client.patch(`/lab-catalog/${id}`, d)
