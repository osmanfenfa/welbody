import client from './client'
export const listStaff       = (p) => client.get('/directory/staff', { params: p })
export const lookupPatients  = (p) => client.get('/directory/patients', { params: p })
