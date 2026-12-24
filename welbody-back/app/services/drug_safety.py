"""
Safety checks when a doctor prescribes: the patient's allergies and the medicines the
patient is already taking.

Medicines are matched by name (brand or generic, as typed or chosen from the formulary)
to groups below. A warning is "high" (stop: the doctor must give a reason to go on) or
"moderate" (shown, no reason needed).

This is a short list of the allergies and interactions that matter most for the medicines
common in Sierra Leone's hospitals (antimalarials, antibiotics, ARVs, TB drugs, pain
relief, anticoagulants, obstetric drugs). It is NOT a complete interaction database and
MUST be reviewed by the hospital's pharmacist and clinicians before go-live (see
docs/clinical-rules-review.md). It never replaces clinical judgement.
"""
import re
from dataclasses import dataclass
from typing import Iterable, Optional

# Group: names (lower case, matched as words inside the medicine's name).
GROUPS: dict[str, tuple[str, ...]] = {
    "penicillin": ("penicillin", "amoxicillin", "amoxil", "ampicillin", "ampiclox", "cloxacillin", "flucloxacillin",
                   "benzylpenicillin", "benzathine", "phenoxymethylpenicillin", "piperacillin", "co-amoxiclav",
                   "augmentin", "procaine penicillin"),
    "cephalosporin": ("ceftriaxone", "cefalexin", "cephalexin", "cefuroxime", "cefixime", "cefotaxime", "ceftazidime",
                      "cefazolin", "cefpodoxime"),
    "sulfonamide": ("cotrimoxazole", "co-trimoxazole", "septrin", "bactrim", "sulfamethoxazole", "sulfadoxine",
                    "fansidar", "sulfasalazine", "sulphadiazine", "sulfadiazine"),
    "nsaid": ("ibuprofen", "diclofenac", "naproxen", "indomethacin", "indometacin", "piroxicam", "meloxicam",
              "ketoprofen", "aspirin", "acetylsalicylic"),
    "aspirin": ("aspirin", "acetylsalicylic"),
    "opioid": ("morphine", "codeine", "tramadol", "pethidine", "fentanyl", "oxycodone", "dihydrocodeine"),
    "benzodiazepine": ("diazepam", "lorazepam", "midazolam", "alprazolam", "clonazepam", "chlordiazepoxide"),
    "artemisinin": ("artesunate", "artemether", "coartem", "lumefantrine", "dihydroartemisinin", "piperaquine",
                    "amodiaquine", "artemisinin"),
    "artemether_lumefantrine": ("artemether", "coartem", "lumefantrine"),
    "quinine": ("quinine",),
    "chloroquine": ("chloroquine", "hydroxychloroquine"),
    "qt_drug": ("haloperidol", "chlorpromazine", "erythromycin", "clarithromycin", "azithromycin", "ciprofloxacin",
                "levofloxacin", "moxifloxacin", "ondansetron", "amiodarone", "halofantrine", "methadone"),
    "quinolone": ("ciprofloxacin", "levofloxacin", "ofloxacin", "moxifloxacin", "norfloxacin"),
    "tetracycline": ("doxycycline", "tetracycline"),
    "polyvalent_cation": ("ferrous", "iron", "calcium", "antacid", "magnesium trisilicate", "aluminium hydroxide",
                          "zinc"),
    "warfarin": ("warfarin",),
    "heparin": ("heparin", "enoxaparin"),
    "metronidazole": ("metronidazole", "flagyl", "tinidazole"),
    "azole": ("fluconazole", "ketoconazole", "itraconazole"),
    "rifampicin": ("rifampicin", "rifampin", "rhze", "rh ", "rifabutin"),
    "nnrti": ("efavirenz", "nevirapine", "tld", "tle"),
    "dolutegravir": ("dolutegravir", "tld"),
    "hormonal_contraceptive": ("levonorgestrel", "ethinylestradiol", "microgynon", "jadelle", "implanon",
                               "etonogestrel", "medroxyprogesterone", "depo-provera"),
    "ace_inhibitor": ("lisinopril", "enalapril", "captopril", "ramipril", "perindopril"),
    "potassium_sparing": ("spironolactone", "amiloride", "potassium chloride", "slow-k"),
    "loop_diuretic": ("furosemide", "frusemide", "lasix"),
    "aminoglycoside": ("gentamicin", "amikacin", "streptomycin", "kanamycin"),
    "digoxin": ("digoxin",),
    "ssri_tca": ("fluoxetine", "sertraline", "paroxetine", "citalopram", "escitalopram", "amitriptyline",
                 "imipramine", "clomipramine"),
    "methotrexate": ("methotrexate",),
    "magnesium_sulfate": ("magnesium sulfate", "magnesium sulphate", "mgso4"),
    "nifedipine": ("nifedipine",),
    "paracetamol": ("paracetamol", "acetaminophen", "panadol"),
    "metformin": ("metformin",),
    "allopurinol": ("allopurinol",),
}

# What a recorded allergy word means: (groups that are contraindicated, groups needing caution).
ALLERGY_GROUPS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "penicillin": (("penicillin",), ("cephalosporin",)),
    "amoxicillin": (("penicillin",), ("cephalosporin",)),
    "beta-lactam": (("penicillin", "cephalosporin"), ()),
    "cephalosporin": (("cephalosporin",), ("penicillin",)),
    "ceftriaxone": (("cephalosporin",), ("penicillin",)),
    "sulfa": (("sulfonamide",), ()),
    "sulpha": (("sulfonamide",), ()),
    "sulfonamide": (("sulfonamide",), ()),
    "cotrimoxazole": (("sulfonamide",), ()),
    "septrin": (("sulfonamide",), ()),
    "nsaid": (("nsaid",), ()),
    "aspirin": (("aspirin",), ("nsaid",)),
    "ibuprofen": (("nsaid",), ()),
    "diclofenac": (("nsaid",), ()),
    "codeine": (("opioid",), ()),
    "morphine": (("opioid",), ()),
    "opioid": (("opioid",), ()),
    "tramadol": (("opioid",), ()),
    "artemether": (("artemisinin",), ()),
    "artesunate": (("artemisinin",), ()),
    "coartem": (("artemisinin",), ()),
    "quinine": (("quinine",), ()),
    "chloroquine": (("chloroquine",), ()),
    "quinolone": (("quinolone",), ()),
    "ciprofloxacin": (("quinolone",), ()),
    "metronidazole": (("metronidazole",), ()),
    "tetracycline": (("tetracycline",), ()),
    "doxycycline": (("tetracycline",), ()),
    "gentamicin": (("aminoglycoside",), ()),
    "paracetamol": (("paracetamol",), ()),
}

# (group A, group B, severity, what can happen / what to do)
INTERACTIONS: tuple[tuple[str, str, str, str], ...] = (
    ("artemether_lumefantrine", "quinine", "high", "Both prolong the QT interval: risk of dangerous heart rhythm."),
    ("artemether_lumefantrine", "qt_drug", "high", "Both prolong the QT interval: risk of dangerous heart rhythm."),
    ("quinine", "qt_drug", "high", "Both prolong the QT interval: risk of dangerous heart rhythm."),
    ("artemether_lumefantrine", "nnrti", "moderate", "Efavirenz/nevirapine lower lumefantrine levels: watch for treatment failure."),
    ("artemether_lumefantrine", "rifampicin", "high", "Rifampicin makes artemether-lumefantrine ineffective: choose another antimalarial."),
    ("rifampicin", "nnrti", "high", "Rifampicin lowers nevirapine/efavirenz levels: follow the TB/HIV co-treatment guideline."),
    ("rifampicin", "dolutegravir", "high", "Rifampicin lowers dolutegravir: give dolutegravir twice daily during TB treatment and 2 weeks after."),
    ("rifampicin", "hormonal_contraceptive", "high", "Rifampicin makes hormonal contraception unreliable: advise another method."),
    ("rifampicin", "warfarin", "high", "Rifampicin greatly reduces the effect of warfarin."),
    ("nnrti", "hormonal_contraceptive", "moderate", "Efavirenz/nevirapine can reduce hormonal contraceptive (implant) effect."),
    ("warfarin", "metronidazole", "high", "Raises warfarin effect: bleeding risk. Check INR."),
    ("warfarin", "sulfonamide", "high", "Co-trimoxazole raises warfarin effect: bleeding risk. Check INR."),
    ("warfarin", "quinolone", "high", "Raises warfarin effect: bleeding risk. Check INR."),
    ("warfarin", "azole", "high", "Raises warfarin effect: bleeding risk. Check INR."),
    ("warfarin", "nsaid", "high", "Bleeding risk (stomach and elsewhere)."),
    ("heparin", "nsaid", "moderate", "Bleeding risk."),
    ("nsaid", "ace_inhibitor", "moderate", "Can harm the kidneys and raise potassium, and weakens the blood-pressure effect."),
    ("nsaid", "loop_diuretic", "moderate", "Can harm the kidneys and weakens the diuretic."),
    ("nsaid", "methotrexate", "high", "Raises methotrexate levels: toxicity."),
    ("sulfonamide", "methotrexate", "high", "Co-trimoxazole with methotrexate: bone-marrow suppression."),
    ("ace_inhibitor", "potassium_sparing", "high", "Dangerous rise in potassium. Check potassium."),
    ("aminoglycoside", "loop_diuretic", "moderate", "Raises the risk of hearing and kidney damage."),
    ("digoxin", "loop_diuretic", "moderate", "Low potassium raises the risk of digoxin toxicity."),
    ("opioid", "benzodiazepine", "high", "Together they can stop breathing. Use the lowest doses and monitor."),
    ("opioid", "ssri_tca", "moderate", "Tramadol with antidepressants: seizures and serotonin syndrome."),
    ("magnesium_sulfate", "nifedipine", "moderate", "Can cause a sharp fall in blood pressure: monitor."),
    ("quinolone", "polyvalent_cation", "moderate", "Iron, calcium, zinc and antacids block absorption: give 2 hours apart."),
    ("tetracycline", "polyvalent_cation", "moderate", "Iron, calcium, zinc and antacids block absorption: give 2 hours apart."),
    ("dolutegravir", "polyvalent_cation", "moderate", "Give dolutegravir 2 hours before or 6 hours after iron, calcium or antacids."),
    ("metformin", "dolutegravir", "moderate", "Dolutegravir raises metformin levels: consider a lower metformin dose."),
    ("azole", "qt_drug", "moderate", "Fluconazole adds to QT prolongation."),
    ("allopurinol", "methotrexate", "moderate", "Monitor blood counts."),
)

# Groups where two medicines at once is usually a duplicate.
DUPLICATE_GROUPS = ("nsaid", "paracetamol", "artemisinin", "opioid", "benzodiazepine", "ace_inhibitor", "quinolone")


@dataclass
class Warning:
    kind: str          # allergy, interaction, duplicate
    severity: str      # high, moderate
    message: str
    with_what: Optional[str] = None

    def as_dict(self) -> dict:
        return {"kind": self.kind, "severity": self.severity, "message": self.message, "with": self.with_what}


def _words(text: Optional[str]) -> str:
    return " " + re.sub(r"[^a-z0-9-]+", " ", (text or "").lower()) + " "


def groups_of(*names: Optional[str]) -> set[str]:
    text = "".join(_words(n) for n in names if n)
    found = set()
    for group, members in GROUPS.items():
        for m in members:
            if re.search(rf"(?<![a-z]){re.escape(m.strip())}(?![a-z])", text):
                found.add(group)
                break
    return found


def allergy_list(text: Optional[str]) -> list[str]:
    """"Penicillin (Severe); Peanuts" -> ["Penicillin (Severe)", "Peanuts"]."""
    return [a.strip() for a in re.split(r"[;,\n]", text or "") if a.strip() and a.strip().lower() not in
            ("none", "nil", "nka", "nkda", "no known allergies", "no known drug allergies", "unknown")]


def check(medicine: str, generic: Optional[str], allergies: Iterable[str],
          current: Iterable[tuple[str, Optional[str]]]) -> list[Warning]:
    """Warnings for prescribing `medicine` to a patient with these allergies and current medicines."""
    groups = groups_of(medicine, generic)
    name_words = _words(medicine) + _words(generic)
    out: list[Warning] = []

    for allergy in allergies:
        a = _words(allergy)
        severe, caution = set(), set()
        for word, (bad, careful) in ALLERGY_GROUPS.items():
            if f" {word} " in a or a.strip().startswith(word):
                severe.update(bad)
                caution.update(careful)
        severe |= groups_of(allergy) & set(GROUPS)  # the allergen is itself a listed medicine
        main = allergy.split("(")[0].strip()
        direct = len(main) >= 4 and f" {main.lower()} " in name_words
        if direct or groups & severe:
            out.append(Warning("allergy", "high", f"Allergy recorded: {allergy}. {medicine} may cause a reaction.", allergy))
        elif groups & caution:
            out.append(Warning("allergy", "moderate", f"Allergy recorded: {allergy}. Cross-reaction with {medicine} "
                                                      "is possible: watch closely.", allergy))

    for other, other_generic in current:
        other_groups = groups_of(other, other_generic)
        if not other_groups:
            continue
        for a_group, b_group, severity, message in INTERACTIONS:
            if (a_group in groups and b_group in other_groups) or (b_group in groups and a_group in other_groups):
                out.append(Warning("interaction", severity, f"{medicine} with {other}: {message}", other))
                break
        else:
            dup = [g for g in DUPLICATE_GROUPS if g in groups and g in other_groups]
            if dup:
                out.append(Warning("duplicate", "moderate", f"{other} is already prescribed (same kind of medicine).", other))
    # One message per (kind, with).
    seen, unique = set(), []
    for w in sorted(out, key=lambda w: w.severity != "high"):
        key = (w.kind, w.with_what)
        if key not in seen:
            seen.add(key)
            unique.append(w)
    return unique
