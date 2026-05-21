import client from './client'
export const listUsers   = (p) => client.get('/admin/users', { params: p })
export const createUser  = (d) => client.post('/admin/users', d)
export const updateUser  = (id, d) => client.put(`/admin/users/${id}`, d)
export const deleteUser  = (id) => client.delete(`/admin/users/${id}`)
export const assignRole  = (id, d) => client.put(`/admin/users/${id}/role`, d)
export const listAudit   = (p) => client.get('/admin/audit-logs', { params: p })
