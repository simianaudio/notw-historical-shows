#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
EVENTS_JSON = OUTPUT_DIR / "notw_events.json"
EVENTS_CSV = OUTPUT_DIR / "notw_events.csv"
CORRECTIONS_CSV = OUTPUT_DIR / "manual_curation_2015_2016_import_template.csv"


def load_json(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_corrections(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def should_apply(row: dict) -> bool:
    return row.get("apply_update", "").strip().casefold() in {"y", "yes", "true", "1", "apply"}


def apply_corrections(events: list[dict], corrections: list[dict]) -> tuple[list[dict], int]:
    by_source_id = {event.get("source_id", ""): event for event in events if event.get("source_id")}
    by_source_path = {event.get("source_path", ""): event for event in events if event.get("source_path")}
    applied = 0

    for correction in corrections:
        if not should_apply(correction):
            continue

        confirmed_artists = correction.get("confirmed_artists", "").strip()
        if not confirmed_artists:
            continue

        target = None
        source_id = correction.get("source_id", "").strip()
        source_path = correction.get("source_path", "").strip()

        if source_id:
            target = by_source_id.get(source_id)
        if not target and source_path:
            target = by_source_path.get(source_path)
        if not target:
            continue

        artists = [artist.strip() for artist in confirmed_artists.split(";") if artist.strip()]
        target["artists"] = artists
        target["artists_text"] = "; ".join(artists)
        target["artist_status"] = "manual_confirmed"
        applied += 1

    return events, applied


def write_json(path: Path, events: list[dict]) -> None:
    path.write_text(json.dumps(events, indent=2, ensure_ascii=False), encoding="utf-8")


def write_csv(path: Path, events: list[dict]) -> None:
    fieldnames = [
        "date_label",
        "start_local",
        "end_local",
        "title",
        "artists_text",
        "image_url",
        "event_url",
        "ticket_url",
        "description_text",
        "artist_status",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for event in events:
            writer.writerow({key: event.get(key, "") for key in fieldnames})


def main() -> None:
    events = load_json(EVENTS_JSON)
    corrections = load_corrections(CORRECTIONS_CSV)
    updated_events, applied = apply_corrections(events, corrections)
    write_json(EVENTS_JSON, updated_events)
    write_csv(EVENTS_CSV, updated_events)
    print(f"Applied {applied} correction(s)")
    print(f"Updated JSON: {EVENTS_JSON}")
    print(f"Updated CSV: {EVENTS_CSV}")


if __name__ == "__main__":
    main()
