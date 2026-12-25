import { createContext, useContext, useState, useCallback, useEffect } from 'react'
import { login as apiLogin, logout as apiLogout, adminSignup as apiSignup, badgeLogin as apiBadgeLogin, mfaVerify as apiMfaVerify } from '../api/auth'
import { refreshSession, setAccessToken, setSessionExpiredHandler } from '../api/client'
import { flushOutbox, setOfflineUser } from '../utils/offline'
import { pageIsOff, permissionIsOff } from '../utils/features'

const AuthContext = createContext(null)

const toUser = (data) => ({
  user_id: data.user_id,
  username: data.username,
  role: data.role,
  hospital_id: data.hospital_id,
  hospital_name: data.hospital_name || null,
  permissions: data.permissions || [],
  disabled_features: data.disabled_features || [],
  idle_timeout_minutes: data.idle_timeout_minutes || 30,
  mfa_enabled: !!data.mfa_enabled,
})

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  // True until we know whether the refresh cookie still holds a valid session.
  const [restoring, setRestoring] = useState(true)
  // Why the last session ended ("idle" | "expired"), shown on the sign-in page.
  const [signedOutReason, setSignedOutReason] = useState(null)
  const [idleMinutes, setIdleMinutes] = useState(30)

  useEffect(() => {
    // Drop any credentials an older version of the app left in storage.
    localStorage.removeItem('wb_token')
    localStorage.removeItem('wb_user')

    setSessionExpiredHandler(() => { setUser((u) => { if (u) setSignedOutReason('expired'); return null }) })
    refreshSession()
      .then((data) => { const u = toUser(data); setIdleMinutes(u.idle_timeout_minutes); setUser(u) })
      .catch(() => setUser(null))
      .finally(() => setRestoring(false))
  }, [])

  // The offline outbox belongs to whoever is signed in; send what waited for them.
  useEffect(() => {
    setOfflineUser(user?.user_id)
    if (user) flushOutbox()
  }, [user])

  const startSession = useCallback((data) => {
    setSignedOutReason(null)
    setAccessToken(data.access_token)
    const u = toUser(data)
    setIdleMinutes(u.idle_timeout_minutes)
    setUser(u)
    return u
  }, [])

  const loginFn = useCallback(async (username, password) => {
    const { data } = await apiLogin({ username, password })
    return startSession(data)
  }, [startSession])

  const loginWithBadge = useCallback(async (token, password) => {
    const { data } = await apiBadgeLogin(token, password)
    return startSession(data)
  }, [startSession])

  // Second sign-in step; a 6-digit code or a recovery code.
  const verifyMfa = useCallback(async (token, code) => {
    const { data } = await apiMfaVerify(token, code)
    return startSession(data)
  }, [startSession])

  const signup = useCallback(async (payload) => {
    const { data } = await apiSignup(payload)
    if (data.status === 'pending') return data // waits for the Super Admin: no session yet
    return startSession(data)
  }, [startSession])

  const logout = useCallback(async (reason = null) => {
    try { await apiLogout() } catch { /* already logged out on the server */ }
    setAccessToken(null)
    setUser(null)
    setSignedOutReason(reason)
    window.dispatchEvent(new Event('wb:logout')) // clears offline caches (utils/offline.js)
  }, [])

  const hasRole = useCallback((...roles) => {
    return roles.map(r => r.toUpperCase()).includes(user?.role?.toUpperCase())
  }, [user])

  // A switched-off feature counts as "may not", so its buttons disappear everywhere.
  const can = useCallback((permission) => !!user?.permissions?.includes(permission) && !permissionIsOff(user, permission), [user])
  const pageOn = useCallback((path) => !pageIsOff(user, path), [user])

  return (
    <AuthContext.Provider value={{
      user, login: loginFn, loginWithBadge, signup, logout, hasRole, can, pageOn, restoring, isAuthenticated: !!user,
      verifyMfa, startSession, signedOutReason, idleMinutes,
    }}>
      {children}
    </AuthContext.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
