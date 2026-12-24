"""Load test: many staff using Welbody at once.

Each virtual user signs in as one of the given accounts, then repeats what that role does
all day (open the work list, open a patient, check the bell), with a pause between clicks.
At the end it prints, per page, how many requests were made, how many failed, and how long
they took (median, 95th and 99th percentile).

Never run this against the live hospital: use a staging copy with test accounts.

    python -m scripts.load_test --base http://127.0.0.1:8001 --accounts accounts.csv \
        --users 200 --minutes 10

accounts.csv has a header row: username,password,role
(role: doctor, nurse, triage, lab, pharmacy, admin). Accounts are shared by the virtual
users, so 10-20 accounts are enough for 200 users. Admin accounts need two-step sign-in
and are skipped unless they have it turned off on staging.

Sign-in is rate-limited per IP address (LOGIN_ATTEMPTS_PER_IP, default 20 per 15 minutes).
The script signs each account in once and shares the token; with more accounts than that,
raise LOGIN_ATTEMPTS_PER_IP on the staging server for the run.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import random
import statistics
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field

import httpx

# What each role opens, with how often (weight). "{pid}" is a patient id from the list.
JOURNEYS: dict[str, list[tuple[str, int]]] = {
    "doctor": [("/doctor/patients", 5), ("/doctor/patients/{pid}", 4),
               ("/doctor/patients/{pid}/consultations", 2), ("/doctor/patients/{pid}/lab-results", 2),
               ("/doctor/patients/{pid}/prescriptions", 2), ("/doctor/lab-results", 1),
               ("/notifications", 3)],
    "triage": [("/triage/patients", 6), ("/triage/patients/{pid}", 3), ("/notifications", 2)],
    "nurse": [("/nursing/my-assignments", 6), ("/notifications", 3), ("/tasks", 2)],
    "lab": [("/lab-technician/requests/pending", 6), ("/lab-technician/requests/in-progress", 3),
            ("/lab-technician/completed", 2), ("/notifications", 2)],
    "pharmacy": [("/pharmacy/prescriptions", 6), ("/pharmacy/summary", 2), ("/pharmacy/drugs", 2),
                 ("/notifications", 2)],
    "admin": [("/admin/users", 3), ("/notifications", 2), ("/auth/me", 1)],
}
# Where to find patient ids for "{pid}".
PATIENT_LIST = {"doctor": "/doctor/patients", "triage": "/triage/patients"}


@dataclass
class Account:
    username: str
    password: str
    role: str
    token: str = ""
    patient_ids: list[str] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


@dataclass
class Stats:
    times: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    errors: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    codes: dict[int, int] = field(default_factory=lambda: defaultdict(int))

    def add(self, name: str, seconds: float, code: int) -> None:
        self.times[name].append(seconds)
        self.codes[code] += 1
        if code >= 400:
            self.errors[name] += 1


def _ids(body) -> list[str]:
    if isinstance(body, dict):
        rows = body.get("items") or body.get("patients") or []
    else:
        rows = body
    out = []
    for r in rows or []:
        if isinstance(r, dict):
            pid = r.get("patient_id") or r.get("id")
            if pid:
                out.append(str(pid))
    return out


async def sign_in(client: httpx.AsyncClient, acc: Account) -> bool:
    async with acc.lock:
        if acc.token:
            return True
        r = await client.post("/auth/login", json={"username": acc.username, "password": acc.password})
        if r.status_code != 200:
            print(f"  sign-in failed for {acc.username}: {r.status_code} {r.text[:120]}", file=sys.stderr)
            return False
        acc.token = r.json()["access_token"]
        listing = PATIENT_LIST.get(acc.role)
        if listing:
            lr = await client.get(listing, headers={"Authorization": f"Bearer {acc.token}"})
            if lr.status_code == 200:
                acc.patient_ids = _ids(lr.json())
        return True


async def virtual_user(client: httpx.AsyncClient, acc: Account, stats: Stats, stop_at: float,
                       think: tuple[float, float]) -> None:
    pages = JOURNEYS.get(acc.role, JOURNEYS["admin"])
    if not acc.patient_ids:                                   # no patients: only the lists
        pages = [p for p in pages if "{pid}" not in p[0]]
    paths, weights = zip(*pages)
    await asyncio.sleep(random.uniform(0, think[1]))          # spread the start
    while time.monotonic() < stop_at:
        if not acc.token and not await sign_in(client, acc):
            return
        path = random.choices(paths, weights)[0]
        url = path.replace("{pid}", random.choice(acc.patient_ids)) if "{pid}" in path else path
        t0 = time.perf_counter()
        try:
            r = await client.get(url, headers={"Authorization": f"Bearer {acc.token}"})
            code = r.status_code
        except httpx.HTTPError:
            code = 599
        stats.add(path, time.perf_counter() - t0, code)
        if code == 401:                                       # token expired: sign in again
            acc.token = ""
        await asyncio.sleep(random.uniform(*think))


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


def report(stats: Stats, seconds: float) -> int:
    total = sum(len(v) for v in stats.times.values())
    errors = sum(stats.errors.values())
    print(f"\n{'Page':<45}{'Requests':>9}{'Errors':>8}{'Median':>9}{'p95':>9}{'p99':>9}")
    print("-" * 89)
    for name in sorted(stats.times, key=lambda n: -len(stats.times[n])):
        t = stats.times[name]
        print(f"{name:<45}{len(t):>9}{stats.errors[name]:>8}"
              f"{statistics.median(t) * 1000:>7.0f}ms{pct(t, 95) * 1000:>7.0f}ms{pct(t, 99) * 1000:>7.0f}ms")
    every = [x for v in stats.times.values() for x in v]
    print("-" * 89)
    print(f"{'All':<45}{total:>9}{errors:>8}{statistics.median(every) * 1000 if every else 0:>7.0f}ms"
          f"{pct(every, 95) * 1000:>7.0f}ms{pct(every, 99) * 1000:>7.0f}ms")
    print(f"\n{total / seconds:.1f} requests a second. Status codes: {dict(sorted(stats.codes.items()))}")
    rate = errors / total if total else 1
    p95 = pct(every, 95)
    ok = rate < 0.01 and p95 < 1.0
    print(f"Error rate {rate:.2%} (target < 1%), p95 {p95 * 1000:.0f} ms (target < 1000 ms): "
          f"{'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True, help="API address, e.g. https://staging-api.example.org")
    ap.add_argument("--accounts", required=True, help="CSV: username,password,role")
    ap.add_argument("--users", type=int, default=200, help="virtual users at once (default 200)")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--think", default="3,10", help="pause between clicks, seconds: min,max (default 3,10)")
    args = ap.parse_args()

    with open(args.accounts, newline="", encoding="utf-8-sig") as f:
        accounts = [Account(r["username"].strip(), r["password"], r["role"].strip().lower())
                    for r in csv.DictReader(f)]
    if not accounts:
        print("No accounts in the file.", file=sys.stderr)
        return 2
    think = tuple(float(x) for x in args.think.split(","))
    limits = httpx.Limits(max_connections=args.users, max_keepalive_connections=args.users)
    async with httpx.AsyncClient(base_url=args.base.rstrip("/"), timeout=30, limits=limits) as client:
        print(f"Signing in {len(accounts)} accounts ...")
        for acc in accounts:
            await sign_in(client, acc)
        live = [a for a in accounts if a.token]
        if not live:
            print("No account could sign in.", file=sys.stderr)
            return 2
        print(f"Running {args.users} users for {args.minutes:g} minutes on {len(live)} accounts ...")
        stats = Stats()
        start = time.monotonic()
        stop_at = start + args.minutes * 60
        await asyncio.gather(*(virtual_user(client, live[i % len(live)], stats, stop_at, think)
                               for i in range(args.users)))
        return report(stats, time.monotonic() - start)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
