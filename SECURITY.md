# Welbody security and operations

This file is for whoever runs Welbody in production: what the app protects by itself, and
what you must set up around it.

## 1. Secrets

| Setting | What it is | Rule |
|---|---|---|
| `JWT_SECRET_KEY` | Signs sign-in tokens | Random, 48+ characters. Changing it signs everyone out. |
| `FIELD_ENCRYPTION_KEYS` | Encrypts clinical notes, diagnoses, lab results, allergies and vitals in the database | **Back it up outside the server.** Without it the encrypted data cannot be read. |
| `DATABASE_URL` | The app's database login (`welbody_app`, restricted role) | Never the owner (`postgres`) login. |
| Owner database password | Used only to run migrations | Not stored in the app's environment. |

- Keep these in the host's secret store (Render/Railway/Fly secrets, GitHub Actions secrets, Azure Key Vault and similar), not in files on the server or in chat.
- **Rotate the Supabase owner password now** if it was ever pasted anywhere (Supabase → Project Settings → Database → Reset database password). Then update the migration command you use. The app itself does not use that password.

### Rotating the field encryption key

1. Generate a new key:
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
2. Put it **first**, keeping the old one after a comma: `FIELD_ENCRYPTION_KEYS=new,old`. Restart. New writes use the new key, and old rows still read.
3. Keep the old key in the list until every row has been rewritten. Never delete a key that might still be in use.

## 2. Database: backups and point-in-time recovery

- Turn on **Point-in-Time Recovery** in Supabase (Project Settings → Add-ons → PITR). Daily backups alone can lose up to a day of patient records.
- **Test a restore once**, then once a quarter: restore into a new project, point a staging copy of the API at it (with the same `FIELD_ENCRYPTION_KEYS`), sign in and open a patient record. Write down how long it took.
- Run migrations with the owner login, and only after a backup:

```powershell
cd welbody-back
$env:DATABASE_URL = "postgresql://postgres.<ref>:<owner-password>@<pooler-host>:5432/postgres"
alembic upgrade head
Remove-Item Env:DATABASE_URL
```

Migration `0006` encrypts existing clinical text. It uses `FIELD_ENCRYPTION_KEYS` from `.env`, which **must be the same key the API uses**.

## 3. Sign-in protection (built in)

- **Admins must use two-step sign-in (TOTP).** They set it up at their next sign-in with any authenticator app (Google Authenticator, Microsoft Authenticator, 1Password), and get 10 one-time recovery codes.
  - If an admin loses their phone and their codes, run on the server: `python -m scripts.reset_mfa <username>`.
  - `ADMIN_MFA_REQUIRED=false` turns this off. Not recommended.
- Per-account lockout after repeated wrong passwords, plus a per-IP limit on the password, ID-card and signup routes (`LOGIN_ATTEMPTS_PER_IP`, `SIGNUPS_PER_IP_PER_HOUR`).
- Passwords: at least 10 characters. Common passwords, keyboard runs and the person's own name are refused.
- Sessions end after 15 minutes without activity (`IDLE_TIMEOUT_MINUTES`).

**The per-IP counters are kept in the API process's memory.** With more than one worker or server, each one counts separately, so also rate-limit `/auth/*` and `/admin/login` at the proxy or CDN (Cloudflare rate-limiting rule, nginx `limit_req`).

Behind a proxy, start uvicorn with `--proxy-headers --forwarded-allow-ips="<proxy ip>"`. Otherwise every request seems to come from the proxy and shares one limit.

## 4. Patient privacy (built in)

- **Each hospital sees only its own data.** This is enforced by PostgreSQL row-level security as well as by the API.
- **Doctors see their care team's patients only:** patients they have seen, ordered for, prescribed for or been assigned to, plus new patients still waiting for a doctor. Set `DOCTOR_ACCESS_SCOPE=hospital` to let every doctor see every patient in the hospital.
- **Emergency access (break-glass):** a doctor can open any patient's record by typing a reason. This lasts `BREAK_GLASS_HOURS`, is recorded, and raises an alert. Review these under Admin → Security → Emergency access.
- Every opening of a patient record is recorded. See "Who opened a record" in Admin → Security.
- **The audit log is append-only.** The database refuses UPDATE, DELETE and TRUNCATE on `audit_logs` for the app's login (a trigger also blocks them).

## 5. Off-site audit copy and alerts

Each audit event and each security alert is also written as one JSON line to the API's standard output:
- loggers `welbody.audit` and `welbody.alert`
- the field `"kind"` is `"audit"` or `"alert"`

To keep a copy someone with database access cannot erase, set up at least one of these:

1. **Log drain:** send the host's stdout to Better Stack, Datadog, Grafana Loki or similar, with a retention lock if available.
2. **Webhooks:** set `AUDIT_WEBHOOK_URL` and/or `ALERT_WEBHOOK_URL`. The API POSTs each event as JSON. Point the alert webhook at Slack, Teams or an on-call tool.

Alerts are raised for:
- a spike of failed sign-ins (`ALERT_FAILED_LOGINS` in 15 minutes)
- server errors (`ALERT_SERVER_ERRORS` in 5 minutes)
- bulk exports (`ALERT_EXPORTS_PER_HOUR`)
- emergency access
- use of an MFA recovery code
- per-IP limits being hit

They are also shown in Admin → Security.

## 6. Browser and hosting

The API sends strict security headers itself, and HSTS when `ENVIRONMENT=production` or `COOKIE_SECURE=true`. Production must run over HTTPS with `COOKIE_SECURE=true` (the default in production).

The production build of the web app includes a Content-Security-Policy. The headers below must come from the web host:
- Netlify and Cloudflare Pages read `welbody-front/public/_headers`.
- On nginx:

```nginx
add_header X-Frame-Options "DENY" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
add_header Content-Security-Policy "frame-ancestors 'none'" always;
add_header Permissions-Policy "camera=(self), microphone=(), geolocation=()" always;
location = /sw.js { add_header Cache-Control "no-cache"; }
location / { try_files $uri /index.html; }
```

If the API runs on a different domain, build with `VITE_API_URL=https://api.example.org`. The CSP then allows that origin.

## 7. Offline use

When the connection drops, triage registration and pharmacy dispensing are queued in the browser and sent when it returns. Each queued action carries an `Idempotency-Key`, so it is never applied twice.
- The queue is cleared on sign-out.
- Sign-out warns if anything is still unsent.
- The service worker caches only the app's own files, never patient data.

## 8. Checks on every push (CI)

- backend lint (ruff), `pip-audit`, migrations up/down on PostgreSQL, and the tests on SQLite and on PostgreSQL with row-level security
- frontend lint, `npm audit`, the build, and the browser test of a patient's whole journey
- CodeQL code scanning; Dependabot dependency updates

## 9. Reporting a vulnerability

Email the maintainers privately; do not open a public issue.
