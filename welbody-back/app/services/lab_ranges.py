"""
Normal ranges and automatic flags for laboratory results.

The catalog gives each test a reference range as text ("4.0-11.0", "M 13.5-17.5; F 12.0-15.5",
"< 200", "> 40", or an expected finding such as "Negative"). When the laboratory enters a
result without choosing a flag, the result is compared with that range:

- outside the range: Abnormal (with "Low" or "High" in the note);
- beyond a critical limit (CRITICAL_LIMITS, in the catalog's units): Critical, which sends an
  urgent alert to the requesting doctor;
- a qualitative test whose finding is positive/reactive/detected: Abnormal; a few notifiable
  findings (Lassa fever) are Critical.

A flag the technician chose is always kept. The limits below follow common adult reference
values and MUST be reviewed and signed off by the hospital's clinicians before go-live
(see docs/clinical-rules-review.md).
"""
import re
from typing import Optional

# code: (critical low, critical high), in the catalog's units. None = no limit on that side.
CRITICAL_LIMITS: dict[str, tuple[Optional[float], Optional[float]]] = {
    "HB": (7.0, 20.0),        # g/dL
    "PCV": (20.0, 60.0),      # %
    "WBC": (2.0, 30.0),       # x10^9/L
    "PLT": (20.0, 1000.0),    # x10^9/L
    "INR": (None, 5.0),
    "NA": (120.0, 160.0),     # mmol/L
    "K": (2.8, 6.2),          # mmol/L
    "CA": (6.5, 13.0),        # mg/dL
    "FBS": (54.0, 450.0),     # mg/dL (3.0 and 25 mmol/L)
    "RBS": (54.0, 450.0),     # mg/dL
    "CREAT": (None, 10.0),    # mg/dL
    "TBIL": (None, 15.0),     # mg/dL
    "TROP": (None, 0.4),      # ng/mL (10x the upper limit)
}
CRITICAL_FINDINGS: dict[str, tuple[str, ...]] = {
    "LASSA": ("detected", "positive"),
}

_NUMBER = r"(-?\d+(?:\.\d+)?)"
_NEGATIVE_WORDS = ("negative", "non-reactive", "nonreactive", "not detected", "no growth", "no parasites",
                   "no afb", "no significant growth", "no pathogens", "normal", "undetectable", "compatible")
_POSITIVE_WORDS = ("positive", "reactive", "detected", "seen", "growth", "isolated")


def _sex_key(sex: Optional[str]) -> Optional[str]:
    s = (str(getattr(sex, "value", sex) or "")).strip().lower()
    return "F" if s.startswith("f") else "M" if s.startswith("m") else None


def parse_range(text: Optional[str], sex: Optional[str] = None) -> tuple[Optional[float], Optional[float]]:
    """(low, high) from range text; for "M a-b; F c-d" the patient's sex picks the part."""
    if not text:
        return None, None
    parts = [p.strip() for p in text.split(";") if p.strip()]
    key = _sex_key(sex)
    chosen = None
    if len(parts) > 1 or re.match(r"^[MF]\s", parts[0] if parts else ""):
        for p in parts:
            if key and p.upper().startswith(key + " "):
                chosen = p[2:]
        if chosen is None:  # sex unknown: the widest band of both
            bounds = [parse_range(p[2:] if re.match(r"^[MF]\s", p) else p) for p in parts]
            lows = [b[0] for b in bounds if b[0] is not None]
            highs = [b[1] for b in bounds if b[1] is not None]
            return (min(lows) if lows else None, max(highs) if highs else None)
    else:
        chosen = parts[0] if parts else ""
    chosen = chosen.replace("–", "-").strip()
    m = re.fullmatch(rf"{_NUMBER}\s*-\s*{_NUMBER}", chosen)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.fullmatch(rf"<\s*=?\s*{_NUMBER}", chosen)
    if m:
        return None, float(m.group(1))
    m = re.fullmatch(rf">\s*=?\s*{_NUMBER}", chosen)
    if m:
        return float(m.group(1)), None
    return None, None


def _number(numeric, text) -> Optional[float]:
    if isinstance(numeric, (int, float)):
        return float(numeric)
    m = re.match(rf"^\s*{_NUMBER}\b", str(text or ""))
    return float(m.group(1)) if m else None


def _finding(text: Optional[str]) -> Optional[str]:
    """'positive', 'negative' or None for a written result."""
    t = (text or "").strip().lower()
    if not t:
        return None
    if any(w in t for w in _NEGATIVE_WORDS):
        return "negative"
    if any(w in t for w in _POSITIVE_WORDS):
        return "positive"
    return None


def assess(code: Optional[str], reference_range: Optional[str], sex: Optional[str], numeric=None,
           text: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    """(flag, note): flag is Normal, Abnormal or Critical; None when the result cannot be judged."""
    code = (code or "").upper()
    value = _number(numeric, text)
    if value is not None:
        low, high = parse_range(reference_range, sex)
        c_low, c_high = CRITICAL_LIMITS.get(code, (None, None))
        if (c_low is not None and value < c_low) or (c_high is not None and value > c_high):
            return "Critical", f"Critical {'low' if c_low is not None and value < c_low else 'high'} value"
        if low is not None and value < low:
            return "Abnormal", "Low"
        if high is not None and value > high:
            return "Abnormal", "High"
        if low is not None or high is not None:
            return "Normal", None
        return None, None
    finding = _finding(text)
    expected = _finding(reference_range)
    if finding == "positive":
        t = (text or "").lower()
        if any(w in t for w in CRITICAL_FINDINGS.get(code, ())):
            return "Critical", "Notifiable finding: inform the surveillance officer"
        if expected == "negative":
            return "Abnormal", "Positive"
    if finding == "negative" and expected == "negative":
        return "Normal", None
    return None, None
