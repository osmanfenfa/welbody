"""
Suggested triage category, after the South African Triage Scale (SATS, adult chart).

1. TEWS (Triage Early Warning Score) from mobility, respiratory rate, heart rate, systolic
   blood pressure, temperature, level of consciousness (AVPU) and trauma:
   7+ Emergency (red), 5-6 Very Urgent (orange), 3-4 Urgent (yellow), 0-2 Non-Urgent (green).
2. Discriminators (danger signs, maternal and paediatric emergency signs) can only raise the
   category.

TEWS is calculated for patients aged 12 and over (the adult chart). Children's charts are
scored on different values, so for children only the danger signs are used and the officer
classifies with the paediatric chart.

This is a suggestion shown to the triage officer, who makes the decision.
"""
from __future__ import annotations

from typing import Any, Optional

ORDER = ["Non-Urgent", "Urgent", "Very Urgent", "Emergency"]
COLOUR = {"Emergency": "Red", "Very Urgent": "Orange", "Urgent": "Yellow", "Non-Urgent": "Green"}


def _num(v: Any) -> Optional[float]:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def age_in_years(age: Any, unit: Optional[str], date_of_birth: Optional[str] = None) -> Optional[float]:
    if date_of_birth:
        from datetime import date
        try:
            born = date.fromisoformat(str(date_of_birth)[:10])
            return (date.today() - born).days / 365.25
        except ValueError:
            pass
    n = _num(age)
    if n is None:
        return None
    return {"Months": n / 12, "Days": n / 365.25}.get(unit or "Years", n)


def tews(v: dict) -> tuple[Optional[int], list[str]]:
    """TEWS and the parts it was built from. None when no vital sign was entered."""
    parts: list[str] = []
    score = 0
    seen = False

    mobility = v.get("mobility")
    if mobility:
        seen = True
        pts = {"Walking": 0, "Walks with help": 1, "Stretcher / immobile": 2}.get(mobility, 0)
        score += pts
        if pts:
            parts.append(f"mobility {pts}")

    rr = _num(v.get("respiratory_rate"))
    if rr is not None:
        seen = True
        pts = 2 if rr < 9 else 0 if rr <= 14 else 1 if rr <= 20 else 2 if rr <= 29 else 3
        score += pts
        if pts:
            parts.append(f"respiratory rate {int(rr)} ({pts})")

    hr = _num(v.get("pulse"))
    if hr is not None:
        seen = True
        pts = 2 if hr < 41 else 1 if hr <= 50 else 0 if hr <= 100 else 1 if hr <= 110 else 2 if hr <= 129 else 3
        score += pts
        if pts:
            parts.append(f"heart rate {int(hr)} ({pts})")

    sbp = _num(v.get("systolic"))
    if sbp is not None:
        seen = True
        pts = 3 if sbp < 71 else 2 if sbp <= 80 else 1 if sbp <= 100 else 0 if sbp <= 199 else 2
        score += pts
        if pts:
            parts.append(f"systolic BP {int(sbp)} ({pts})")

    temp = _num(v.get("temperature"))
    if temp is not None:
        seen = True
        pts = 2 if temp < 35 or temp > 38.4 else 0
        score += pts
        if pts:
            parts.append(f"temperature {temp:g} °C ({pts})")

    avpu = v.get("consciousness")
    if avpu:
        seen = True
        pts = {"Alert": 0, "Responds to Voice": 1, "Responds to Pain": 2, "Unresponsive": 3}.get(avpu, 0)
        score += pts
        if pts:
            parts.append(f"{avpu.lower()} ({pts})")

    if v.get("trauma") == "Yes":
        seen = True
        score += 1
        parts.append("trauma (1)")

    return (score if seen else None), parts


def _from_tews(score: int) -> str:
    return "Emergency" if score >= 7 else "Very Urgent" if score >= 5 else "Urgent" if score >= 3 else "Non-Urgent"


DANGER_SIGN_LEVEL = {
    "signs_of_shock": ("Emergency", "signs of shock"),
    "convulsions": ("Emergency", "convulsions"),
    "severe_bleeding": ("Emergency", "severe bleeding"),
    "difficulty_breathing": ("Very Urgent", "difficulty breathing"),
    "chest_pain": ("Very Urgent", "chest pain"),
    "altered_consciousness": ("Very Urgent", "altered consciousness"),
    "severe_dehydration": ("Very Urgent", "severe dehydration"),
    "severe_pain": ("Very Urgent", "severe pain"),
    "severe_injury": ("Very Urgent", "severe injury"),
    "suspected_poisoning": ("Very Urgent", "suspected poisoning"),
}

PAEDIATRIC_LEVEL = {
    "Convulsions": "Emergency",
    "Lethargic or Unconscious": "Emergency",
    "Severe Respiratory Distress": "Emergency",
    "Unable to Drink or Breastfeed": "Very Urgent",
    "Vomits Everything": "Very Urgent",
}


def suggest(vitals: dict | None = None, danger_signs: dict | None = None, pregnancy: dict | None = None,
            paediatric: dict | None = None, age_years: Optional[float] = None) -> dict:
    vitals = vitals or {}
    danger_signs = danger_signs or {}
    pregnancy = pregnancy or {}
    paediatric = paediatric or {}
    reasons: list[str] = []
    level = "Non-Urgent"

    def raise_to(category: str, why: str) -> None:
        nonlocal level
        reasons.append(f"{why} → {category.lower()}")
        if ORDER.index(category) > ORDER.index(level):
            level = category

    child = age_years is not None and age_years < 12
    score, parts = (None, []) if child else tews(vitals)
    if score is not None:
        level = _from_tews(score)
        reasons.append(f"TEWS {score}" + (f" ({', '.join(parts)})" if parts else ""))
    elif child:
        reasons.append("Child under 12: TEWS not calculated, use the paediatric chart")

    for key, (category, label) in DANGER_SIGN_LEVEL.items():
        if danger_signs.get(key) == "Yes":
            raise_to(category, label.capitalize())
    if danger_signs.get("suicidal_risk") == "Yes":
        raise_to("Urgent", "Suicidal risk")

    spo2 = _num(vitals.get("spo2"))
    if spo2 is not None and spo2 < 92:
        raise_to("Very Urgent", f"SpO₂ {int(spo2)}%")
    glucose = _num(vitals.get("blood_glucose"))
    if glucose is not None:
        mmol = glucose / 18 if vitals.get("glucose_unit") == "mg/dL" else glucose
        if mmol < 3:
            raise_to("Very Urgent", "Low blood glucose")
    pain = _num(vitals.get("pain_score"))
    if pain is not None and pain >= 8:
        raise_to("Very Urgent", f"Pain {int(pain)}/10")
    if child and vitals.get("capillary_refill") == "Greater Than 2 Seconds":
        raise_to("Very Urgent", "Capillary refill over 2 seconds")

    if pregnancy.get("status") in ("Pregnant", "Possibly Pregnant"):
        labour = pregnancy.get("labour_status")
        if labour == "Delivery Imminent":
            raise_to("Emergency", "Delivery imminent")
        elif labour == "Active Labour":
            raise_to("Very Urgent", "Active labour")
        if pregnancy.get("vaginal_bleeding") == "Yes":
            raise_to("Very Urgent", "Bleeding in pregnancy")
        if pregnancy.get("abdominal_pain") == "Yes":
            raise_to("Very Urgent", "Abdominal pain in pregnancy")
        if pregnancy.get("fetal_movement") in ("Reduced", "Absent"):
            raise_to("Very Urgent", f"{pregnancy['fetal_movement']} fetal movement")

    for sign in paediatric.get("danger_signs") or []:
        if sign in PAEDIATRIC_LEVEL:
            raise_to(PAEDIATRIC_LEVEL[sign], sign)
    if paediatric.get("dehydration") == "Severe Dehydration":
        raise_to("Emergency" if child else "Very Urgent", "Severe dehydration")
    if paediatric.get("nutrition") == "Severe Acute Malnutrition":
        raise_to("Very Urgent", "Severe acute malnutrition")

    has_input = score is not None or len(reasons) > (1 if child else 0)
    return {
        "category": level if has_input else None,
        "colour": COLOUR[level] if has_input else None,
        "tews": score,
        "reasons": reasons,
        "scale": "SATS",
    }
