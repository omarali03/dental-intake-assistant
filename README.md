# 🦷 Dental Intake Assistant

Reads a messy dental intake form, checks the patient's insurance, and tells the front desk what needs fixing.
**All patient data here is fake.**

## The problem

Front desk staff spend hours retyping intake forms and checking insurance by hand. A missed allergy or an expired plan can be costly.

## The solution

1. Staff upload a form (text or PDF).
2. Claude pulls out 10 fields, such as name, birth date, and member ID.
3. Fixed rules check those fields against a mock insurance database.
4. Staff correct anything wrong. The checks rerun after each edit.
5. Staff copy a short summary.

```mermaid
flowchart LR
    A[Form: text or PDF] --> B[Read text: pypdf]
    B --> C[Extract fields: Claude]
    C --> D[Check format: Pydantic]
    D --> E[Check insurance: fixed rules]
    P[(Mock insurance plans)] --> E
    E --> F[Staff review and edit]
    F -->|each edit| E
    F --> G[Front desk summary]
```

## Why the LLM only extracts

| Job | Done by | Why |
|---|---|---|
| Read messy text | LLM | Forms vary too much for fixed rules |
| Decide if insurance is valid | Rules | Same input always gives the same answer |
| Explain a problem | Rules | Every flag traces back to one line of code |
| Make the final call | Staff | People stay in control |

## Eval results

There are two test sets, both scored with the same strict grader:

- **Standard:** 20 forms (12 clean, 8 broken).
- **Challenge:** 10 harder forms, such as two birth dates or instructions hidden in the form.

### Before vs after (challenge set)

Each prompt ran 3 times. All 3 runs gave the same scores.

| Measure | v1 (before) | v2 | v3 (after) |
|---|---|---|---|
| Field accuracy | 99% | 97% | **100%** |
| Flag precision (flags that were right) | 100% | 62.5% | **100%** |
| Flag recall (problems that were caught) | 80% | 100% | **100%** |
| Broken forms caught | 4/5 | 5/5 | **5/5** |
| False alarms on clean forms | 0/5 | 1/5 | **0/5** |
| Average time per form | 2.0s | 2.0s | 2.1s |

### Standard set (one run per prompt)

v1, v2, and v3 all scored 100% on every field and every flag: 8/8 broken forms caught, 0/12 false alarms, about 2 seconds per form.

### What changed

- **v1:** when a form had two birth dates, the model picked one.
- **v2:** told it to leave contradictions blank. That fixed v1's problem, but it then left insurance blank when a form listed both medical and dental plans.
- **v3:** explained that medical and dental plans are not a contradiction.
- **The grader changed too:** the first one accepted 8 of 9 deliberately wrong answers, so it was made stricter. Its only run is kept in `evals/results/old_grader/`.

### How far to trust these numbers

- The prompt was tuned on the challenge set, so 100% there is **not** a prediction for new forms.
- The gain from v1 to v3 comes from one form out of 10.
- The forms were written by the same process that built the app. Real forms will be messier.

## Privacy

This uses synthetic data only. Do not upload real patient information. Real use would need HIPAA-compliant hosting, a BAA (a legal privacy agreement) with the LLM provider, and audit logs.

## Limits and next steps

- Scanned or handwritten forms need OCR (turning images into text).
- Insurance data is a mock file. Next: real eligibility APIs.
- Connect to practice software such as Dentrix or Open Dental.
- Add logins.
- Dates like 03/04/1990 are read US-style (month first).
- The serious-allergy check is a short keyword list, not medical advice.

## Run locally

Needs Python 3.11 or newer.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # then put your key in .env
streamlit run app.py
```

Other commands:

```bash
python scripts/generate_data.py                       # rebuild the 20 forms
python scripts/generate_challenge.py                  # rebuild the 10 harder forms
python evals/run_evals.py --prompt v3 --set standard  # or: --set challenge
```

## Deploy to Streamlit Community Cloud

1. Push this folder to its own GitHub repo.
2. At share.streamlit.io, create an app from that repo with `app.py` as the main file.
3. In Advanced settings, pick Python 3.12 and add this secret: `ANTHROPIC_API_KEY = "your-key"`
4. Deploy. Set a spending limit on the key, because anyone with the link can use it.
