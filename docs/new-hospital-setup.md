# Setting up a new hospital

**Who this is for:** the hospital's administrator (or the Welbody team helping them) on the first day. Allow about half a day. Steps 1–6 must be done before patients are registered.

## 1. Create the hospital

1. Open Welbody and choose **Sign up**. Enter the hospital's name, the administrator's name, their email, a username and a strong password. Welbody emails a 6-digit code; enter it to create the account.
2. Wait for approval. The Welbody team (the Super Admin) checks every new hospital; until then sign-in says it is waiting. Then sign in with the username and password you chose.
3. Set up **two-step sign-in**: scan the QR code with an authenticator app (Google Authenticator, Microsoft Authenticator), then enter the code.
4. **Print the recovery codes** and keep them locked away. They are the only way back in if the phone is lost.
5. Go to **Departments → Hospital details** and add the address and phone. They appear on reports, ID cards and licence PDFs.

## 2. Departments and wards

1. **Departments:** add each one (OPD, Maternity, Paediatrics, Surgery, Laboratory, Pharmacy …).
2. **Wards and beds:** add each ward with its beds, so admissions can be placed.

## 3. Staff

**Many at once:** go to Staff Users → **Import from Excel**.

1. Download the template and fill one row per person:
   - full name and role (required);
   - phone, email, department, licence number and licence expiry (optional).
2. Choose **Check**. Welbody shows each row's problems (unknown role, username taken) without creating anything.
3. Fix the problems, then choose **Create**.
4. **Print the password slips straight away.** The temporary passwords are shown only once.
5. Hand each slip to its person. They choose their own password at first sign-in.

**One at a time:** Staff Users → Add Staff.

After that:

- **ID cards:** Staff ID Cards. Print and laminate one per person. Card sign-in still asks for the password the first time on each device.
- **Rota:** add the first weeks' shifts, so handover and on-call alerts reach the right people.
- **Licences:** each staff member's licence appears under Licences & training, with expiry reminders. Staff can download their record as a PDF.

## 4. Medicines and supplies

Go to Drug Inventory → **Bulk upload** (as the pharmacist).

1. Download the template and fill one row per product: name, generic name, form, strength, unit, stock, reorder level, expiry and batch.
2. Check first, then import.
3. Add the unit cost where known: it is used for Free Health Care claims.

The generic name matters: allergy and interaction warnings use it.

## 5. Laboratory tests

Go to **Lab Tests** and confirm the tests the lab offers, with their **normal ranges and units**. Results outside the range are flagged automatically. Results past the critical limit alert the doctor and send them an SMS.

Check the ranges against the hospital's own analysers: they can differ from the defaults.

## 6. Clinical rules sign-off

Before go-live, a senior doctor and a senior nurse of the hospital review and sign `docs/clinical-rules-review.md`. It covers triage scores, danger signs, vital-sign limits, free-care rules, lab critical limits and drug warnings.

## 7. Phones and alerts

1. Each staff member opens Welbody on their phone and chooses **Install** (Add to Home screen).
2. They then turn on **notifications**.
3. Alerts reach the phone even when the app is closed, once Web Push is configured on the server (`VAPID_*` keys).
4. SMS (critical results, appointment reminders) needs an SMS account: Africa's Talking or Twilio.

## 8. Training

1. Training courses → **New course**. Give the details, choose who takes it (all staff, roles or departments), the dates, and the rules for finishing it (parts in order, pass mark, practical sign-off, approval).
2. Build it in **modules**: add documents, videos, recordings, readings and links to each, and a short quiz if wanted. Add a final assessment if the course needs one. Then **Publish**.
3. Staff see the course under My training. Modules open in turn. When every rule is met they complete it (or it waits for your approval) and receive a numbered certificate with a QR code anyone can scan to check it.
4. Set `PUBLIC_APP_URL` on the server to the address staff open Welbody at, so the QR code points to the right place.

## 9. Existing paper or Excel records

- **Staff and medicines:** use the imports above.
- **Patients:** register active patients as they come. A patient is registered once and keeps their hospital number. Scanned old notes can be added to the patient's record under **Documents**.
- For a bulk patient migration from Excel, contact Welbody support. The file is checked with the hospital, then loaded by the team, with a count before and after. Do not paste patient lists into WhatsApp or email.

## 10. Go-live checklist

- [ ] Admin two-step sign-in on; recovery codes stored safely
- [ ] All staff accounts created; slips handed out; old staff disabled
- [ ] Departments, wards and beds
- [ ] Drug list imported, with generic names and free-care flags
- [ ] Lab ranges checked
- [ ] Clinical rules signed
- [ ] Privacy notice displayed at registration
- [ ] Paper fallback forms printed for power or network cuts
- [ ] Support number shared with all staff (Help page)
