"""Dental Intake Assistant: Streamlit UI.

Run locally:  streamlit run app.py
"""

import hashlib
import json
import os
from pathlib import Path

import anthropic
import streamlit as st
from dotenv import load_dotenv

from extract import ExtractionError, extract_intake, read_form
from schema import PatientIntake
from validate import FIELD_LABELS, front_desk_summary, validate_intake

ROOT = Path(__file__).parent
FORMS_DIR = ROOT / "data" / "forms"
RESULTS_DIR = ROOT / "evals" / "results"

load_dotenv(ROOT / ".env")
# On Streamlit Community Cloud the key lives in st.secrets; expose it as an env var.
try:
    if "ANTHROPIC_API_KEY" in st.secrets:
        os.environ.setdefault("ANTHROPIC_API_KEY", st.secrets["ANTHROPIC_API_KEY"])
except Exception:
    pass  # no secrets file locally

st.set_page_config(page_title="Dental Intake Assistant", page_icon="🦷", layout="wide")


# --- sidebar: latest eval numbers ---------------------------------------------

def latest_eval() -> dict | None:
    files = sorted(RESULTS_DIR.glob("*_standard_*.json"))
    return json.loads(files[-1].read_text()) if files else None


with st.sidebar:
    st.header("Latest eval")
    res = latest_eval()
    if res:
        st.caption(f"{res['timestamp']} · prompt {res['prompt_version']} · {res['n_forms']} forms")
        st.metric("Field accuracy", f"{res['overall_field_accuracy']:.1%}")
        c1, c2 = st.columns(2)
        c1.metric("Flag precision", f"{res['flag_precision']:.0%}")
        c2.metric("Flag recall", f"{res['flag_recall']:.0%}")
        st.write(f"Broken forms caught: **{res['broken_forms_caught']}**")
        st.write(f"False alarms: **{res['clean_forms_false_alarms']}**")
        st.write(f"Avg latency: **{res['avg_latency_s']}s** per form")
        with st.expander("Per-field accuracy"):
            for field, acc in res["field_accuracy"].items():
                st.write(f"{FIELD_LABELS[field]}: {acc:.0%}")
    else:
        st.info("No eval results yet. Run `python evals/run_evals.py`.")
    st.divider()
    st.caption("All data is synthetic. Do not upload real patient information.")


# --- input ----------------------------------------------------------------------

st.title("🦷 Dental Intake Assistant")
st.write("Upload a patient intake form. Fields are extracted by an LLM, then checked "
         "against the insurer database by deterministic rules. Edit anything that looks wrong.")

col_up, col_sample = st.columns(2)
uploaded = col_up.file_uploader("Upload intake form", type=["txt", "pdf"])
samples = sorted(p.name for p in FORMS_DIR.glob("form_*"))
sample = col_sample.selectbox("...or load a sample form", ["(none)"] + samples)

if uploaded is not None:
    filename, data = uploaded.name, uploaded.getvalue()
elif sample != "(none)":
    filename, data = sample, (FORMS_DIR / sample).read_bytes()
else:
    # Streamlit drops the edit boxes' values when they are hidden, so start fresh next time.
    st.session_state.pop("form_key", None)
    st.stop()

form_key = hashlib.sha256(data).hexdigest()[:16]
try:
    text = read_form(filename, data)
except Exception:
    st.error("Could not read this file. Is it a valid text or PDF file?")
    st.stop()

with st.expander(f"Original form: {filename}"):
    st.text(text)

# Extract once per form; edits below don't trigger another LLM call.
if st.session_state.get("form_key") != form_key:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        st.error("ANTHROPIC_API_KEY is not set. Add it to .env (local) or app secrets (cloud).")
        st.stop()
    with st.spinner("Extracting fields..."):
        try:
            intake = extract_intake(text)
        except ExtractionError as exc:
            st.error(f"Extraction failed: {exc}")
            st.stop()
        except anthropic.AuthenticationError:
            st.error("The Anthropic API key was rejected. Check that it is correct.")
            st.stop()
        except anthropic.APIError as exc:
            st.error(f"Could not reach the extraction model. Please try again. ({exc.__class__.__name__})")
            st.stop()
        except ValueError:  # includes Pydantic validation errors
            st.error("The model's answer could not be read, even after a retry. Please try again.")
            st.stop()
    st.session_state["form_key"] = form_key
    st.session_state["intake"] = intake
    # Seed the editable widgets with the extracted values.
    for field in PatientIntake.field_names():
        value = getattr(intake, field)
        st.session_state[f"edit_{field}"] = ", ".join(value) if isinstance(value, list) else (value or "")

extracted: PatientIntake = st.session_state["intake"]


# --- editable fields (human in the loop) ----------------------------------------

CONF_BADGE = {"high": "🟢 high", "medium": "🟡 medium", "low": "🔴 low"}
left, right = st.columns([3, 2])

with left:
    st.subheader("Extracted fields")
    st.caption("Lists are comma-separated. Blank means unknown.")
    conf = extracted.confidence.model_dump()
    c1, c2 = st.columns(2)
    for i, field in enumerate(PatientIntake.field_names()):
        col = c1 if i % 2 == 0 else c2
        label = f"{FIELD_LABELS[field]} · {CONF_BADGE[conf[field]]}"
        if field == "date_of_birth":
            label += " (YYYY-MM-DD)"
        col.text_input(label, key=f"edit_{field}")

# Build the edited intake from widget values; validation reruns on every edit.
values = {}
for field in PatientIntake.field_names():
    raw = st.session_state[f"edit_{field}"].strip()
    if field in ("allergies", "medications"):
        values[field] = [x.strip() for x in raw.split(",") if x.strip()]
    else:
        values[field] = raw or None

# A field the staff member changed counts as reviewed (high confidence).
confidence = {
    f: ("high" if values[f] != getattr(extracted, f) else conf[f])
    for f in PatientIntake.field_names()
}
edited = PatientIntake(**values, confidence=confidence)
flags = validate_intake(edited)


# --- flags + summary --------------------------------------------------------------

with right:
    st.subheader("Checks")
    errors = [f for f in flags if f.severity == "error"]
    warnings = [f for f in flags if f.severity == "warning"]
    if not flags:
        st.success("All clear: insurance verified and required fields present.")
    for f in errors:
        st.error(f.message, icon="🛑")
    for f in warnings:
        st.warning(f.message, icon="⚠️")

    st.subheader("Front desk summary")
    st.code(front_desk_summary(edited, flags), language=None, wrap_lines=True)
    st.caption("Use the copy icon in the top-right of the box.")
