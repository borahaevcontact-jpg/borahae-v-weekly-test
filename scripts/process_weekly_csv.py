#!/usr/bin/env python3
"""Merge dated BORAHAE V production CSV uploads into preserved weekly history."""
import csv
import json
from pathlib import Path
from datetime import date

FIELDS = [
    "title", "date", "platform", "value", "source",
    "verification", "country", "chart_category", "reporting_week",
]
REQUIRED_FIELDS = ["title", "date", "platform", "reporting_week"]
ROOT = Path(".")
DATA_DIR = ROOT / "data"
REPORT_DIR = ROOT / "reports"
HISTORY = DATA_DIR / "weekly_history.csv"
REPORT = REPORT_DIR / "latest_import.json"
UPLOAD_PATTERN = "BORAHAE_V_weekly_upload_20*.csv"

def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError(
                f"{path}: expected columns {FIELDS}, got {reader.fieldnames}"
            )
        rows = []
        for line_no, row in enumerate(reader, start=2):
            cleaned = {field: (row.get(field) or "").strip() for field in FIELDS}
            if not any(cleaned.values()):
                continue
            missing = [field for field in REQUIRED_FIELDS if not cleaned[field]]
            if missing:
                raise ValueError(f"{path}:{line_no}: missing required values in {missing}")
            try:
                date.fromisoformat(cleaned["date"])
            except ValueError:
                raise ValueError(f"{path}:{line_no}: date must be YYYY-MM-DD")
            if cleaned["verification"] and cleaned["verification"].upper() == "TEST ONLY":
                raise ValueError(f"{path}:{line_no}: test-only rows cannot be published")
            rows.append(cleaned)
        return rows

def is_test_row(row):
    marker = (row.get("verification", "") + " " + row.get("source", "") + " " + row.get("title", "")).upper()
    return "TEST ONLY" in marker or "TEST DATA" in marker or "TEST TRACK" in marker

def main():
    DATA_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)

    existing = read_csv(HISTORY) if HISTORY.exists() else []
    # Remove earlier dummy test records from the test runs before publishing real data.
    existing = [row for row in existing if not is_test_row(row)]
    combined = list(existing)
    sources = []
    uploads = sorted(ROOT.glob(UPLOAD_PATTERN))
    if not uploads:
        raise ValueError(f"No production upload found. Expected {UPLOAD_PATTERN}")
    for path in uploads:
        rows = read_csv(path)
        combined.extend(rows)
        sources.append({"file": path.name, "rows_read": len(rows)})

    seen = set()
    unique = []
    for row in combined:
        key = tuple(row[field] for field in FIELDS)
        if key not in seen:
            seen.add(key)
            unique.append(row)

    unique.sort(key=lambda r: (
        r["reporting_week"], r["date"], r["platform"],
        r["country"], r["title"], r["chart_category"]
    ))

    with HISTORY.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(unique)

    report = {
        "status": "success",
        "sources_processed": sources,
        "existing_history_rows_after_test_cleanup": len(existing),
        "rows_after_merge": len(unique),
        "duplicate_rows_removed": len(combined) - len(unique),
        "history_file": "data/weekly_history.csv",
        "blank_optional_fields_allowed": True,
        "required_fields": REQUIRED_FIELDS,
        "note": "BORAHAE V verified weekly snapshots. Existing real history is preserved; exact duplicate rows are removed. TEST files are excluded."
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
