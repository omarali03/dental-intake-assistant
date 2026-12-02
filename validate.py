"""Deterministic checks on an extracted intake. No LLM in this file.

Every flag has a stable `code` (used by evals), a severity, and a plain-English
message for the front desk.
"""

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, Optional

from rapidfuzz import fuzz, process

from schema import PatientIntake

PLANS_PATH = Path(__file__).parent / "data" / "insurance_plans.json"

REQUIRED_FIELDS = ["full_name", "date_of_birth", "phone", "insurer", "member_id", "group_number"]

FIELD_LABELS = {
    "full_name": "Patient name", "date_of_birth": "Date of birth", "phone": "Phone",
    "email": "Email", "insurer": "Insurer", "member_id": "Member ID",
    "group_number": "Group number", "allergies": "Allergies",
    "medications": "Medications", "reason_for_visit": "Reason for visit",
}

# Allergies a dental team must know about before treatment
# (antibiotics, local anesthetics, latex, common analgesics, antiseptics).
CRITICAL_ALLERGENS = [
    "penicillin", "amoxicillin", "ampicillin", "cephalexin", "clindamycin",
    "lidocaine", "articaine", "novocaine", "procaine", "benzocaine", "anesthetic",
    "latex", "codeine", "hydrocodone", "ibuprofen", "nsaid", "aspirin",
    "chlorhexidine", "iodine", "epinephrine",
]

INSURER_FUZZY_THRESHOLD = 80  # rapidfuzz score (0-100) to accept a misspelling
NAME_MATCH_THRESHOLD = 85


@dataclass
class Flag:
    code: str
    severity: Literal["error", "warning"]
    message: str


def load_plans(path: Path = PLANS_PATH) -> list[dict]:
    return json.loads(path.read_text())


# --- small normalizers -----------------------------------------------------

def normalize_id(value: Optional[str]) -> str:
    """Uppercase, drop spaces/dashes: 'dd 771-204' -> 'DD771204'."""
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def normalize_name(value: Optional[str]) -> str:
    return re.sub(r"[^a-z ]", "", (value or "").lower().replace("-", " ")).strip()


def parse_iso_date(value: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


# --- insurer matching -----------------------------------------------------

def match_insurer(raw: str, known: list[str]) -> tuple[Optional[str], int]:
    """Return (canonical insurer name, score). Score 100 means exact match.

    'cigna' and 'Cigna Dental' both count as exact; 'Delta Dentl' is a fuzzy match.
    """
    cleaned = raw.strip().lower()
    for name in known:
        if cleaned in (name.lower(), name.lower().removesuffix(" dental")):
            return name, 100
    best = process.extractOne(cleaned, known, scorer=fuzz.ratio, processor=str.lower)
    if best and best[1] >= INSURER_FUZZY_THRESHOLD:
        return best[0], int(best[1])
    return None, int(best[1]) if best else 0


# --- main entry point -------------------------------------------------------

def validate_intake(intake: PatientIntake, plans: Optional[list[dict]] = None,
                    today: Optional[date] = None) -> list[Flag]:
    plans = plans if plans is not None else load_plans()
    today = today or date.today()
    flags: list[Flag] = []

    # 1. Required fields present.
    for field in REQUIRED_FIELDS:
        value = getattr(intake, field)
        if value is None or not str(value).strip():
            flags.append(Flag(f"missing_required:{field}", "error",
                              f"{FIELD_LABELS[field]} is missing."))

    dob = parse_iso_date(intake.date_of_birth)
    if intake.date_of_birth and dob is None:
        flags.append(Flag("invalid_dob_format", "error",
                          f"Date of birth '{intake.date_of_birth}' is not a valid YYYY-MM-DD date."))

    # 2. Insurer name (fuzzy match misspellings).
    known_insurers = sorted({p["insurer"] for p in plans})
    insurer = None
    if intake.insurer:
        insurer, score = match_insurer(intake.insurer, known_insurers)
        if insurer is None:
            flags.append(Flag("insurer_unknown", "error",
                              f"Insurer '{intake.insurer}' is not one we can verify."))
        elif score < 100:
            flags.append(Flag("insurer_fuzzy_match", "warning",
                              f"Insurer written as '{intake.insurer}'; assuming {insurer}. "
                              "Confirm with the patient's card."))

    # 3. Member lookup and record comparison.
    if intake.member_id:
        record = next((p for p in plans
                       if normalize_id(p["member_id"]) == normalize_id(intake.member_id)), None)
        if record is None:
            flags.append(Flag("member_not_found", "error",
                              f"Member ID {intake.member_id} was not found in the insurer database."))
        else:
            flags.extend(_compare_to_record(intake, record, insurer, dob, today))

    # 4. Clinically important allergies.
    for allergy in intake.allergies:
        if any(word in allergy.lower() for word in CRITICAL_ALLERGENS):
            flags.append(Flag("critical_allergy", "warning",
                              f"Allergy to {allergy}: alert the clinician before treatment."))

    # 5. Low-confidence extraction -> human review.
    for field, level in intake.confidence.model_dump().items():
        if level == "low":
            flags.append(Flag(f"needs_review:{field}", "warning",
                              f"{FIELD_LABELS[field]}: low extraction confidence, needs review."))

    return flags


def _compare_to_record(intake: PatientIntake, record: dict, insurer: Optional[str],
                       dob: Optional[date], today: date) -> list[Flag]:
    flags = []

    if insurer and insurer != record["insurer"]:
        flags.append(Flag("insurer_mismatch", "error",
                          f"Member ID belongs to {record['insurer']}, not {insurer}."))

    if intake.group_number and normalize_id(intake.group_number) != normalize_id(record["group_number"]):
        flags.append(Flag("group_mismatch", "error",
                          f"Group number {intake.group_number} does not match insurer record "
                          f"({record['group_number']})."))

    if intake.full_name:
        score = fuzz.token_set_ratio(normalize_name(intake.full_name),
                                     normalize_name(record["patient_name"]))
        if score < NAME_MATCH_THRESHOLD:
            flags.append(Flag("name_mismatch", "error",
                              f"Name '{intake.full_name}' does not match the insurer record "
                              f"('{record['patient_name']}')."))

    if dob and dob.isoformat() != record["date_of_birth"]:
        flags.append(Flag("dob_mismatch", "error",
                          f"Date of birth {dob.isoformat()} does not match the insurer record "
                          f"({record['date_of_birth']})."))

    end = date.fromisoformat(record["coverage_end_date"])
    if record["plan_status"] != "active":
        flags.append(Flag("plan_expired", "error",
                          f"Plan is {record['plan_status']} (coverage ended {end.isoformat()})."))
    elif end < today:
        flags.append(Flag("coverage_ended", "error",
                          f"Coverage ended on {end.isoformat()} even though the plan is listed as active."))
    return flags


def front_desk_summary(intake: PatientIntake, flags: list[Flag]) -> str:
    """A short plain-English summary, built from fields and flags (no LLM)."""
    name = intake.full_name or "Unknown patient"
    dob = f" (DOB {intake.date_of_birth})" if intake.date_of_birth else ""
    reason = intake.reason_for_visit or "reason not given"
    lines = [f"{name}{dob}, here for: {reason}."]

    ins = intake.insurer or "no insurer listed"
    lines.append(f"Insurance: {ins}, member {intake.member_id or 'n/a'}, group {intake.group_number or 'n/a'}.")

    errors = [f for f in flags if f.severity == "error"]
    warnings = [f for f in flags if f.severity == "warning"]
    if not errors and not warnings:
        lines.append("Insurance verified and form complete. Ready to check in.")
    elif errors:
        lines.append(f"Action needed ({len(errors)}): " + " ".join(f.message for f in errors))
    if warnings:
        lines.append(f"Check ({len(warnings)}): " + " ".join(f.message for f in warnings))

    meds = ", ".join(intake.medications) or "none"
    allergies = ", ".join(intake.allergies) or "none"
    lines.append(f"Allergies: {allergies}. Medications: {meds}.")
    return "\n".join(lines)
