import { createContext, useContext, useState, useCallback } from 'react'
import { login as apiLogin } from '../api/auth'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem('wb_user') || 'null') }
    catch { return null }
  })

  const loginFn = useCallback(async (username, password) => {
    const { data } = await apiLogin({ username, password })
    localStorage.setItem('wb_token', data.access_token)
    const userData = {
      user_id: data.user_id,
      username: data.username,
      role: data.role,
      hospital_id: data.hospital_id,
      permissions: data.permissions,
    }
    localStorage.setItem('wb_user', JSON.stringify(userData))
    setUser(userData)
    return userData
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('wb_token')
    localStorage.removeItem('wb_user')
    setUser(null)
  }, [])

  const hasRole = useCallback((...roles) => {
    return roles.map(r => r.toUpperCase()).includes(user?.role?.toUpperCase())
  }, [user])

  return (
    <AuthContext.Provider value={{ user, login: loginFn, logout, hasRole, isAuthenticated: !!user }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
