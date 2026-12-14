#!/usr/bin/env python3
"""Merge BORAHAE V weekly master CSVs and separate Shazam CSVs into history."""
import csv
import json
import re
from pathlib import Path
from datetime import date, timedelta

FIELDS = ["title", "date", "platform", "value", "source", "verification", "country", "chart_category", "reporting_week"]
REQUIRED_FIELDS = ["title", "date", "platform", "reporting_week"]
ROOT = Path(".")
DATA_DIR = ROOT / "data"
REPORT_DIR = ROOT / "reports"
HISTORY = DATA_DIR / "weekly_history.csv"
REPORT = REPORT_DIR / "latest_import.json"
MASTER_PATTERN = "BORAHAE_V_weekly_upload_20*.csv"
SHAZAM_PATTERN = "BORAHAE_V_Shazam_20*.csv"
SHAZAM_COLUMNS = ["index", "title", "date", "currentRank", "previousRank", "status", "source", "notes"]

def read_master(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"{path}: expected columns {FIELDS}, got {reader.fieldnames}")
        rows = []
        for line_no, row in enumerate(reader, start=2):
            cleaned = {field: (row.get(field) or "").strip() for field in FIELDS}
            if not any(cleaned.values()):
                continue
            missing = [field for field in REQUIRED_FIELDS if not cleaned[field]]
            if missing:
                raise ValueError(f"{path}:{line_no}: missing required values in {missing}")
            date.fromisoformat(cleaned["date"])
            if cleaned["verification"].upper() == "TEST ONLY":
                raise ValueError(f"{path}:{line_no}: test-only rows cannot be published")
            rows.append(cleaned)
        return rows

def read_shazam(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != SHAZAM_COLUMNS:
            raise ValueError(f"{path}: expected Shazam columns {SHAZAM_COLUMNS}, got {reader.fieldnames}")
        rows = []
        for line_no, raw in enumerate(reader, start=2):
            title = (raw.get("title") or "").strip()
            snapshot = (raw.get("date") or "").strip()
            rank = (raw.get("currentRank") or "").strip()
            if not title and not snapshot and not rank:
                continue
            if not title or not snapshot or not rank:
                raise ValueError(f"{path}:{line_no}: title, date and currentRank are required")
            snap_date = date.fromisoformat(snapshot)
            # The first baseline is labelled 28 Nov–5 Dec; subsequent snapshots
            # are the end date of their weekly reporting period.
            if snap_date == date(2026, 11, 28):
                week = "2026-11-28_2026-12-05"
            else:
                week = f"{(snap_date - timedelta(days=7)).isoformat()}_{snap_date.isoformat()}"
            notes = (raw.get("notes") or "").strip()
            country = notes.split(";", 1)[0].strip()
            # Some exports use a prose note such as "Finland; Kworb movement -2".
            if not country or country.lower() in {"global", "world"}:
                country = "Global" if country else ""
            rows.append({
                "title": title,
                "date": snapshot,
                "platform": "Shazam",
                "value": rank,
                "source": (raw.get("source") or "").strip(),
                "verification": "Verified",
                "country": country,
                "chart_category": "Shazam chart rank",
                "reporting_week": week,
            })
        return rows

def is_test_row(row):
    marker = (row.get("verification", "") + " " + row.get("source", "") + " " + row.get("title", "")).upper()
    return "TEST ONLY" in marker or "TEST DATA" in marker or "TEST TRACK" in marker

def main():
    DATA_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)
    existing = read_master(HISTORY) if HISTORY.exists() else []
    existing = [row for row in existing if not is_test_row(row)]
    combined = list(existing)
    sources = []
    masters = sorted(ROOT.glob(MASTER_PATTERN))
    shazams = sorted(ROOT.glob(SHAZAM_PATTERN))
    if not masters and not shazams:
        raise ValueError(f"No upload found. Expected {MASTER_PATTERN} and/or {SHAZAM_PATTERN}")
    for path in masters:
        rows = read_master(path)
        combined.extend(rows)
        sources.append({"file": path.name, "type": "weekly master", "rows_read": len(rows)})
    for path in shazams:
        rows = read_shazam(path)
        combined.extend(rows)
        sources.append({"file": path.name, "type": "Shazam", "rows_read": len(rows)})
    seen = set()
    unique = []
    for row in combined:
        key = tuple(row[field] for field in FIELDS)
        if key not in seen:
            seen.add(key)
            unique.append(row)
    unique.sort(key=lambda r: (r["reporting_week"], r["date"], r["platform"], r["country"], r["title"], r["chart_category"]))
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
        "shazam_format": SHAZAM_COLUMNS,
        "note": "Weekly master and separate Shazam CSV uploads are normalized into one preserved history. Shazam currentRank is displayed as a chart rank; previousRank is not treated as a stream value. TEST files are excluded."
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
