import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

const BACKEND = process.env.VITE_API_TARGET || 'http://localhost:8001'

const proxyRoutes = [
  '/auth', '/admin', '/triage', '/doctor',
  '/lab-technician', '/lab-catalog', '/nursing', '/pharmacy',
  '/inventory', '/appointments', '/departments',
  '/directory', '/care-assignments', '/feedback', '/fhir', '/records',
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

function originOf(url) {
  try { return new URL(url).origin } catch { return '' }
}

// Production builds carry a Content-Security-Policy in index.html. The dev server
// does not (Vite injects inline scripts for hot reload). frame-ancestors cannot be
// set from a meta tag: the hosting server sends it (see public/_headers).
function contentSecurityPolicy(apiUrl) {
  const api = originOf(apiUrl)
  const policy = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob:",
    `connect-src 'self'${api ? ' ' + api : ''}`,
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ].join('; ')
  return {
    name: 'welbody-csp',
    apply: 'build',
    transformIndexHtml(html) {
      return html.replace(
        '<meta charset="UTF-8" />',
        `<meta charset="UTF-8" />\n    <meta http-equiv="Content-Security-Policy" content="${policy}" />\n    <meta name="referrer" content="strict-origin-when-cross-origin" />`,
      )
    },
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  return {
    plugins: [react(), contentSecurityPolicy(env.VITE_API_URL)],
    server: {
      port: 5173,
      proxy,
    },
  }
})
