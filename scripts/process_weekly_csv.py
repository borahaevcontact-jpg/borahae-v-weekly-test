#!/usr/bin/env python3
"""Merge root-level weekly CSV uploads into a deduplicated history file."""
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
            rows.append(cleaned)
        return rows

def main():
    DATA_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)

    existing = read_csv(HISTORY) if HISTORY.exists() else []
    combined = list(existing)
    sources = []
    for path in sorted(ROOT.glob("*.csv")):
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
        "existing_history_rows": len(existing),
        "rows_after_merge": len(unique),
        "duplicate_rows_removed": len(combined) - len(unique),
        "history_file": "data/weekly_history.csv",
        "blank_optional_fields_allowed": True,
        "required_fields": REQUIRED_FIELDS,
        "note": "BORAHAE V verified weekly snapshots. Existing history is preserved; exact duplicate rows are removed."
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
