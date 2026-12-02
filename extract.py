"""LLM extraction: messy intake form text -> PatientIntake.

The model only extracts. It never decides whether insurance is valid;
that is validate.py's job (deterministic rules, no LLM).
"""

import io
from pathlib import Path

import anthropic
from pydantic import ValidationError
from pypdf import PdfReader

from schema import PatientIntake

MODEL = "claude-sonnet-5-5"

PROMPTS = {
    # Baseline prompt: exactly the instructions from the spec.
    "v1": """You extract structured data from dental patient intake forms.

Rules:
- Normalize the date of birth to ISO format (YYYY-MM-DD).
- If a field is missing or blank, return null. Never invent or guess values.
- Pull allergies and medications out of any free-text notes, not just the labeled fields.
- For each field, report your confidence: high, medium, or low.""",
}

# v2 adds one rule, after v1 picked a side when a form contradicted itself.
PROMPTS["v2"] = PROMPTS["v1"] + """
- If the form gives two different values for a single-value field and does not say which is
  correct, return null with low confidence. If the form clearly marks one as a correction
  or update, use that one."""

# v3 narrows v2's rule, after v2 treated medical + dental insurance as a contradiction.
PROMPTS["v3"] = PROMPTS["v2"] + """
- Details about a different person, or a different kind of insurance, are not a contradiction.
  Use the patient's own details, and take insurer, member ID and group number from the dental plan."""

DEFAULT_PROMPT = "v3"

_client = None


def _get_client() -> anthropic.Anthropic:
    # Created lazily so importing this module never needs an API key.
    # Reads ANTHROPIC_API_KEY from the environment.
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


class ExtractionError(Exception):
    pass


def read_form(filename: str, data: bytes) -> str:
    """Turn an uploaded .txt or .pdf into plain text."""
    if Path(filename).suffix.lower() == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return data.decode("utf-8", errors="replace")


def _call_model(text: str, system: str) -> PatientIntake:
    response = _get_client().beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": f"<intake_form>\n{text}\n</intake_form>"}],
        output_format=PatientIntake,
        output_config={"effort": "medium"},
        # If a safety classifier declines, the API retries on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        raise ExtractionError("Model declined to process this form.")
    if response.parsed_output is None:
        raise ExtractionError(f"No parsed output (stop_reason={response.stop_reason}).")
    return response.parsed_output


def extract_intake(text: str, prompt_version: str = DEFAULT_PROMPT) -> PatientIntake:
    """Extract fields from intake form text. Retries once if parsing fails."""
    if not text.strip():
        raise ExtractionError("The form is empty (no text could be read).")
    system = PROMPTS[prompt_version]
    try:
        return _call_model(text, system)
    except (ValidationError, ExtractionError):
        # One retry for a malformed or empty response.
        return _call_model(text, system)
