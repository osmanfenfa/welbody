import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const BACKEND = process.env.VITE_API_TARGET || 'http://localhost:8000'

const proxyRoutes = [
  '/auth', '/admin', '/triage', '/doctor',
  '/lab-technician', '/nursing', '/pharmacy',
  '/inventory', '/appointments', '/departments',
  '/users', '/patients',
]

const proxy = Object.fromEntries(
  proxyRoutes.map((route) => [
    route,
    { target: BACKEND, changeOrigin: true, secure: false },
  ])
)

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy,
  },
})
