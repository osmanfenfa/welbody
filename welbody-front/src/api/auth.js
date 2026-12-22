import client from './client'
export const login       = (data) => client.post('/auth/login', data)
export const logout      = ()     => client.post('/auth/logout')
export const adminSignup = (data) => client.post('/admin/signup', data)
export const getMe       = ()     => client.get('/auth/me')
export const badgeLogin  = (token) => client.post('/auth/badge-login', { token })
