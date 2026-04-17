#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
EVENTS_JSON = OUTPUT_DIR / "notw_events.json"
REPORT_CSV = OUTPUT_DIR / "remaining_unresolved_2015_2016.csv"
REPORT_TXT = OUTPUT_DIR / "remaining_unresolved_2015_2016_summary.txt"


def load_events() -> list[dict]:
    return json.loads(EVENTS_JSON.read_text(encoding="utf-8"))


def is_unresolved(event: dict) -> bool:
    year = event.get("date_label", "")[:4]
    artists_text = (event.get("artists_text") or "").strip()
    title = (event.get("title") or "").strip()
    return year in {"2015", "2016"} and (not artists_text or artists_text == title)


def write_csv_report(rows: list[dict]) -> None:
    with REPORT_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "date_label",
                "title",
                "event_url",
                "source_path",
                "source_id",
                "artists_text",
                "description_excerpt",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "date_label": row.get("date_label", ""),
                    "title": row.get("title", ""),
                    "event_url": row.get("event_url", ""),
                    "source_path": row.get("source_path", ""),
                    "source_id": row.get("source_id", ""),
                    "artists_text": row.get("artists_text", ""),
                    "description_excerpt": (row.get("description_text", "") or "")[:500].replace("\n", " / "),
                }
            )


def write_summary(rows: list[dict]) -> None:
    lines = [
        "Remaining unresolved 2015-2016 curation rows",
        f"Count: {len(rows)}",
        "",
    ]
    for row in rows[:20]:
        lines.append(f"{row.get('date_label', '')} | {row.get('title', '')}")
    if len(rows) > 20:
        lines.append("")
        lines.append(f"...plus {len(rows) - 20} more row(s)")
    REPORT_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    events = load_events()
    unresolved = [event for event in events if is_unresolved(event)]
    unresolved.sort(key=lambda row: (row.get("date_label", ""), row.get("title", "")))
    write_csv_report(unresolved)
    write_summary(unresolved)
    print(f"Remaining unresolved rows: {len(unresolved)}")
    print(f"CSV report: {REPORT_CSV}")
    print(f"Summary: {REPORT_TXT}")


if __name__ == "__main__":
    main()
