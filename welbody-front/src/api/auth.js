import client from './client'
export const login       = (data) => client.post('/auth/login', data)
export const logout      = ()     => client.post('/auth/logout')
export const adminSignup = (data) => client.post('/admin/signup', data)
export const getMe       = ()     => client.get('/auth/me')
// password: only when the API answers 428 password_required (a device new for this card)
export const badgeLogin  = (token, password) => client.post('/auth/badge-login', password ? { token, password } : { token })
