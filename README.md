# BTech Degree Planner

A single-page planner to track your courses, CPI and credit requirements, and to try "what-if" scenarios. Runs entirely in your browser.

## Quick start

1. Open `index.html` in a browser (needs internet the first time to load React/Tailwind from a CDN).
2. Set your credit rules (min/max per category), or import a JSON.
3. Add courses, or import them from the portal (below).

Your data is saved in the browser's local storage on this device. Use **Export** (↓ icon) to back it up as JSON.

## Import from the IITB portal

1. On the ASC portal, open **Performance Summary** → `Ctrl+P` → **Save as PDF**.
2. Convert it:
   ```
   pip install pdfplumber
   python portal_to_json.py Transcript.pdf            # → degree_plan.json
   python portal_to_json.py Transcript.pdf my_plan    # → my_plan.json
   ```
3. In the planner: **Import** (↑ icon) → choose the JSON → then check your rules in **Settings**.

The script runs offline and ignores your name, roll number and summary — only course code, name, credits, grade, semester and tag are written. It skips PP/NP, audit and summer-term courses, and maps tags (Minor → Minor 1, STEM elective → Institute elective, Additional Learning → ALC, Honors core → Honors).

## Pages

- **Transcript** — courses by semester with SPI / CPI; click a grade or tag to change it; Enter/Esc in edit mode; undo on delete; duplicate warnings.
- **Playground** — what-if: drag courses between categories, set expected grades for ungraded courses, plan future ones, and see projected CPI. Only **Apply retags** changes your transcript.
- **Statistics** — SPI/CPI trend, credits per semester, grade distribution, averages by category and subject, courses holding CPI back, and a target-CPI calculator.

## Rules used

- Grades: AA/AP = 10, AB = 9, BB = 8, BC = 7, CC = 6, CD = 5, DD = 4; Ungraded is excluded.
- **Major CPI** = Core + Department/Institute/HASMED/Flexible electives (matches the portal). Minor 1, Minor 2 and Honors each have their own CPI. ALC counts toward none.
- Retakes: if a course code appears more than once, only the latest attempt counts toward CPI and credits.
- Up to 10 semesters (5-year programs).

## Files

| File | Purpose |
|---|---|
| `index.html` | The app |
| `portal_to_json.py` | Portal PDF → planner JSON |
