# Clinical rules review and sign-off

**For:** a senior Sierra Leonean doctor, a senior nurse/midwife and the hospital pharmacist, before Welbody is used with patients.

**Purpose:** Welbody makes suggestions and raises warnings from the rules below. Each rule must be checked against national guidelines and local practice. Then either confirm it, or write the change needed in the "Change needed" column.

**How the app uses them:** these rules only suggest or warn. The triage officer chooses the final category. The doctor decides whether to prescribe. The laboratory can override any flag.

Where each rule lives in the code (so changes can be traced):

| Area | File |
|---|---|
| Triage category (SATS/TEWS) | `welbody-back/app/services/triage_scoring.py` |
| Vital-sign entry limits | `welbody-back/app/core/clinical_forms.py` (vitals section) |
| Free Health Care programmes | `welbody-back/app/api/ops_services.py` (`PROGRAMMES`) |
| Lab normal ranges | lab catalogue (migration `0004`, editable per hospital on the *Lab tests* page) |
| Lab critical limits | `welbody-back/app/services/lab_ranges.py` (`CRITICAL_LIMITS`) |
| Drug–allergy and drug–drug warnings | `welbody-back/app/services/drug_safety.py` |

---

## 1. Triage: South African Triage Scale (adult chart, 12 years and over)

### 1.1 TEWS points

| Measure | 3 | 2 | 1 | 0 | 1 | 2 | 3 | OK? | Change needed |
|---|---|---|---|---|---|---|---|---|---|
| Mobility | | Stretcher / immobile | Walks with help | Walking | | | | ☐ | |
| Respiratory rate (/min) | | < 9 | | 9–14 | 15–20 | 21–29 | ≥ 30 | ☐ | |
| Heart rate (/min) | | < 41 | 41–50 | 51–100 | 101–110 | 111–129 | ≥ 130 | ☐ | |
| Systolic BP (mmHg) | < 71 | 71–80 | 81–100 | 101–199 | | ≥ 200 | | ☐ | |
| Temperature (°C) | | < 35 | | 35–38.4 | | > 38.4 | | ☐ | |
| AVPU | Unresponsive | Pain | Voice | Alert | | | | ☐ | |
| Trauma | | | Yes | No | | | | ☐ | |

**Category from TEWS:** 7 or more = Emergency (red); 5–6 = Very urgent (orange); 3–4 = Urgent (yellow); 0–2 = Non-urgent (green). ☐ OK

### 1.2 Signs that raise the category (they never lower it)

| Sign | Raises to | OK? | Change needed |
|---|---|---|---|
| Signs of shock | Emergency | ☐ | |
| Convulsions | Emergency | ☐ | |
| Severe bleeding | Emergency | ☐ | |
| Difficulty breathing | Very urgent | ☐ | |
| Chest pain | Very urgent | ☐ | |
| Altered consciousness | Very urgent | ☐ | |
| Severe dehydration (adult) | Very urgent | ☐ | |
| Severe pain, or pain score ≥ 8/10 | Very urgent | ☐ | |
| Severe injury | Very urgent | ☐ | |
| Suspected poisoning | Very urgent | ☐ | |
| SpO₂ below 92 % | Very urgent | ☐ | |
| Blood glucose below 3.0 mmol/L (54 mg/dL) | Very urgent | ☐ | |
| Suicidal risk | Urgent | ☐ | |

### 1.3 Pregnancy

| Sign | Raises to | OK? | Change needed |
|---|---|---|---|
| Delivery imminent | Emergency | ☐ | |
| Active labour | Very urgent | ☐ | |
| Vaginal bleeding in pregnancy | Very urgent | ☐ | |
| Abdominal pain in pregnancy | Very urgent | ☐ | |
| Reduced or absent fetal movement | Very urgent | ☐ | |

> **Question for the reviewers:** should pregnancy-specific signs be added, such as eclampsia/fits, severe headache with blurred vision, or BP ≥ 160/110 in pregnancy?

### 1.4 Children under 12

TEWS is **not** calculated for children: the officer uses the paediatric chart. The app raises the category on these signs:

| Sign | Raises to | OK? | Change needed |
|---|---|---|---|
| Convulsions | Emergency | ☐ | |
| Lethargic or unconscious | Emergency | ☐ | |
| Severe respiratory distress | Emergency | ☐ | |
| Severe dehydration | Emergency | ☐ | |
| Unable to drink or breastfeed | Very urgent | ☐ | |
| Vomits everything | Very urgent | ☐ | |
| Capillary refill over 2 seconds | Very urgent | ☐ | |
| Severe acute malnutrition | Very urgent | ☐ | |

> **Question:** should the paediatric TEWS (with age-specific values) be added, to match IMCI/ETAT?

---

## 2. Vital-sign entry limits

Values outside these limits are refused as typing errors (they are not clinical alarms). A temperature that looks like °F (for example 101.2) is refused with "enter it in °C".

| Measure | Accepted | OK? | Change needed |
|---|---|---|---|
| Temperature | 25–45 °C | ☐ | |
| Systolic BP | 30–300 mmHg | ☐ | |
| Diastolic BP | 10–200 mmHg (must be lower than systolic) | ☐ | |
| Pulse | 10–300 /min | ☐ | |
| Respiratory rate | 2–120 /min | ☐ | |
| SpO₂ | 30–100 % | ☐ | |
| Weight | 0.3–400 kg | ☐ | |
| Height | 20–250 cm | ☐ | |
| Pain score | 0–10 | ☐ | |

---

## 3. Free Health Care Initiative

The programmes, and the evidence accepted for each:

| Programme | Evidence accepted | OK? | Change needed |
|---|---|---|---|
| Pregnant women | ANC card; positive pregnancy test; clinical examination | ☐ | |
| Breastfeeding mothers | Child's health card; delivery record; clinical examination | ☐ | |
| Children under five | Birth certificate; child health / immunisation card; age stated by caregiver | ☐ | |
| Other hospital programme | Referral letter; programme card; other document | ☐ | |

> **Questions:** should other national groups be added (Ebola survivors, people with disabilities, TB/HIV programmes)? How long should breastfeeding cover last after delivery?

---

## 4. Laboratory: normal ranges and critical values

Normal ranges come from the lab catalogue. The hospital can change them on the **Lab tests** page. A result outside its range is flagged **Abnormal** (low or high).

A result beyond the limits below is flagged **Critical**. A critical result sends an urgent in-app alert to the requesting doctor, and an SMS if SMS is set up.

| Test (code) | Unit | Critical low | Critical high | OK? | Change needed |
|---|---|---|---|---|---|
| Haemoglobin (HB) | g/dL | < 7.0 | > 20.0 | ☐ | |
| Packed cell volume (PCV) | % | < 20 | > 60 | ☐ | |
| White cells (WBC) | ×10⁹/L | < 2.0 | > 30.0 | ☐ | |
| Platelets (PLT) | ×10⁹/L | < 20 | > 1000 | ☐ | |
| INR | | | > 5.0 | ☐ | |
| Sodium (NA) | mmol/L | < 120 | > 160 | ☐ | |
| Potassium (K) | mmol/L | < 2.8 | > 6.2 | ☐ | |
| Calcium (CA) | mg/dL | < 6.5 | > 13.0 | ☐ | |
| Glucose, fasting or random (FBS/RBS) | mg/dL | < 54 | > 450 | ☐ | |
| Creatinine (CREAT) | mg/dL | | > 10.0 | ☐ | |
| Total bilirubin (TBIL) | mg/dL | | > 15.0 | ☐ | |
| Troponin (TROP) | ng/mL | | > 0.4 | ☐ | |
| Lassa fever (LASSA) | | | "Detected" or "Positive" | ☐ | |

> **Questions:**
> - Does the laboratory report glucose in mmol/L? If so, change the catalogue unit and these limits together.
> - Should children's haemoglobin and neonatal bilirubin have their own limits?
> - Which other results must be notified (cholera, measles, Ebola)?

---

## 5. Prescribing: allergy and interaction warnings

**High** warnings stop the prescription until the doctor writes a reason. The reason is saved on the prescription and in the audit log. **Moderate** warnings are shown only.

### 5.1 Allergies

| Recorded allergy | Blocks (high) | Caution (moderate) | OK? | Change needed |
|---|---|---|---|---|
| Penicillin / amoxicillin | All penicillins (amoxicillin, ampicillin, cloxacillin, benzathine, co-amoxiclav…) | Cephalosporins (ceftriaxone, cefalexin…) | ☐ | |
| Cephalosporin / ceftriaxone | Cephalosporins | Penicillins | ☐ | |
| Sulfa / cotrimoxazole | Cotrimoxazole, sulfadoxine-pyrimethamine (SP), sulfasalazine | | ☐ | |
| Aspirin | Aspirin | Other NSAIDs | ☐ | |
| NSAID (ibuprofen, diclofenac…) | All NSAIDs | | ☐ | |
| Opioid (codeine, morphine, tramadol) | All opioids | | ☐ | |
| Artemether / artesunate | Artemisinin combinations | | ☐ | |
| Quinine, chloroquine, quinolones, metronidazole, tetracyclines, gentamicin, paracetamol | Same medicine or class | | ☐ | |

Any allergy text that names the medicine itself also blocks it.

### 5.2 Interactions with medicines prescribed in the last 60 days (still issued or dispensed)

| Combination | Level | Message shown | OK? |
|---|---|---|---|
| Artemether-lumefantrine + quinine or other QT-prolonging drugs | High | QT prolongation | ☐ |
| Artemether-lumefantrine + rifampicin | High | Antimalarial ineffective | ☐ |
| Artemether-lumefantrine + efavirenz/nevirapine | Moderate | Lower lumefantrine | ☐ |
| Rifampicin + nevirapine/efavirenz | High | Follow TB/HIV guideline | ☐ |
| Rifampicin + dolutegravir | High | Dolutegravir twice daily | ☐ |
| Rifampicin + hormonal contraception or warfarin | High | Reduced effect | ☐ |
| Warfarin + metronidazole, cotrimoxazole, quinolones, fluconazole or NSAIDs | High | Bleeding | ☐ |
| NSAID + methotrexate; cotrimoxazole + methotrexate | High | Toxicity | ☐ |
| ACE inhibitor + spironolactone/amiloride/potassium | High | High potassium | ☐ |
| Opioid + benzodiazepine | High | Respiratory depression | ☐ |
| NSAID + ACE inhibitor or furosemide | Moderate | Kidney | ☐ |
| Gentamicin + furosemide | Moderate | Hearing/kidney | ☐ |
| Digoxin + furosemide | Moderate | Digoxin toxicity | ☐ |
| Tramadol + antidepressants | Moderate | Seizures / serotonin | ☐ |
| Magnesium sulfate + nifedipine | Moderate | Hypotension | ☐ |
| Quinolones, tetracyclines or dolutegravir + iron/calcium/zinc/antacids | Moderate | Separate the doses | ☐ |
| Dolutegravir + metformin | Moderate | Lower metformin dose | ☐ |
| Two medicines of the same kind (NSAIDs, paracetamol, artemisinins, opioids, benzodiazepines…) | Moderate | Duplicate | ☐ |

> This list is deliberately short. It is not a full interaction database. Tell us which interactions seen on the wards are missing.

---

## Sign-off

| Role | Name | Registration no. | Signature | Date |
|---|---|---|---|---|
| Senior doctor | | | | |
| Senior nurse / midwife | | | | |
| Pharmacist | | | | |
| Laboratory lead | | | | |

**Changes agreed:** the development team makes each change, the reviewers check it in a test copy of the app, and this sheet is signed again with the new version number.

App version reviewed: ____________________
