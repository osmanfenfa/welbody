# Deploying Welbody: backend on Render, frontend on Netlify, database on Supabase

**Who this is for:** whoever puts Welbody online. You need admin access to the GitHub repository, the Supabase project, a Render account and a Netlify account. Allow about an hour the first time.

The order matters: **database → backend → frontend → connect them**.

---

## 0. Before you start

1. **All work is pushed to GitHub** (`git push`). Render and Netlify build from the repository, not from your computer.
2. **Prepare these values** and keep them in a password manager. Do not put them in the repository.

   | Value | How to get it |
   |---|---|
   | `JWT_SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Use a new value for production. |
   | `FIELD_ENCRYPTION_KEYS` | **Use the same key the database's records were written with.** If your local `.env` already points at Supabase, copy that key. A different key makes encrypted fields unreadable. Only for a brand-new, empty database, make a new key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
   | `welbody_app` password | The restricted database role the API connects as (step 1.2). |
   | `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` | Optional (phone alerts while the app is closed): `python -m scripts.generate_vapid_keys` in `welbody-back`. |
   | `CLOUDINARY_URL` | Optional (training videos, audio, pictures): Cloudinary dashboard → *API Environment variable*. |
   | Africa's Talking or Twilio keys | Optional (SMS). |

---

## 1. Database (Supabase)

### 1.1 Bring the schema up to date (from your computer)

Migrations run as the **owner** (`postgres`), never as the app role. In PowerShell, in `welbody-back`:

```powershell
$pw = Read-Host "Supabase postgres password"
$enc = [uri]::EscapeDataString($pw)
$env:DATABASE_URL = "postgresql://postgres.eqshvwxnadyphupynavq:$enc@aws-1-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require"
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m alembic current      # must end with (head)
Remove-Item Env:DATABASE_URL
```

Port 5432 on the pooler is *session mode*, which is the right mode for migrations.

### 1.2 The restricted role the API uses

Row-level security keeps hospitals apart inside the database. It **only works if the API does not connect as `postgres`**, and with `ENVIRONMENT=production` the API refuses to start as a role that bypasses it.

Check whether the role exists. In Supabase → SQL editor, run:

```sql
select rolname, rolbypassrls from pg_roles where rolname = 'welbody_app';
```

If no row comes back, create the role (SQL editor, as one script; replace the password):

```sql
CREATE ROLE welbody_app LOGIN PASSWORD 'a-long-random-password' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE postgres TO welbody_app;
GRANT USAGE ON SCHEMA public TO welbody_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO welbody_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO welbody_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO welbody_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO welbody_app;
```

If the role already exists and you don't know its password: `ALTER ROLE welbody_app PASSWORD 'new-long-password';`

### 1.3 The API's connection string

Use the **pooler** (Render cannot reach Supabase's direct address, which is IPv6 only). On the pooler, the user name carries the project reference:

```
postgresql://welbody_app.eqshvwxnadyphupynavq:<url-encoded password>@aws-1-eu-west-1.pooler.supabase.com:6543/postgres?sslmode=require
```

Port 6543 is *transaction mode*, which suits many short API requests. Welbody sets the hospital per transaction, so it works with it. If the password has symbols, URL-encode it (`[uri]::EscapeDataString("...")` in PowerShell).

Also check in Supabase: **Database → Backups** are on, and you have rotated the `postgres` password that was shared in chat earlier.

---

## 2. Backend on Render

1. Render dashboard → **New → Web Service** → connect GitHub → choose the repository.
2. Settings:

   | Setting | Value |
   |---|---|
   | Name | `welbody-api` (this gives `https://welbody-api.onrender.com`) |
   | Region | **Frankfurt** (closest to the Supabase project in Ireland, and to Sierra Leone) |
   | Branch | `main` |
   | Root Directory | `welbody-back` |
   | Runtime | Python 3 |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"` |
   | Health Check Path | `/health` (under *Advanced*) |
   | Instance type | **Starter or higher** for real use. The free tier sleeps after 15 minutes idle, and the first request then takes about a minute, which is too slow for a ward. |

   `--proxy-headers` makes the API see each user's real IP address. Without it every user appears to come from Render's proxy, so one person's wrong passwords would trip the sign-in limit for everyone.

3. **Environment variables** (the *Environment* tab). Use *Add from .env* if you like, but check every value:

   | Key | Value |
   |---|---|
   | `PYTHON_VERSION` | `3.12.8` (the version CI tests on) |
   | `ENVIRONMENT` | `production` |
   | `DATABASE_URL` | the `welbody_app` pooler URL from 1.3 |
   | `JWT_SECRET_KEY` | from step 0 |
   | `FIELD_ENCRYPTION_KEYS` | from step 0 (the existing key) |
   | `ALLOWED_ORIGINS` | your Netlify address, e.g. `https://welbody.netlify.app`. Put a placeholder now and fix it in step 4. |
   | `PUBLIC_APP_URL` | the same Netlify address (certificate QR codes link to it) |
   | `COOKIE_SAMESITE` | `none` while the frontend and API are on different sites (`netlify.app` and `onrender.com`). See section 5. |
   | `BREVO_API_KEY`, `EMAIL_FROM` | **needed for sign-up**: a new hospital admin must enter a code sent to their email before the account is created. See *Sign-up emails* below. |
   | `HOSPITAL_APPROVAL_REQUIRED` | leave it out (it is on): a new hospital waits until the Super Admin approves it. `false` lets new hospitals start at once. |
   | `DOCTOR_ACCESS_SCOPE` | `care_team` (or `hospital`) |
   | `SUPPORT_WHATSAPP`, `SUPPORT_EMAIL` | shown on the Help page |
   | `CLOUDINARY_URL` | optional |
   | `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | optional; subject like `mailto:support@yourdomain` |
   | `SMS_PROVIDER` + `AFRICASTALKING_USERNAME`, `AFRICASTALKING_API_KEY`, `SMS_SENDER_ID` | optional; `SMS_PROVIDER=africastalking`. Leave `SMS_PROVIDER` unset to keep SMS off. |
   | `ALERT_WEBHOOK_URL`, `AUDIT_WEBHOOK_URL` | optional |

   **Do not set** `ADMIN_MFA_REQUIRED=false`, `EMAIL_VERIFICATION_REQUIRED=false`, `LOGIN_ATTEMPTS_PER_IP` or `SIGNUPS_PER_IP_PER_HOUR`: those are test settings and their defaults are the safe ones.

   **Sign-up emails.** Welbody sends them through Brevo's web API, because Render's free services block the usual email (SMTP) ports.
   - Create an account at brevo.com. Under *Senders, domains*, add the address emails come from and confirm it with the code Brevo sends. That address is `EMAIL_FROM`.
   - Create an API key (an *API* key, not an SMTP key). That is `BREVO_API_KEY`.
   - Under *Settings → Security → Authorized IPs*, switch off blocking of unknown addresses for API keys: Render's address can change.
   - A Gmail address works, but Brevo replaces it with one of its own, so emails can land in spam. For real use, send from your own domain and authenticate it in Brevo.
   - Without these two settings existing users sign in as usual, but nobody new can sign up.

4. **Create Web Service.** Watch the log. A good start ends with `Application startup complete`. Then open `https://welbody-api.onrender.com/health`, which should answer `{"status": "ok"}`.

   If it refuses to start, the log says why:
   - *weak JWT secret*: make it longer.
   - *database is not at the latest migration*: redo 1.1.
   - *role bypasses row-level security*: `DATABASE_URL` is using `postgres` instead of `welbody_app`.

---

## 3. Frontend on Netlify

The repository has `welbody-front/netlify.toml` (build command, Node 22, and the rule that serves the app for every page address).

1. Netlify → **Add new site → Import an existing project** → GitHub → the repository.
2. Settings:

   | Setting | Value |
   |---|---|
   | Branch | `main` |
   | **Base directory** | `welbody-front` |
   | Build command / Publish directory | leave empty (they come from `netlify.toml`: `npm ci && npm run build`, `dist`) |

3. **Environment variables** (*Site configuration → Environment variables*), before the first deploy:

   | Key | Value |
   |---|---|
   | `VITE_API_URL` | `https://welbody-api.onrender.com`, with no slash at the end |

   This value is built into the app (and into its security policy), so **after changing it, redeploy** (*Deploys → Trigger deploy → Clear cache and deploy*).

4. Deploy. Note the address, e.g. `https://welbody.netlify.app`. You can rename it under *Site configuration → Site details → Change site name*.

---

## 4. Connect the two

1. On Render, set `ALLOWED_ORIGINS` and `PUBLIC_APP_URL` to the exact Netlify address (`https://…`, no slash at the end). Save; Render redeploys.
2. Open the Netlify address and sign in.

### Create the Super Admin (once)

The Super Admin runs Welbody itself: sees every hospital, approves or rejects sign-ups, suspends, deactivates and reactivates, corrects details, and switches features on or off. They cannot open patient data; the database refuses it.

There is no web page that creates one. On a computer whose `welbody-back/.env` points at the live database, in PowerShell:

```powershell
cd welbody-back
.venv\Scripts\python.exe -m scripts.create_super_admin your-username
```

It asks for a password (nothing shows while you type). Then sign in on the normal sign-in page: two-step sign-in is set up there and is always required. Save the recovery codes.

Do this straight after deploying: until a Super Admin exists, nobody can approve new hospitals. Hospitals that already existed are not affected. Create one account per person, so the history shows who did what.

### Check that it works
- [ ] The sign-in page loads; signing in reaches the dashboard.
- [ ] **Refresh the browser on an inner page** (e.g. `/training`). It stays signed in and on that page. This tests the refresh cookie and the page fallback.
- [ ] Browser developer tools → Console: no CORS or Content-Security-Policy errors.
- [ ] Help page shows your WhatsApp and email.
- [ ] Training: open a course; a video plays (if Cloudinary is set). After completing a course, the certificate's "check it online" link opens `/verify/…` on Netlify and shows Valid.
- [ ] On a phone: *Add to Home Screen* installs the app; turning on notifications works (if VAPID is set).
- [ ] The admin has turned on two-step sign-in.

---

## 5. Sign-in cookie: use your own domain for real use

The 15-minute sign-in is renewed with a cookie that the API sets. With the frontend on `netlify.app` and the API on `onrender.com`, the browser treats that cookie as **third-party**. That is why `COOKIE_SAMESITE=none` is needed. Safari (all iPhones) and browsers with third-party cookies blocked may still drop it. Staff would then be signed out on every refresh or after 15 minutes.

The fix is to put both under one domain you own, e.g. `welbody.example.sl`:

1. Netlify → *Domain management* → add `app.example.sl`.
2. Render → *Settings → Custom Domains* → add `api.example.sl`. Add the DNS records both show you; HTTPS certificates are automatic.
3. Then update:
   - Netlify: `VITE_API_URL=https://api.example.sl`, and redeploy.
   - Render: `ALLOWED_ORIGINS=https://app.example.sl`, `PUBLIC_APP_URL=https://app.example.sl`, and **remove** `COOKIE_SAMESITE` (the default `lax` is safer once both share a domain).

Certificates already issued keep the QR address they were printed with, so set the final domain before issuing many.

---

## 6. Releasing an update later

1. `git push` to `main`.
2. If the update has a **new migration** (a new file in `welbody-back/migrations/versions/`), run step 1.1 **first**. The new backend refuses to start until the database is up to date, and the old backend keeps working on the new schema in the meantime.
3. Render and Netlify rebuild automatically on push (turn off *Auto-Deploy* on Render if you want to control the timing, then use *Manual Deploy*).
4. Phones pick up the new app version the next time it is opened; the service worker replaces the old copy.

---

## 7. Problems and what they mean

| What you see | Cause and fix |
|---|---|
| Netlify page 404 after refresh | `netlify.toml` not read: check *Base directory* is `welbody-front`. |
| "Network Error" or CORS error at sign-in | `ALLOWED_ORIGINS` on Render does not exactly match the Netlify address (https, no slash), or `VITE_API_URL` is wrong. Fix it and redeploy. |
| Console: "Refused to connect … Content Security Policy" | `VITE_API_URL` changed without a rebuild. *Clear cache and deploy*. |
| Signed out on every refresh, or after 15 minutes | Third-party cookie blocked: section 5. Check `COOKIE_SAMESITE=none` meanwhile. |
| First request takes a minute | Render free tier woke up from sleep. Use Starter. |
| Everyone locked out of sign-in after a few wrong passwords | Start command is missing `--proxy-headers --forwarded-allow-ips="*"`. |
| Encrypted fields show errors | Wrong `FIELD_ENCRYPTION_KEYS`: put back the key the data was written with. |
| Videos or pictures won't upload | `CLOUDINARY_URL` not set on Render. |
| `too many connections`, or `EMAXCONNSESSION max clients reached in session mode` | `DATABASE_URL` uses port 5432 (session mode, 15 connections). Use port 6543, or lower `DB_POOL_SIZE` (e.g. 5). |
| `SSL SYSCALL error: EOF detected` or `SSL connection has been closed unexpectedly` | The connection to Supabase dropped mid-query. On Render (Frankfurt) this is rare; it is common when running the API on a slow home or mobile connection. Retry; check Supabase status. |
