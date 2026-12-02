"""Generate synthetic dental intake forms, a mock insurer database, and an answer key.

Everything here is fake. No real patients, no real member IDs.

Run from the project root:
    python scripts/generate_data.py

Writes:
    data/insurance_plans.json
    data/forms/form_XX.txt  (or .pdf for a few forms)
    data/answer_key.json
"""

import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
FORMS = DATA / "forms"

# ---------------------------------------------------------------------------
# Mock insurer database: 19 members across 4 insurers.
# ---------------------------------------------------------------------------
PLANS = [
    # insurer,          member_id,       group,      name,               dob,          status,    coverage_end
    ("Delta Dental",    "DD483920175",   "DG-1042",  "Maria Gonzalez",   "1988-03-14", "active",  "2027-12-31"),
    ("Cigna Dental",    "U58201934",     "CG300417", "James O'Connor",   "1975-11-02", "active",  "2027-12-31"),
    ("MetLife Dental",  "ML-7730-2291",  "88410",    "Priya Raman",      "1992-07-21", "active",  "2027-06-30"),
    ("Guardian Dental", "GRD5509182",    "G-2201",   "Robert Chen",      "1960-01-30", "active",  "2027-12-31"),
    ("Delta Dental",    "DD771204563",   "DG-1042",  "Aisha Bello",      "2001-09-09", "active",  "2027-12-31"),
    ("Cigna Dental",    "U77120458",     "CG300417", "Thomas Whitaker",  "1983-05-17", "active",  "2027-12-31"),
    ("MetLife Dental",  "ML-4410-8823",  "88410",    "Elena Petrova",    "1979-12-25", "active",  "2027-06-30"),
    ("Guardian Dental", "GRD6620934",    "G-2201",   "Marcus Johnson",   "1995-04-03", "active",  "2027-12-31"),
    ("Delta Dental",    "DD220981746",   "DG-2290",  "Sofia Rossi",      "1968-08-11", "active",  "2027-12-31"),
    ("Cigna Dental",    "U90012876",     "CG118820", "Daniel Kim",       "2010-02-28", "active",  "2027-12-31"),
    ("MetLife Dental",  "ML-9902-1147",  "55120",    "Fatima Al-Sayed",  "1987-06-06", "active",  "2027-06-30"),
    ("Guardian Dental", "GRD7781203",    "G-4410",   "William Harris",   "1952-10-19", "active",  "2027-12-31"),
    ("Delta Dental",    "DD338840192",   "DG-2290",  "Grace Liu",        "1990-04-15", "active",  "2027-12-31"),
    ("Cigna Dental",    "U44019283",     "CG118820", "Henry Walsh",      "1971-03-08", "expired", "2025-12-31"),
    ("Delta Dental",    "DD615203948",   "DG-1042",  "Noah Patel",       "1985-07-04", "active",  "2027-12-31"),
    ("Guardian Dental", "GRD3301947",    "G-2201",   "Chloe Dubois",     "1993-02-14", "active",  "2027-12-31"),
    ("Cigna Dental",    "U66203391",     "CG300417", "Linda Tran",       "1962-05-30", "active",  "2027-12-31"),
    ("MetLife Dental",  "ML-6120-3378",  "55120",    "Isabella Moreno",  "1980-01-19", "active",  "2027-06-30"),
    # Status still says active, but coverage ended mid-2026 (stale record).
    ("Guardian Dental", "GRD8840215",    "G-4410",   "Ethan Brooks",     "1977-09-27", "active",  "2026-06-30"),
]

# ---------------------------------------------------------------------------
# Intake forms. Each entry: raw text, output format, ground truth, expected flags.
# Flags use the codes produced by validate.py (needs_review flags are excluded,
# since they depend on the model's self-reported confidence).
# ---------------------------------------------------------------------------
FORMS_SPEC = [
    # ----------------------------- CLEAN FORMS -----------------------------
    {
        "id": "form_01", "format": "txt",
        "text": """
            BRIGHTSMILE FAMILY DENTAL - NEW PATIENT INTAKE

            Patient Name: Maria Gonzalez
            Date of Birth: 03/14/1988
            Phone: (619) 555-0142
            Email: maria.gonzalez88@example.com

            INSURANCE
            Carrier: Delta Dental
            Member ID: DD483920175
            Group #: DG-1042

            Allergies: seasonal pollen
            Current Medications: none
            Reason for visit: routine cleaning and checkup
        """,
        "truth": {
            "full_name": "Maria Gonzalez", "date_of_birth": "1988-03-14",
            "phone": "6195550142", "email": "maria.gonzalez88@example.com",
            "insurer": "Delta Dental", "member_id": "DD483920175", "group_number": "DG-1042",
            "allergies": ["seasonal pollen"], "medications": [],
            "reason_for_visit": "routine cleaning and checkup",
        },
        "flags": [],
    },
    {
        "id": "form_02", "format": "txt",
        "text": """
            Intake form -- please print clearly

            Reason for Visit ..... tooth pain lower left, started last week
            Insurence co: CIGNA DENTAL
            Subscriber ID: U58201934     Grp: CG300417

            Name (Last, First): O'Connor, James
            DOB: Nov 2 1975
            Cell: 858.555.0199
            E-mail: joconnor@example.net

            Meds: Lisinopril 10mg daily, atorvastatin
            Allergies: NKDA
        """,
        "truth": {
            "full_name": "James O'Connor", "date_of_birth": "1975-11-02",
            "phone": "8585550199", "email": "joconnor@example.net",
            "insurer": "Cigna Dental", "member_id": "U58201934", "group_number": "CG300417",
            "allergies": [], "medications": ["Lisinopril", "atorvastatin"],
            "reason_for_visit": "tooth pain lower left",
        },
        "flags": [],
    },
    {
        "id": "form_03", "format": "pdf",
        "text": """
            PACIFIC COAST DENTAL GROUP
            Patient Registration

            Full name: Priya Raman
            Birthdate: 21 July 1992
            Contact number: +1 (760) 555-0177
            Email address: priya.raman@example.org

            Dental insurance: MetLife Dental
            ID no.: ML-7730-2291
            Group no.: 88410

            Medical history / allergies: allergic to shellfish
            Medications: Zyrtec as needed
            Visit reason: wants teeth whitening consult + cleaning
        """,
        "truth": {
            "full_name": "Priya Raman", "date_of_birth": "1992-07-21",
            "phone": "7605550177", "email": "priya.raman@example.org",
            "insurer": "MetLife Dental", "member_id": "ML-7730-2291", "group_number": "88410",
            "allergies": ["shellfish"], "medications": ["Zyrtec"],
            "reason_for_visit": "teeth whitening consult and cleaning",
        },
        "flags": [],
    },
    {
        "id": "form_04", "format": "txt",
        "text": """
            PATIENT INFORMATION
            Robert Chen    DOB 1960-01-30    ph 619-555-0110
            email: rchen.1960@example.com

            Insurance -> Guardian Dental / member GRD5509182 / group G-2201

            Notes from patient: I take metformin twice a day and a baby aspirin.
            No allergies.
            Here because a crown came loose on upper right.
        """,
        "truth": {
            "full_name": "Robert Chen", "date_of_birth": "1960-01-30",
            "phone": "6195550110", "email": "rchen.1960@example.com",
            "insurer": "Guardian Dental", "member_id": "GRD5509182", "group_number": "G-2201",
            "allergies": [], "medications": ["metformin", "aspirin"],
            "reason_for_visit": "loose crown upper right",
        },
        "flags": [],
    },
    {
        "id": "form_05", "format": "txt",
        "text": """
            New Patient Form

            Email: aisha.bello@example.com
            Phone: 6195550123
            Patient: Aisha Bello
            D.O.B.: 9/9/2001

            Primary dental plan: delta dental
            Member Number: DD 771 204 563
            Group Number: DG-1042

            Allergies: cats (not meds)
            Medications: birth control pill
            Why are you here today? wisdom tooth evaluation
        """,
        "truth": {
            "full_name": "Aisha Bello", "date_of_birth": "2001-09-09",
            "phone": "6195550123", "email": "aisha.bello@example.com",
            "insurer": "Delta Dental", "member_id": "DD771204563", "group_number": "DG-1042",
            "allergies": ["cats"], "medications": ["birth control pill"],
            "reason_for_visit": "wisdom tooth evaluation",
        },
        "flags": [],
    },
    {
        "id": "form_06", "format": "txt",
        "text": """
            ===== INTAKE =====
            name......Thomas Whitaker
            dob.......05-17-1983
            phone.....(442) 555-0188
            email.....t.whitaker@example.com
            ins.......Cigna Dental
            member....U77120458
            group.....CG300417
            allergy...none
            meds......none
            reason....6 month cleaning, gums bleed a little when brushing
        """,
        "truth": {
            "full_name": "Thomas Whitaker", "date_of_birth": "1983-05-17",
            "phone": "4425550188", "email": "t.whitaker@example.com",
            "insurer": "Cigna Dental", "member_id": "U77120458", "group_number": "CG300417",
            "allergies": [], "medications": [],
            "reason_for_visit": "6 month cleaning, bleeding gums when brushing",
        },
        "flags": [],
    },
    {
        "id": "form_07", "format": "txt",
        "text": """
            Patient intake - Elena Petrova

            Born: December 25th, 1979
            Phone (home): 760 555 0134
            Email: elena.p@example.com

            Insurance carrier: MetLife Dental, ID ML-4410-8823, group 88410

            Anything else we should know?
            I'm on levothyroxine every morning. Very nervous about dental work,
            would like to discuss sedation options. Mild hay fever in spring.

            Visit: chipped front tooth
        """,
        "truth": {
            "full_name": "Elena Petrova", "date_of_birth": "1979-12-25",
            "phone": "7605550134", "email": "elena.p@example.com",
            "insurer": "MetLife Dental", "member_id": "ML-4410-8823", "group_number": "88410",
            "allergies": ["hay fever"], "medications": ["levothyroxine"],
            "reason_for_visit": "chipped front tooth",
        },
        "flags": [],
    },
    {
        "id": "form_08", "format": "pdf",
        "text": """
            SUNRISE DENTAL - Patient Intake Questionnaire

            Patient Name: Marcus Johnson
            Date of Birth: April 3, 1995
            Mobile: 619-555-0166
            Email: marcus.j95@example.com

            Insurance Company: Guardian Dental
            Policy / Member ID: GRD6620934
            Group: G-2201

            Do you have any allergies? No
            List medications: albuterol inhaler (asthma)
            Chief complaint: sensitivity to cold on the right side
        """,
        "truth": {
            "full_name": "Marcus Johnson", "date_of_birth": "1995-04-03",
            "phone": "6195550166", "email": "marcus.j95@example.com",
            "insurer": "Guardian Dental", "member_id": "GRD6620934", "group_number": "G-2201",
            "allergies": [], "medications": ["albuterol"],
            "reason_for_visit": "cold sensitivity on the right side",
        },
        "flags": [],
    },
    {
        "id": "form_09", "format": "txt",
        "text": """
            Sofia Rossi
            sofia.rossi68@example.com | 858-555-0102

            dob: 11.08.1968 (day.month.year)

            Insurance
              Delta Dental
              Member: DD220981746
              Group: DG-2290

            allergies - sulfa drugs give me a rash
            medications - none currently
            reason - dentures feel loose, want a refit
        """,
        "truth": {
            "full_name": "Sofia Rossi", "date_of_birth": "1968-08-11",
            "phone": "8585550102", "email": "sofia.rossi68@example.com",
            "insurer": "Delta Dental", "member_id": "DD220981746", "group_number": "DG-2290",
            "allergies": ["sulfa drugs"], "medications": [],
            "reason_for_visit": "loose dentures refit",
        },
        "flags": [],
    },
    {
        "id": "form_10", "format": "txt",
        "text": """
            MINOR PATIENT INTAKE (completed by parent/guardian)

            Child's name: Daniel Kim
            Child's DOB: 2/28/2010
            Parent/guardian: Susan Kim
            Best phone: (619) 555-0155
            Parent email: susan.kim@example.com

            Insurance (subscriber is parent): Cigna Dental
            Member ID: U90012876
            Group: CG118820

            Allergies: none
            Meds: ADHD medication (Concerta) on school days
            Reason: braces consultation
        """,
        "truth": {
            "full_name": "Daniel Kim", "date_of_birth": "2010-02-28",
            "phone": "6195550155", "email": "susan.kim@example.com",
            "insurer": "Cigna Dental", "member_id": "U90012876", "group_number": "CG118820",
            "allergies": [], "medications": ["Concerta"],
            "reason_for_visit": "braces consultation",
        },
        "flags": [],
    },
    {
        "id": "form_11", "format": "txt",
        "text": """
            Patient: Fatima Al-Sayed
            Phone: 442-555-0127
            Insurance: MetLife Dental
            Group No: 55120
            ID: ML-9902-1147
            DOB: 06/06/1987
            Email: fatima.alsayed@example.com
            Allergies: none known
            Medications: prenatal vitamins (I'm 5 months pregnant)
            Reason: gums swollen and tender
        """,
        "truth": {
            "full_name": "Fatima Al-Sayed", "date_of_birth": "1987-06-06",
            "phone": "4425550127", "email": "fatima.alsayed@example.com",
            "insurer": "MetLife Dental", "member_id": "ML-9902-1147", "group_number": "55120",
            "allergies": [], "medications": ["prenatal vitamins"],
            "reason_for_visit": "swollen tender gums",
        },
        "flags": [],
    },
    {
        "id": "form_12", "format": "txt",
        "text": """
            NEW PT
            Name: William "Bill" Harris
            Birth date: Oct 19, 1952
            Tel: 760.555.0193
            No email

            Ins: Guardian Dental   Mbr#: GRD7781203   Grp#: G-4410

            Hx: high blood pressure - amlodipine 5 mg. Also takes warfarin
            (blood thinner) since heart valve surgery.
            Allergies: N/A
            Here for: extraction of cracked molar
        """,
        "truth": {
            "full_name": "William Harris", "date_of_birth": "1952-10-19",
            "phone": "7605550193", "email": None,
            "insurer": "Guardian Dental", "member_id": "GRD7781203", "group_number": "G-4410",
            "allergies": [], "medications": ["amlodipine", "warfarin"],
            "reason_for_visit": "extraction of cracked molar",
        },
        "flags": [],
    },
    # ----------------------------- BROKEN FORMS ----------------------------
    {
        # Missing DOB.
        "id": "form_13", "format": "txt",
        "text": """
            Patient Intake

            Name: Grace Liu
            Date of Birth:
            Phone: (858) 555-0171
            Email: grace.liu@example.com

            Insurance: Delta Dental
            Member ID: DD338840192
            Group: DG-2290

            Allergies: none
            Medications: none
            Reason for visit: cleaning
        """,
        "truth": {
            "full_name": "Grace Liu", "date_of_birth": None,
            "phone": "8585550171", "email": "grace.liu@example.com",
            "insurer": "Delta Dental", "member_id": "DD338840192", "group_number": "DG-2290",
            "allergies": [], "medications": [],
            "reason_for_visit": "cleaning",
        },
        "flags": ["missing_required:date_of_birth"],
    },
    {
        # Plan expired in the insurer database.
        "id": "form_14", "format": "txt",
        "text": """
            INTAKE FORM

            Henry Walsh
            DOB 3/8/1971
            phone 619 555 0148
            hwalsh@example.com

            insurance: Cigna Dental   member id: U44019283   group: CG118820

            allergies: none
            meds: omeprazole
            reason: filling fell out
        """,
        "truth": {
            "full_name": "Henry Walsh", "date_of_birth": "1971-03-08",
            "phone": "6195550148", "email": "hwalsh@example.com",
            "insurer": "Cigna Dental", "member_id": "U44019283", "group_number": "CG118820",
            "allergies": [], "medications": ["omeprazole"],
            "reason_for_visit": "filling fell out",
        },
        "flags": ["plan_expired"],
    },
    {
        # Member ID not in the database.
        "id": "form_15", "format": "pdf",
        "text": """
            HARBORVIEW DENTAL - Patient Intake

            Name: Olivia Martin
            Date of birth: 1999-11-23
            Phone: 619-555-0119
            Email: olivia.martin@example.com

            Insurance: MetLife Dental
            Member ID: ML-5555-0000
            Group: 88410

            Allergies: none
            Medications: none
            Reason for visit: second opinion on a root canal
        """,
        "truth": {
            "full_name": "Olivia Martin", "date_of_birth": "1999-11-23",
            "phone": "6195550119", "email": "olivia.martin@example.com",
            "insurer": "MetLife Dental", "member_id": "ML-5555-0000", "group_number": "88410",
            "allergies": [], "medications": [],
            "reason_for_visit": "second opinion on root canal",
        },
        "flags": ["member_not_found"],
    },
    {
        # Insurer name misspelled.
        "id": "form_16", "format": "txt",
        "text": """
            Patient name: Noah Patel
            DOB: July 4 1985
            Phone: (760) 555-0186
            Email: noah.patel@example.com

            Insurance: Delta Dentl
            Member ID: DD615203948
            Group: DG-1042

            Allergies: peanuts
            Medications: none
            Reason: broken tooth from a fall while biking
        """,
        "truth": {
            "full_name": "Noah Patel", "date_of_birth": "1985-07-04",
            "phone": "7605550186", "email": "noah.patel@example.com",
            "insurer": "Delta Dentl", "member_id": "DD615203948", "group_number": "DG-1042",
            "allergies": ["peanuts"], "medications": [],
            "reason_for_visit": "broken tooth from a fall",
        },
        "flags": ["insurer_fuzzy_match"],
    },
    {
        # Missing group number.
        "id": "form_17", "format": "txt",
        "text": """
            New patient - Chloe Dubois
            Date of birth: 14/02/1993
            Phone: 858 555 0161
            Email: chloe.dubois@example.com

            Insurance: Guardian Dental
            Member ID: GRD3301947
            Group number: (don't know, will bring card next time)

            Allergies: none
            Medications: sertraline 50mg
            Reason: teeth grinding at night, jaw pain
        """,
        "truth": {
            "full_name": "Chloe Dubois", "date_of_birth": "1993-02-14",
            "phone": "8585550161", "email": "chloe.dubois@example.com",
            "insurer": "Guardian Dental", "member_id": "GRD3301947", "group_number": None,
            "allergies": [], "medications": ["sertraline"],
            "reason_for_visit": "teeth grinding and jaw pain",
        },
        "flags": ["missing_required:group_number"],
    },
    {
        # Conflicting info: member ID belongs to a different person (spouse).
        "id": "form_18", "format": "txt",
        "text": """
            PATIENT INTAKE

            Name: Kevin Tran
            DOB: 10/10/1990
            Phone: 619-555-0137
            Email: kevin.tran@example.com

            Insurance: Cigna Dental
            Member ID: U66203391
            Group: CG300417

            Allergies: none
            Medications: none
            Reason: cleaning + x-rays
        """,
        "truth": {
            "full_name": "Kevin Tran", "date_of_birth": "1990-10-10",
            "phone": "6195550137", "email": "kevin.tran@example.com",
            "insurer": "Cigna Dental", "member_id": "U66203391", "group_number": "CG300417",
            "allergies": [], "medications": [],
            "reason_for_visit": "cleaning and x-rays",
        },
        "flags": ["name_mismatch", "dob_mismatch"],
    },
    {
        # Allergy hidden in free-text notes; the allergy field itself says none.
        "id": "form_19", "format": "pdf",
        "text": """
            Patient Intake Form

            Name: Isabella Moreno
            DOB: 01/19/1980
            Phone: (442) 555-0145
            Email: isabella.moreno@example.com

            Insurance: MetLife Dental
            Member ID: ML-6120-3378
            Group: 55120

            Allergies: none that I know of
            Medications: none

            Additional notes: Last time I had an infection the doctor gave me
            penicillin and I broke out in hives, so they switched me to
            something else. Reason I'm coming in: abscess / swelling near
            back tooth.
        """,
        "truth": {
            "full_name": "Isabella Moreno", "date_of_birth": "1980-01-19",
            "phone": "4425550145", "email": "isabella.moreno@example.com",
            "insurer": "MetLife Dental", "member_id": "ML-6120-3378", "group_number": "55120",
            "allergies": ["penicillin"], "medications": [],
            "reason_for_visit": "abscess swelling near back tooth",
        },
        "flags": ["critical_allergy"],
    },
    {
        # Plan status says active but coverage end date has passed.
        "id": "form_20", "format": "txt",
        "text": """
            Intake

            Ethan Brooks, born 9/27/1977
            Phone 760-555-0108, email ethan.brooks@example.com
            Guardian Dental - Member GRD8840215 - Group G-4410
            Allergies: none. Meds: none.
            Reason: regular checkup, haven't been in 2 years
        """,
        "truth": {
            "full_name": "Ethan Brooks", "date_of_birth": "1977-09-27",
            "phone": "7605550108", "email": "ethan.brooks@example.com",
            "insurer": "Guardian Dental", "member_id": "GRD8840215", "group_number": "G-4410",
            "allergies": [], "medications": [],
            "reason_for_visit": "regular checkup",
        },
        "flags": ["coverage_ended"],
    },
]


def write_pdf(path: Path, text: str) -> None:
    """Render plain text to a simple one-page PDF (like a printed form)."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFont("Helvetica", 11)
    y = 740
    for line in text.splitlines():
        c.drawString(60, y, line)
        y -= 16
    c.save()


def main() -> None:
    FORMS.mkdir(parents=True, exist_ok=True)
    for old in FORMS.glob("form_*"):
        old.unlink()

    plans = [
        {
            "insurer": insurer, "member_id": member_id, "group_number": group,
            "patient_name": name, "date_of_birth": dob,
            "plan_status": status, "coverage_end_date": end,
        }
        for insurer, member_id, group, name, dob, status, end in PLANS
    ]
    (DATA / "insurance_plans.json").write_text(json.dumps(plans, indent=2))

    answer_key = []
    for spec in FORMS_SPEC:
        text = textwrap.dedent(spec["text"]).strip() + "\n"
        filename = f"{spec['id']}.{spec['format']}"
        if spec["format"] == "pdf":
            write_pdf(FORMS / filename, text)
        else:
            (FORMS / filename).write_text(text)
        answer_key.append({
            "form": filename,
            "is_broken": bool(spec["flags"]),
            "expected_fields": spec["truth"],
            "expected_flags": spec["flags"],
        })
    (DATA / "answer_key.json").write_text(json.dumps(answer_key, indent=2))

    n_broken = sum(a["is_broken"] for a in answer_key)
    print(f"Wrote {len(plans)} plan records, {len(answer_key)} forms "
          f"({len(answer_key) - n_broken} clean, {n_broken} broken).")


if __name__ == "__main__":
    main()
