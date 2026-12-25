// Starts a throw-away backend for the browser tests: a fresh SQLite database,
// migrations applied, then uvicorn. Every setting is passed explicitly so the
// developer's own .env (and its database) is never used.
import { spawn, spawnSync } from 'node:child_process'
import { existsSync, mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { randomBytes } from 'node:crypto'

const backend = resolve(import.meta.dirname, '..', '..', 'welbody-back')
const venv = process.platform === 'win32' ? join(backend, '.venv', 'Scripts', 'python.exe') : join(backend, '.venv', 'bin', 'python')
const python = process.env.E2E_PYTHON || (existsSync(venv) ? venv : 'python')
const port = process.env.E2E_API_PORT || '8011'
const db = join(mkdtempSync(join(tmpdir(), 'welbody-e2e-')), 'e2e.db').replaceAll('\\', '/')

const env = {
  ...process.env,
  DATABASE_URL: `sqlite:///${db}`,
  ENVIRONMENT: 'test',
  JWT_SECRET_KEY: randomBytes(48).toString('base64url'),
  FIELD_ENCRYPTION_KEYS: randomBytes(32).toString('base64url') + '=',
  ALLOWED_ORIGINS: 'http://localhost:5183',
  ADMIN_MFA_REQUIRED: 'false',
  HOSPITAL_APPROVAL_REQUIRED: 'false',
  EMAIL_VERIFICATION_REQUIRED: 'false',
  BREVO_API_KEY: '',
  EMAIL_FROM: '',
  LOGIN_ATTEMPTS_PER_IP: '100000',
  SIGNUPS_PER_IP_PER_HOUR: '100000',
  ALERT_WEBHOOK_URL: '',
  AUDIT_WEBHOOK_URL: '',
  // No real outside services (the .env may hold real keys).
  SMS_PROVIDER: 'log',
  CLOUDINARY_URL: '',
  VAPID_PUBLIC_KEY: '',
  VAPID_PRIVATE_KEY: '',
  AFRICASTALKING_USERNAME: '',
  AFRICASTALKING_API_KEY: '',
  TWILIO_ACCOUNT_SID: '',
  TWILIO_AUTH_TOKEN: '',
  PUBLIC_APP_URL: '',
  LOG_LEVEL: 'WARNING',
}

const migrate = spawnSync(python, ['-m', 'alembic', 'upgrade', 'head'], { cwd: backend, env, stdio: 'inherit' })
if (migrate.status !== 0) process.exit(migrate.status ?? 1)
// The Super Admin of super-admin.spec.js: made with the script, as on a real server.
const root = spawnSync(python, ['-m', 'scripts.create_super_admin', 'e2e_root'],
  { cwd: backend, env: { ...env, SUPER_ADMIN_PASSWORD: 'river-lantern-meadow-42' }, stdio: 'inherit' })
if (root.status !== 0) process.exit(root.status ?? 1)

const server = spawn(python, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', port],
  { cwd: backend, env, stdio: 'inherit' })
const stop = () => server.kill()
process.on('SIGINT', stop)
process.on('SIGTERM', stop)
server.on('exit', (code) => process.exit(code ?? 0))
