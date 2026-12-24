# Support runbook (pilot)

**Who this is for:** the Welbody support team and on-call staff during the pilot.

## Channels

| Channel | For | Hours |
|---|---|---|
| **WhatsApp** [number] (`SUPPORT_WHATSAPP`) | Staff questions, problems, screenshots | [08:00–20:00 daily] |
| **Phone call** to the on-call number | Anything that stops patient care | 24 h during the pilot |
| **Email** [address] (`SUPPORT_EMAIL`) | Account requests from admins, non-urgent issues | Next working day |

Staff find these on the **Help** page in the app. Set `SUPPORT_WHATSAPP` (with country code, for example `+23276000000`) and `SUPPORT_EMAIL` on the server.

## Privacy rules for support

- **Never ask for or accept patient details on WhatsApp.** Ask for the hospital number or the request id shown on the error (`request_id`). A screenshot must not show patient names; ask staff to crop or cover them.
- Never ask for anyone's password or two-step code.
- Support staff do not have hospital accounts. To look at a problem, use the server logs and the request id.

## How urgent is it?

| Level | Examples | Answer | Fix or workaround |
|---|---|---|---|
| **P1: care stopped** | Nobody can sign in; the site is down; results or prescriptions cannot be saved hospital-wide | 15 min | 2 h (paper fallback meanwhile) |
| **P2: one area stopped** | Lab cannot enter results; pharmacy cannot dispense; one ward | 1 h | Same day |
| **P3: one person or annoyance** | Forgotten password; a page slow; a wrong label | Same day | Next release |
| **Data or privacy incident** | Someone saw another hospital's data; a lost phone that was signed in; a suspected breach | 15 min | See below |

## Common requests

- **Forgotten password:** the hospital admin resets it: Staff Users → edit the person → **New password**. This also unlocks the account and signs the person out on every device. Support cannot reset it.
- **Admin lost their two-step phone:** they use a recovery code. If none is left, the Welbody team runs `python -m scripts.reset_mfa <username>` on the server, **after** confirming the person's identity with the hospital's director by phone.
- **Account locked:** it unlocks itself after 15 minutes, or the admin sets a new password.
- **ID card not working on a new phone:** expected. The password is asked once on each new device.
- **No phone alerts:**
  1. Is the app installed and are notifications allowed in the phone's settings?
  2. Did the person sign in again since installing?
  3. Are the `VAPID_*` keys set on the server?
- **No SMS:** check `SMS_PROVIDER`, the provider's balance, and the `sms_messages` table (status and error column).
- **Training video won't play:** poor network. Ask them to turn on **Save data** on the course page, which plays the lower-quality copy.

## On-call during the pilot

- **One person on call each week**, with a phone that is charged and loud at night, and access to the server, the database (Supabase dashboard) and the logs.
- **Daily check (morning):**
  1. The site opens.
  2. Yesterday's server errors are reviewed.
  3. Security alerts are reviewed (Security page).
  4. The backup ran.
  5. The SMS balance is enough.
- **When a P1 comes in:**
  1. Answer, and tell the hospital to use the paper forms.
  2. Check the server status, the database status (Supabase status page), and recent deployments.
  3. If a deployment broke it, roll back to the previous version.
  4. Post an update to the hospital's admin every 30 minutes until fixed.
  5. Within 2 days, write a short incident note: what happened, how long, what will stop it happening again.
- **Data or privacy incident:**
  1. Contain it: for a lost device, the admin sets a new password for that person, which signs them out everywhere. Deactivate the account if it is misused. Rotate keys if needed.
  2. Keep the evidence: the audit log, the server logs.
  3. Tell the hospital's admin and the Welbody lead **at once**.
  4. The hospital, as controller, decides what to report, and to whom. The data-processing agreement asks us to inform them within 48 hours at the latest.

## Weekly during the pilot

- Review the questions asked. Turn repeated ones into a help article or a training course.
- Share a short report with the hospital: number of issues by level, time to answer, what was fixed.
