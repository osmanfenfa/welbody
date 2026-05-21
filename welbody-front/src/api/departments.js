import client from './client'
export const listDepartments    = (p) => client.get('/departments', { params: p })
export const createDepartment   = (d) => client.post('/departments', d)
export const updateDepartment   = (id, d) => client.put(`/departments/${id}`, d)
export const deleteDepartment   = (id) => client.delete(`/departments/${id}`)
export const assignStaff        = (deptId, userId) => client.put(`/departments/${deptId}/assign-staff/${userId}`)
