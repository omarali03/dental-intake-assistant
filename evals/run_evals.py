"""Run extraction + validation on every sample form and score against the answer key.

Usage (from the project root):
    python evals/run_evals.py                 # default prompt
    python evals/run_evals.py --prompt v1 --set challenge

Writes evals/results/<timestamp>_<set>_<prompt>.json and .md
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from extract import DEFAULT_PROMPT, MODEL, PROMPTS, extract_intake, read_form  # noqa: E402
from schema import PatientIntake  # noqa: E402
from validate import load_plans, normalize_id, normalize_name, validate_intake  # noqa: E402

SETS = {"standard": ROOT / "data", "challenge": ROOT / "data" / "challenge"}
RESULTS_DIR = ROOT / "evals" / "results"


# --- field comparison -------------------------------------------------------
# Lenient on formatting, strict on content.

NEGATIONS = {"no", "not", "never", "none", "denies", "stopped"}
SIDES = {"left", "right", "upper", "lower"}
FILLER = {"a", "an", "and", "the", "of", "on", "for", "to", "with", "when", "in", "from"}


def _words(value) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (value or "").lower()))


def _item_matches(expected: str, got: str) -> bool:
    # 'Lisinopril' matches 'Lisinopril 10mg daily', but not 'not Lisinopril'.
    return _words(expected) <= _words(got) and not _words(got) & NEGATIONS


def _lists_match(expected: list, got: list) -> bool:
    # One-to-one: every expected item uses up a different extracted item.
    remaining = list(got)
    for item in expected:
        match = next((g for g in remaining if _item_matches(item, g)), None)
        if match is None:
            return False
        remaining.remove(match)
    return not remaining


def _share_found(words: set, pool: set) -> float:
    """Share of words present in pool, allowing small spelling changes."""
    found = sum(any(fuzz.ratio(w, p) >= 80 for p in pool) for w in words)
    return found / len(words) if words else 0.0


def _reason_matches(expected: str, got: str, form_text: str) -> bool:
    exp, out = _words(expected) - FILLER, _words(got) - FILLER
    return (exp & SIDES == out & SIDES                        # same location
            and _share_found(exp, out) >= 0.6                 # covers the reason
            and _share_found(out, _words(form_text)) >= 0.8)  # nothing invented


def field_correct(field: str, expected, got, form_text: str) -> bool:
    if field in ("allergies", "medications"):
        return _lists_match(expected, got)
    if expected is None or got is None:
        return expected is None and not (got or "").strip()
    if field == "phone":
        return re.sub(r"\D", "", got) in (expected, "1" + expected)
    if field in ("member_id", "group_number"):
        return normalize_id(got) == normalize_id(expected)
    if field == "full_name":
        return normalize_name(got) == normalize_name(expected)
    if field == "reason_for_visit":
        return _reason_matches(expected, got, form_text)
    return got.strip().lower() == expected.strip().lower()


# --- run ----------------------------------------------------------------------

def run(prompt_version: str, form_set: str) -> dict:
    answer_key = json.loads((SETS[form_set] / "answer_key.json").read_text())
    plans = load_plans()
    fields = PatientIntake.field_names()

    per_form = []
    for item in answer_key:
        path = SETS[form_set] / "forms" / item["form"]
        text = read_form(path.name, path.read_bytes())
        start = time.perf_counter()
        try:
            intake = extract_intake(text, prompt_version)
            error = None
        except Exception as exc:  # record and keep going
            intake, error = None, f"{type(exc).__name__}: {exc}"
        latency = time.perf_counter() - start

        if intake is None:
            per_form.append({"form": item["form"], "error": error, "latency_s": latency,
                             "field_results": {f: False for f in fields},
                             "flags": [], "expected_flags": item["expected_flags"],
                             "is_broken": item["is_broken"]})
            print(f"{item['form']}: ERROR {error}")
            continue

        flags = validate_intake(intake, plans)
        extracted = intake.model_dump()
        field_results = {f: field_correct(f, item["expected_fields"][f], extracted[f], text) for f in fields}
        per_form.append({
            "form": item["form"], "error": None, "latency_s": round(latency, 2),
            "field_results": field_results,
            "extracted": extracted, "expected": item["expected_fields"],
            "flags": [f.code for f in flags],
            "flag_messages": [f"[{f.severity}] {f.message}" for f in flags],
            "expected_flags": item["expected_flags"], "is_broken": item["is_broken"],
        })
        n_ok = sum(field_results.values())
        print(f"{item['form']}: {n_ok}/{len(fields)} fields, flags={[f.code for f in flags]}, {latency:.1f}s")

    return dict(summarize(per_form, fields, prompt_version), form_set=form_set)


def summarize(per_form: list[dict], fields: list[str], prompt_version: str) -> dict:
    field_acc = {f: sum(r["field_results"][f] for r in per_form) / len(per_form) for f in fields}
    total_correct = sum(sum(r["field_results"].values()) for r in per_form)
    overall = total_correct / (len(per_form) * len(fields))

    # Flag-level precision/recall over rule codes. needs_review flags are excluded:
    # they reflect model confidence, not a fact about the form.
    tp = fp = fn = 0
    for r in per_form:
        got = {c for c in r["flags"] if not c.startswith("needs_review")}
        exp = set(r["expected_flags"])
        tp += len(got & exp)
        fp += len(got - exp)
        fn += len(exp - got)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0

    # Form-level: did we flag every broken form, and leave clean forms alone?
    def raised(r):
        return any(not c.startswith("needs_review") for c in r["flags"])
    broken = [r for r in per_form if r["is_broken"]]
    clean = [r for r in per_form if not r["is_broken"]]
    caught = sum(raised(r) for r in broken)
    false_alarms = sum(raised(r) for r in clean)
    review_flags = sum(c.startswith("needs_review") for r in per_form for c in r["flags"])

    failures = []
    for r in per_form:
        if r["error"]:
            failures.append({"form": r["form"], "type": "error", "detail": r["error"]})
            continue
        for f, ok in r["field_results"].items():
            if not ok:
                failures.append({"form": r["form"], "type": "field", "field": f,
                                 "expected": r["expected"][f], "got": r["extracted"][f]})
        got = {c for c in r["flags"] if not c.startswith("needs_review")}
        if got != set(r["expected_flags"]):
            failures.append({"form": r["form"], "type": "flags",
                             "expected": sorted(r["expected_flags"]), "got": sorted(got)})

    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "model": MODEL,
        "prompt_version": prompt_version,
        "n_forms": len(per_form),
        "overall_field_accuracy": round(overall, 4),
        "field_accuracy": {f: round(v, 4) for f, v in field_acc.items()},
        "flag_precision": round(precision, 4),
        "flag_recall": round(recall, 4),
        "broken_forms_caught": f"{caught}/{len(broken)}",
        "clean_forms_false_alarms": f"{false_alarms}/{len(clean)}",
        "needs_review_flags": review_flags,
        "avg_latency_s": round(sum(r["latency_s"] for r in per_form) / len(per_form), 2),
        "failures": failures,
        "per_form": per_form,
    }


def to_markdown(res: dict) -> str:
    lines = [
        f"# Eval run {res['timestamp']}",
        "",
        f"Model `{res['model']}`, prompt `{res['prompt_version']}`, {res['form_set']} set, {res['n_forms']} forms.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Overall field accuracy | {res['overall_field_accuracy']:.1%} |",
        f"| Flag precision | {res['flag_precision']:.1%} |",
        f"| Flag recall | {res['flag_recall']:.1%} |",
        f"| Broken forms caught | {res['broken_forms_caught']} |",
        f"| False alarms on clean forms | {res['clean_forms_false_alarms']} |",
        f"| Needs-review flags raised | {res['needs_review_flags']} |",
        f"| Avg latency per form | {res['avg_latency_s']}s |",
        "",
        "## Accuracy per field",
        "",
        "| Field | Accuracy |",
        "|---|---|",
    ]
    lines += [f"| {f} | {v:.0%} |" for f, v in res["field_accuracy"].items()]
    lines += ["", "## Failures", ""]
    if not res["failures"]:
        lines.append("None.")
    for f in res["failures"]:
        if f["type"] == "field":
            lines.append(f"- {f['form']} `{f['field']}`: expected `{f['expected']}`, got `{f['got']}`")
        elif f["type"] == "flags":
            lines.append(f"- {f['form']} flags: expected `{f['expected']}`, got `{f['got']}`")
        else:
            lines.append(f"- {f['form']} error: {f['detail']}")
    return "\n".join(lines) + "\n"


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", default=DEFAULT_PROMPT, choices=sorted(PROMPTS))
    parser.add_argument("--set", default="standard", choices=sorted(SETS))
    args = parser.parse_args()

    res = run(args.prompt, args.set)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now():%Y%m%d_%H%M%S}_{args.set}_{args.prompt}"
    (RESULTS_DIR / f"{stem}.json").write_text(json.dumps(res, indent=2))
    (RESULTS_DIR / f"{stem}.md").write_text(to_markdown(res))

    print()
    print(to_markdown(res).split("## Accuracy per field")[0])
    print(f"Saved evals/results/{stem}.json and .md")


if __name__ == "__main__":
    main()
