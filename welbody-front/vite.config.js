import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const BACKEND = process.env.VITE_API_TARGET || 'http://localhost:8001'

const proxyRoutes = [
  '/auth', '/admin', '/triage', '/doctor',
  '/lab-technician', '/lab-catalog', '/nursing', '/pharmacy',
  '/inventory', '/appointments', '/departments',
  '/directory', '/care-assignments', '/feedback', '/fhir', '/records',
  '/rota', '/leave', '/announcements', '/credentials', '/workload', '/wards',
  '/handover', '/tasks', '/notifications', '/free-care', '/stock', '/equipment', '/training', '/push', '/support', '/platform',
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
    // Training videos and pictures come from Cloudinary; uploads go straight to it.
    "img-src 'self' data: blob: https://res.cloudinary.com",
    "media-src 'self' blob: https://res.cloudinary.com",
    `connect-src 'self'${api ? ' ' + api : ''} https://api.cloudinary.com`,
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

// Fills in the service worker's file list and version after a build, so a phone stores
// the whole app on its first visit and every new build replaces the old copy.
function serviceWorkerPrecache() {
  let outDir = 'dist'
  let files = []
  return {
    name: 'welbody-sw',
    apply: 'build',
    configResolved(config) { outDir = resolve(config.root, config.build.outDir) },
    generateBundle(_, bundle) {
      files = Object.keys(bundle).filter((f) => /\.(js|css|woff2?|svg|png)$/.test(f) && !f.endsWith('.map'))
    },
    writeBundle() {
      const path = resolve(outDir, 'sw.js')
      const urls = [...files.map((f) => `/${f}`), '/manifest.webmanifest', '/favicon.svg',
        '/icons/icon-192.png', '/icons/badge-72.png']
      const version = createHash('sha256').update(urls.join('|')).digest('hex').slice(0, 10)
      const sw = readFileSync(path, 'utf8')
        .replace("const VERSION = 'dev'", `const VERSION = '${version}'`)
        .replace('const PRECACHE = []', `const PRECACHE = ${JSON.stringify(urls)}`)
      writeFileSync(path, sw)
    },
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  return {
    plugins: [react(), contentSecurityPolicy(env.VITE_API_URL), serviceWorkerPrecache()],
    server: {
      port: 5173,
      proxy,
    },
  }
})
