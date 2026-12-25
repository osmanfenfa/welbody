import client from './client'
export const login       = (data) => client.post('/auth/login', data)
export const logout      = ()     => client.post('/auth/logout')
// First step of a sign-up: emails a code. { required: false } when the server does not ask for it.
export const signupEmailCode = (data) => client.post('/admin/signup/email-code', data)
export const adminSignup = (data) => client.post('/admin/signup', data)
export const getMe       = ()     => client.get('/auth/me')
// password: only when the API answers 428 password_required (a device new for this card)
export const badgeLogin  = (token, password) => client.post('/auth/badge-login', password ? { token, password } : { token })
// Two-step sign-in. mfa_token comes from the 428 answer to a password sign-in.
export const mfaSetup    = (mfa_token)       => client.post('/auth/mfa/setup', { mfa_token })
export const mfaEnable   = (mfa_token, code) => client.post('/auth/mfa/enable', { mfa_token, code })
export const mfaVerify   = (mfa_token, code) => client.post('/auth/mfa/verify', { mfa_token, code })
export const mfaStatus   = ()                => client.get('/auth/mfa/status')
