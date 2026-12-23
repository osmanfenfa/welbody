import axios from 'axios'

// In dev the Vite proxy forwards these paths to the backend (no CORS needed).
// In production set VITE_API_URL to the backend base URL.
const BASE_URL = import.meta.env.VITE_API_URL || ''

// The access token lives only in memory: it is never written to localStorage,
// so an XSS bug cannot read a long-lived credential from storage. The refresh
// token is an httpOnly cookie the browser sends to /auth/* automatically.
let accessToken = null
let onSessionExpired = () => {}

export const setAccessToken = (token) => { accessToken = token }
export const setSessionExpiredHandler = (fn) => { onSessionExpired = fn }

const client = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

client.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`
  return config
})

// One refresh at a time: concurrent 401s wait for the same request.
let refreshing = null
export function refreshSession() {
  if (!refreshing) {
    refreshing = axios
      .post(`${BASE_URL}/auth/refresh`, null, { withCredentials: true })
      .then(({ data }) => { accessToken = data.access_token; return data })
      .finally(() => { refreshing = null })
  }
  return refreshing
}

const NO_RETRY = ['/auth/login', '/auth/badge-login', '/auth/refresh', '/auth/logout', '/admin/login', '/admin/signup', '/auth/mfa/']

client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config
    const url = original?.url || ''
    if (error.response?.status !== 401 || original?._retried || NO_RETRY.some((p) => url.startsWith(p))) {
      return Promise.reject(error)
    }
    original._retried = true
    try {
      await refreshSession()
      original.headers.Authorization = `Bearer ${accessToken}`
      return client(original)
    } catch {
      accessToken = null
      onSessionExpired()
      return Promise.reject(error)
    }
  }
)

export default client
