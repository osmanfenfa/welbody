# Security testing

**Who this is for:**

- the Welbody team, to show what is already tested on every change;
- an external penetration tester, as the scope of the test.

## What is tested automatically (every push, GitHub Actions)

| Area | How |
|---|---|
| **Hospitals kept apart** | `test_tenancy.py`: API cannot reach another hospital's patients, users, stock or alerts. `test_rls.py`, on PostgreSQL as the restricted `welbody_app` role, checks that:<ul><li>a query with no filter returns only the current hospital's rows;</li><li>a connection with no hospital set sees nothing;</li><li>rows cannot be written into another hospital;</li><li>the setting does not leak between pooled connections;</li><li>every new table has a policy.</li></ul> |
| **Permissions** | `test_permissions.py`: every role's permissions match the design; every permission is used by an endpoint; doctors open only their own patients; emergency access is audited and alerted. |
| **Sign-in** | `test_auth.py`, `test_security.py`:<ul><li>password strength rules;</li><li>account lockout;</li><li>per-IP limits on sign-in and signup;</li><li>two-step sign-in for admins (RFC 6238 test vector), with recovery codes;</li><li>ID-card sign-in asks for the password on a new device;</li><li>idle sessions cannot be renewed.</li></ul> |
| **Data protection** | Diagnoses and results are encrypted in the database (checked on the raw row). The audit log cannot be changed or deleted, even by the owner role. A bulk export raises an alert. |
| **Web** | Security headers (CSP, frame denial, nosniff, HSTS in production); errors never show stack traces. |
| **Uploads** | Training files are checked by content, not by name (PDF, PPT, PPTX). Cloudinary uploads are accepted only with a valid Cloudinary signature. Links must be https. Course progress, quiz attempts and completion are checked on the server (a locked part or quiz is refused with 423); quiz answers are never sent to the browser before an attempt is submitted. `/training/verify/{code}` is public by design and shows only what the certificate prints. |
| **Dependencies** | `pip-audit` and `npm audit` fail the build on known vulnerabilities. CodeQL scans the code. |
| **Load** | `scripts/load_test.py`, see `load-testing.md`. |

## Scope for the external penetration test

Hire an independent tester before the pilot, and again each year. Give them a **staging** system, not live data. Set up:

- two test hospitals (A and B), each with one account per role: admin (with two-step sign-in), doctor, attending doctor, nurse, triage, lab, pharmacy, operations;
- some test patients in each.

**In scope:** the web app, the installed app (PWA), and the API, including the `/docs` description when enabled on staging.

**Please try especially to:**

1. **Cross-hospital access:** from hospital A's accounts, read or change anything of hospital B. Use ids, the FHIR endpoints, exports, file downloads (documents, training files, credential PDFs, photos) and search.
2. **Privilege escalation:**
   - a nurse or triage account doing doctor or admin actions;
   - an attending doctor assigning staff or tasks;
   - staff reaching another person's licence PDF.
3. **Patient privacy:** a doctor opening a patient who is not theirs without leaving an emergency-access record.
4. **Authentication:**
   - token theft or replay;
   - refresh-cookie misuse;
   - bypassing two-step sign-in or lockout;
   - ID-card QR replay on a new device;
   - password-reset paths.
5. **Injection:** SQL, stored XSS (patient names, notes, course titles, import files), CSV/Excel formula injection in exports and imports, PDF report content.
6. **Uploads:** disguised files, oversized files, forged Cloudinary results.
7. **Business logic:**
   - dispensing twice;
   - changing a result after it is verified;
   - Free Health Care claims;
   - prescribing past an allergy warning without a reason.
8. **Denial of service on sign-in:** rate limits and lockout. Use low volume only; this is not a stress test.

**Out of scope:** Supabase, Cloudinary, SMS and push providers' own infrastructure; social engineering of hospital staff; physical attacks.

**Report:** each finding with severity (CVSS), steps to reproduce and a suggested fix. Retest after the fixes.

## Known limits to tell the tester

- Sign-in limits are per IP address and kept in memory per process. With several processes, each counts separately.
- Notifications and reminders are raised while someone has the app open (the bell), not by a background job.
- Staff and patient photos and course documents are stored in the database. Training videos and pictures are stored in Cloudinary under a per-hospital folder, with public delivery URLs: they must never contain patient information.
