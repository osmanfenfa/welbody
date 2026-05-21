import axios from 'axios'

// In dev the Vite proxy forwards these paths to the backend (no CORS needed).
// In production set VITE_API_URL to the backend base URL.
const BASE_URL = import.meta.env.VITE_API_URL || ''

const client = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
})

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('wb_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const isAuthEndpoint = error.config?.url?.startsWith('/auth') || error.config?.url?.startsWith('/admin')
    if (error.response?.status === 401 && !isAuthEndpoint) {
      localStorage.removeItem('wb_token')
      localStorage.removeItem('wb_user')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

export default client
