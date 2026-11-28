"""
portal_to_json.py - turn the IITB ASC portal "Performance Summary" print (Ctrl+P -> Save as PDF)
into a JSON file that the BTech Degree Planner can import (header -> Import JSON).

Usage:
    pip install pdfplumber
    python portal_to_json.py Transcript.pdf                 # writes degree_plan.json next to the PDF
    python portal_to_json.py Transcript.pdf my_plan         # writes my_plan.json next to the PDF
    python portal_to_json.py Transcript.pdf -o my_plan.json # same, using -o

Privacy: runs entirely on your computer, makes no network calls. Everything above the first
"Year/Semester:" heading (name, roll number, category, summary table) is ignored and never
written to the output. Only code, name, credits, grade, semester and tag are kept.

Rules:
  - Summer terms are ignored; remaining terms are numbered oldest-first as Sem 1..10.
  - Rows with grade PP / NP, audit rows (Credit/Audit = N), and rows with grades the planner
    doesn't know (e.g. FR, DX, II) are skipped and listed in the summary.
  - "Not allotted" -> Ungraded.
  - Credit rules (min/max per category) are the planner's defaults; edit them in Settings after import.
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    import pdfplumber
except ImportError:
    sys.exit("pdfplumber is not installed. Run:  pip install pdfplumber")

MAX_SEM = 10

# Same defaults as the planner's DEFAULT_PROFILE
DEFAULT_PROFILE = {
    "deptElective": {"min": 30, "max": 32},
    "instElective": {"min": 12, "max": 14},
    "hasmed": {"min": 12, "max": 14},
    "flexible": {"min": 30, "max": 32},
    "minor1": {"min": 30, "max": 32},
    "minor2": {"min": 30, "max": 32},
    "honors": {"min": 24, "max": 24},
}

TAG_MAP = {
    "core course": "Core course",
    "minor": "Minor 1",
    "stem elective": "Institute elective",
    "additional learning": "ALC",
    "honors core": "Honors",
    "honours core": "Honors",
    "department elective": "Department elective",
    "institute elective": "Institute elective",
    "hasmed elective": "HASMED elective",
    "flexible elective": "Flexible elective",
}
FALLBACK_TAG = "Flexible elective"

PLANNER_GRADES = {"AA", "AP", "AB", "BB", "BC", "CC", "CD", "DD"}
SKIP_GRADES = {"PP", "NP"}
# Words that can appear in the Grade column (anything else to the right of credits is the Tag)
GRADE_WORDS = PLANNER_GRADES | SKIP_GRADES | {"FR", "FF", "DX", "II", "AU", "XX", "NOT", "ALLOTTED"}

SEM_RE = re.compile(r"(\d{4})-\d{2}/(Autumn|Spring|Summer)", re.I)
CREDITS_RE = re.compile(r"^\d+(\.\d+)?$")
ROW_BAND = 10  # wrapped Tag/Grade text sits ~6pt above/below its row


def read_words(pdf_path):
    """All words in reading order as (page, top, x0, text)."""
    words = []
    with pdfplumber.open(pdf_path) as pdf:
        for pi, page in enumerate(pdf.pages):
            for w in page.extract_words():
                words.append((pi, round(w["top"], 1), w["x0"], w["text"]))
    words.sort(key=lambda w: (w[0], w[1], w[2]))
    return words


def split_code(tokens):
    """Leading tokens that form the course code, e.g. ['EE','224','(S1)'] -> 'EE224'. Returns (code, n_used)."""
    parts = []
    for t in tokens:
        if not parts and re.fullmatch(r"[A-Z]{2,5}\d{2,4}[A-Z]?", t):   # CS6013, NOCS02
            parts.append(t)
        elif not parts and re.fullmatch(r"[A-Z]{2,5}", t):              # EE
            parts.append(t)
        elif len(parts) == 1 and re.fullmatch(r"[A-Z]{2,5}", parts[0]) and re.fullmatch(r"\d{3,4}[A-Z]?", t):
            parts.append(t)                                              # EE + 224
        elif parts and re.fullmatch(r"\([A-Z0-9]+\)", t):                # (S1), (M) - section tag, dropped
            return "".join(parts), len(parts) + 1
        else:
            break
    return "".join(parts), len(parts)


def parse(pdf_path):
    words = read_words(pdf_path)

    # 1. Drop everything before the first "Year/Semester:" heading (personal info + summary table)
    start = next((i for i, w in enumerate(words) if w[3].startswith("Year/Semester")), None)
    if start is None:
        sys.exit("No 'Year/Semester:' headings found - is this the portal's Performance Summary print?")
    words = words[start:]

    # 2. Walk words in order: semester headings switch the current term; credits values anchor rows
    terms, rows = [], []
    current = None
    for i, (pg, top, x0, text) in enumerate(words):
        m = SEM_RE.search(text)
        if m and i > 0 and words[i - 1][3].startswith("Year/Semester"):
            current = {"label": m.group(0), "year": int(m.group(1)), "season": m.group(2).title()}
            terms.append(current)
        elif current and x0 > 400 and CREDITS_RE.match(text):
            rows.append({"page": pg, "top": top, "credits_x": x0, "credits": float(text),
                         "term": current, "words": []})

    # 3. Give every word to the nearest row (same page, within the row band)
    for pg, top, x0, text in words:
        best = min((r for r in rows if r["page"] == pg), key=lambda r: abs(r["top"] - top), default=None)
        if best and abs(best["top"] - top) <= ROW_BAND:
            best["words"].append((top, x0, text))

    # 4. Number non-summer terms oldest-first
    season_order = {"Autumn": 0, "Spring": 1, "Summer": 2}
    regular = sorted({(t["year"], t["season"]) for t in terms if t["season"] != "Summer"},
                     key=lambda k: (k[0], season_order[k[1]]))
    if len(regular) > MAX_SEM:
        sys.exit(f"Found {len(regular)} semesters; the planner supports at most {MAX_SEM}.")
    sem_no = {k: n + 1 for n, k in enumerate(regular)}

    # 5. Turn each row into a course
    courses, skipped, unknown_tags = [], [], set()
    for r in rows:
        left = [w for w in r["words"] if w[1] < r["credits_x"]]
        right = [w for w in r["words"] if w[1] > r["credits_x"] + 1]
        line = sorted((w for w in left if abs(w[0] - r["top"]) < 1), key=lambda w: w[1])
        code, used = split_code([w[2] for w in line])
        name = " ".join(w[2] for w in line[used:])

        # Credit/Audit is the right-most single letter on the row line
        audit_w = max((w for w in right if abs(w[0] - r["top"]) < 1 and w[2] in ("C", "N")),
                      key=lambda w: w[1], default=None)
        rest = sorted((w for w in right if w is not audit_w), key=lambda w: (w[0], w[1]))
        grade_words = [w[2] for w in rest if w[2].upper() in GRADE_WORDS]
        tag_words = [w[2] for w in rest if w[2].upper() not in GRADE_WORDS]
        grade = " ".join(grade_words)
        portal_tag = " ".join(tag_words)
        audit = audit_w[2] if audit_w else "?"
        term = r["term"]
        label = f"{code or '?'} ({term['label']})"

        if term["season"] == "Summer":
            skipped.append(f"{label}: summer term"); continue
        if grade in SKIP_GRADES:
            skipped.append(f"{label}: grade {grade}"); continue
        if audit == "N":
            skipped.append(f"{label}: audit (Credit/Audit = N)"); continue
        if grade.lower() == "not allotted":
            grade = "Ungraded"
        elif grade not in PLANNER_GRADES:
            skipped.append(f"{label}: unsupported grade '{grade or '?'}'"); continue
        if not code:
            skipped.append(f"row on page {r['page'] + 1}: could not read course code"); continue

        tag = TAG_MAP.get(portal_tag.lower())
        if tag is None:
            unknown_tags.add(portal_tag)
            tag = FALLBACK_TAG
        courses.append({
            "code": code,
            "name": name,
            "credits": r["credits"],
            "grade": grade,
            "sem": sem_no[(term["year"], term["season"])],
            "tag": tag,
        })

    courses.sort(key=lambda c: (c["sem"], c["code"]))
    return courses, skipped, unknown_tags, len(regular)


def main():
    ap = argparse.ArgumentParser(description="Convert the IITB portal transcript PDF to Degree Planner JSON.")
    ap.add_argument("pdf", help="PDF saved from the portal's Performance Summary page")
    ap.add_argument("name", nargs="?", help="output JSON name/path, e.g. my_plan or my_plan.json "
                                            "(default: degree_plan.json next to the PDF)")
    ap.add_argument("-o", "--output", help="same as the second argument")
    args = ap.parse_args()

    pdf_path = Path(args.pdf)
    if not pdf_path.is_file():
        sys.exit(f"File not found: {pdf_path}")
    if args.name and args.output and args.name != args.output:
        sys.exit("Give the output name either as the second argument or with -o, not both.")
    out_name = args.output or args.name
    if out_name:
        out_path = Path(out_name)
        if out_path.suffix.lower() != ".json":
            out_path = out_path.with_name(out_path.name + ".json")
        if not out_path.is_absolute() and out_path.parent == Path("."):
            out_path = pdf_path.with_name(out_path.name)  # bare name -> next to the PDF
    else:
        out_path = pdf_path.with_name("degree_plan.json")

    courses, skipped, unknown_tags, n_sems = parse(pdf_path)

    out_path.write_text(json.dumps({"version": 1, "profile": DEFAULT_PROFILE, "courses": courses}, indent=2, ensure_ascii=False),
                        encoding="utf-8")

    print(f"Wrote {out_path}")
    print(f"  {len(courses)} courses across {n_sems} semesters, {sum(c['credits'] for c in courses):g} credits")
    print(f"  skipped {len(skipped)}:")
    for s in skipped:
        print(f"    - {s}")
    if unknown_tags:
        print(f"  unknown tags imported as '{FALLBACK_TAG}' (fix in the planner): {', '.join(sorted(unknown_tags))}")
    print("Next: open the planner -> Import JSON -> pick this file. Credit rules are defaults; adjust in Settings.")


if __name__ == "__main__":
    main()
