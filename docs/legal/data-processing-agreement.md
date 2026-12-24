# Data processing agreement (DRAFT)

> **Draft for legal review.** A lawyer qualified in Sierra Leone must adapt this agreement. If data is stored or processed outside Sierra Leone, the lawyer must also check the rules on transfers. Text in [square brackets] must be filled in.

**Who this is for:** the hospital (the "**Controller**") and [Provider legal name] (the "**Processor**"). It is signed with the Terms of service.

---

## 1. Subject and duration

The Processor processes personal data for the Controller to provide Welbody. This agreement lasts as long as the Terms of service, and continues for as long as the Processor holds the Controller's data.

## 2. What is processed

| | |
|---|---|
| **People** | Patients and their next of kin; the Controller's staff. |
| **Data** | Identity and contact details; health information (visits, triage, diagnoses, tests, medicines, allergies, documents, photographs); Free Health Care eligibility; staff accounts, rotas, licences and training; audit logs. |
| **Special category** | Health data. |
| **Purpose** | Hosting, operating, supporting and backing up Welbody for the Controller. |

## 3. The Processor's duties

The Processor will:

1. process the data only on the Controller's documented instructions (these terms, and the Controller's use of the app);
2. make sure its staff and contractors are bound by confidentiality, and give access only to those who need it to run or support the service;
3. keep the security measures in Annex A, and improve them as risks change;
4. use another processor (a sub-processor) only as listed in Annex B. The Processor will give [30] days' notice of a new one, which the Controller may object to. The Processor stays responsible for its sub-processors;
5. help the Controller answer patients' requests (copies, corrections) and carry out risk assessments;
6. tell the Controller **without undue delay, and within [48] hours** of becoming aware of a breach affecting the Controller's data, with what is known and what is being done;
7. at the end of the contract, return the data (export) and delete it within [90] days, unless the law requires it to be kept;
8. provide the information needed to show it meets this agreement, and allow audits on reasonable notice. These may include an independent security test (penetration test) report.

## 4. The Controller's duties

The Controller:

- has a lawful basis for the data and gives patients the privacy notice;
- manages its users' access and reviews the audit log;
- sends instructions through its administrator.

## 5. Transfers

Data is stored in [country / region of the database provider]. [Describe the safeguards if this is outside Sierra Leone.]

---

## Annex A: security measures (as built in Welbody)

- **Separation between hospitals:** each hospital's data is isolated in the database itself (row-level security). One hospital cannot read another's records, even through a programming error.
- **Encryption:**
  - encrypted connections (HTTPS) to the app;
  - sensitive clinical fields and uploaded documents encrypted in the database, with keys that can be rotated.
- **Accounts:**
  - personal accounts with strong passwords;
  - lockout after repeated failed sign-ins;
  - two-step sign-in for administrators;
  - staff ID cards that need the password again on a new device;
  - automatic sign-out after 30 minutes without use.
- **Least privilege:**
  - permissions by role;
  - doctors open records of their own patients only;
  - emergency access needs a reason and alerts the administrator.
- **Audit:** an append-only log of who opened or changed patient records and data exports. A copy can be sent outside the system.
- **Monitoring:** alerts on unusual sign-in failures, server errors and exports.
- **Backups:** [daily backups, kept for X days, tested every X months].
- **People:** confidentiality agreements; access by Processor staff only for support, and logged.

## Annex B: sub-processors

| Sub-processor | Service | Data | Location |
|---|---|---|---|
| [Supabase / database host] | Database hosting | All data | [region] |
| [Application host] | Running the server | All data in transit | [region] |
| Cloudinary | Training videos and pictures | Training media only (no patient data) | [region] |
| [Africa's Talking / Twilio] | SMS | Phone number and message text (no diagnosis or results) | [region] |
| Browser push services (Google, Apple, Mozilla) | Phone alerts | Alert title (no patient names or results) | Various |

Signed for the Controller: ____________________   Date: ________

Signed for the Processor: ____________________   Date: ________
