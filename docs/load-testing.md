# Load testing

**Who this is for:** whoever deploys Welbody and must show it copes with a full hospital.

**Target:** 200 staff signed in at once, error rate under 1 %, 95 % of pages answered in under 1 second.

## The script

`welbody-back/scripts/load_test.py` simulates staff. Each virtual user:

- signs in with a test account;
- repeats what their role does all day, with a pause between clicks:
  - doctor: patient list, a patient, consultations, results, prescriptions;
  - triage: queue, a patient;
  - nurse: assignments, tasks;
  - lab: pending and in-progress requests;
  - pharmacy: prescriptions, stock;
  - all roles: the bell.

```bash
cd welbody-back
python -m scripts.load_test --base https://<staging-api> --accounts accounts.csv \
    --users 200 --minutes 10            # pause between clicks: 3-10 s (default)
```

`accounts.csv` has the columns `username,password,role` (role is one of doctor, nurse, triage, lab, pharmacy, admin). 10–20 test accounts are enough, because virtual users share them. On staging:

- set `ADMIN_MFA_REQUIRED=false`, or leave admins out of the file;
- set `LOGIN_ATTEMPTS_PER_IP` above the number of accounts.

**Never run it against the live hospital.** Use a staging copy filled with realistic test data, for example several thousand test patients, so the lists are full size.

The script prints, for each page, the number of requests, the errors, and the median, p95 and p99 times, followed by PASS or FAIL. It exits with code 1 on FAIL, so it can run in a pipeline.

## Results so far (24 Dec 2026, one laptop, local PostgreSQL, empty hospital)

| Run | Requests/s | Errors | Median | p95 | Result |
|---|---|---|---|---|---|
| 200 users, 3–10 s pauses (normal use) | 27 | 0 % | 33 ms | 148 ms | PASS |
| 200 users, 1–4 s pauses (≈ 3× normal), **before fix** | 13 | 35 % | — | 31 s | FAIL |
| Same, after fix, 1 process | 54 | 0 % | 558 ms | 2.9 s | slow, no errors |

**Fix found by this test:**

- **What happened:** under a burst, every request held a database connection while waiting for a second one to write its audit record. Nothing could free up, and pages hung for 30 seconds.
- **The fix:** audit and alert writes now use their own small pool (`DB_AUDIT_POOL_SIZE`). The pool sizes can now be set (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`).

The heavy run on one laptop is limited by that laptop's CPU, because the test, the server and the database all share it. It must be repeated on the real server set-up before the pilot.

**SQLite is only for development and tests.** It fails under this load because it allows one writer at a time.

## Before go-live

1. Run the 10-minute, 200-user test from a separate machine against staging, on the same kind of server and database plan as production.
2. Run several API processes: `uvicorn app.main:app --workers 2` (or 4), behind the reverse proxy with `--proxy-headers`.
3. **Count the database connections.** Each process can open `DB_POOL_SIZE + DB_MAX_OVERFLOW + DB_AUDIT_POOL_SIZE` connections (default 10 + 10 + 3 = 23). Multiply by the number of processes. The total must stay under the database limit.
   - Supabase's session pooler (port 5432) allows only the "pool size" in Database settings.
   - For more processes, use the transaction pooler (port 6543). It is safe for Welbody, because the hospital is set per transaction.
4. **Shift change.** If all staff connect through one hospital router, they share one internet address. Raise `LOGIN_ATTEMPTS_PER_IP` (default 20 per 15 minutes) to cover a shift signing in at 8 am, for example 300. Per-account lockout still protects each account.
5. Repeat the test after each large change, and once with a full year of test data.
