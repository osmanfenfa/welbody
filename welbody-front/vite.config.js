import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const BACKEND = process.env.VITE_API_TARGET || 'http://localhost:8001'

const proxyRoutes = [
  '/auth', '/admin', '/triage', '/doctor',
  '/lab-technician', '/lab-catalog', '/nursing', '/pharmacy',
  '/inventory', '/appointments', '/departments',
  '/directory', '/care-assignments', '/feedback',
]

// Some app pages share a prefix with the API (/admin/users, /appointments, ...).
// A browser loading or refreshing such a page asks for HTML: serve the app for that,
// and proxy only the API calls (which ask for JSON or files).
const servePagesLocally = (req) => {
  if (req.method === 'GET' && (req.headers.accept || '').includes('text/html')) return '/index.html'
}

const proxy = Object.fromEntries(
  proxyRoutes.map((route) => [
    route,
    { target: BACKEND, changeOrigin: true, secure: false, bypass: servePagesLocally },
  ])
)

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy,
  },
})
