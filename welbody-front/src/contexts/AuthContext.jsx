import { createContext, useContext, useState, useCallback, useEffect } from 'react'
import { login as apiLogin, logout as apiLogout, adminSignup as apiSignup, badgeLogin as apiBadgeLogin } from '../api/auth'
import { refreshSession, setAccessToken, setSessionExpiredHandler } from '../api/client'

const AuthContext = createContext(null)

const toUser = (data) => ({
  user_id: data.user_id,
  username: data.username,
  role: data.role,
  hospital_id: data.hospital_id,
  permissions: data.permissions || [],
})

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  // True until we know whether the refresh cookie still holds a valid session.
  const [restoring, setRestoring] = useState(true)

  useEffect(() => {
    // Drop any credentials an older version of the app left in storage.
    localStorage.removeItem('wb_token')
    localStorage.removeItem('wb_user')

    setSessionExpiredHandler(() => setUser(null))
    refreshSession()
      .then((data) => setUser(toUser(data)))
      .catch(() => setUser(null))
      .finally(() => setRestoring(false))
  }, [])

  const startSession = useCallback((data) => {
    setAccessToken(data.access_token)
    const u = toUser(data)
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

  const signup = useCallback(async (payload) => {
    const { data } = await apiSignup(payload)
    return startSession(data)
  }, [startSession])

  const logout = useCallback(async () => {
    try { await apiLogout() } catch { /* already logged out on the server */ }
    setAccessToken(null)
    setUser(null)
  }, [])

  const hasRole = useCallback((...roles) => {
    return roles.map(r => r.toUpperCase()).includes(user?.role?.toUpperCase())
  }, [user])

  const can = useCallback((permission) => !!user?.permissions?.includes(permission), [user])

  return (
    <AuthContext.Provider value={{ user, login: loginFn, loginWithBadge, signup, logout, hasRole, can, restoring, isAuthenticated: !!user }}>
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
