"""Pydantic models shared by extraction, validation, the UI, and evals."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

Confidence = Literal["high", "medium", "low"]


class FieldConfidence(BaseModel):
    """How sure the extractor is about each field."""

    full_name: Confidence
    date_of_birth: Confidence
    phone: Confidence
    email: Confidence
    insurer: Confidence
    member_id: Confidence
    group_number: Confidence
    allergies: Confidence
    medications: Confidence
    reason_for_visit: Confidence


class PatientIntake(BaseModel):
    """Structured fields pulled from one intake form. Unknown values are null."""

    full_name: Optional[str] = Field(description="Patient's name as 'First Last'.")
    date_of_birth: Optional[str] = Field(description="ISO date YYYY-MM-DD.")
    phone: Optional[str]
    email: Optional[str]
    insurer: Optional[str] = Field(description="Insurance company name exactly as written.")
    member_id: Optional[str]
    group_number: Optional[str]
    allergies: list[str] = Field(description="Empty list if the patient has none.")
    medications: list[str] = Field(description="Empty list if the patient takes none.")
    reason_for_visit: Optional[str]
    confidence: FieldConfidence

    # Field names in display order (excludes the confidence block).
    @classmethod
    def field_names(cls) -> list[str]:
        return [name for name in cls.model_fields if name != "confidence"]
