import client from './client'
export const login       = (data) => client.post('/auth/login', data)
export const adminSignup = (data) => client.post('/admin/signup', data)
export const getMe       = ()     => client.get('/auth/me')
