#!/usr/bin/env python3

from __future__ import annotations

import csv
import html
import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


BASE_URL = "https://www.neckofthewoods.co.nz"
START_PATH = "/events?format=json-pretty"
TIMEZONE = ZoneInfo("Pacific/Auckland")
OUTPUT_DIR = Path(__file__).resolve().parent / "output"
LOGO_PATH = str(Path(__file__).resolve().parent / "assets" / "notw-serval-logo.png")
OUTPUT_LOGO_RELATIVE_PATH = "assets/notw-serval-logo.png"

MANUAL_ARTISTS_BY_PATH = {
    "/events/2015/1/8/thu-what-it-is": ["Hudge"],
    "/events/2015/2/19/thur-19th-feb-what-it-is": ["Hudge"],
    "/events/2015/5/21/thu-21-may-what-it-is-feat-third3ye": ["THIRD3YE", "Badcrop", "Hudge"],
    "/events/2015/2/4/sat-14th-feb-official-fat-freddys-drop-after-party": [
        "MU aka FITCHIE",
        "CHOPPER REED",
        "HOPEPA",
        "M.C. SLAVE aka LOGGY LOGG",
        "CIAN",
        "KOA",
    ],
    "/events/2015/2/18/wed-18th-feb-uptown-krd-get-together": ["HOPETOUN BROWN", "TOM RODWELL"],
    "/events/2015/3/27/fri-27-mar-the-turnaround": ["Bobbito Garcia"],
    "/events/2015/6/18/fri-26-june-arcade": ["MONEY MIKE", "MAC MAJOR BRAH", "MAX E COOL", "E LOVE", "IM ENO"],
    "/events/2015/9/25/fri-25-sept-rave-of-thrones-hodor": [
        "Kristian Nairn",
        "Terace",
        "Sam Hill",
        "Chores",
        "Jaycen Amour",
        "Adelaide Carleton",
    ],
    "/events/2016/5/6/fri-06-may-bassment-vol3": ["LMC", "KATANA", "SYSYI", "T1R", "2047"],
    "/events/2016/8/16/no-money-in-the-bank-dj-spell-fundraiser": [
        "DJ SPELL",
        "P MONEY",
        "TEAM DYNAMITE",
        "SPYCC",
        "INF",
        "KING KAPISI",
        "PAKKZ THA GENERAL",
        "GREG HARPER",
        "MALODOWNZ",
        "RIZVAN",
    ],
    "/events/2016/11/11/7e518a47smh3yqj0kjy1be77m39tum": ["Nina Kraviz", "Bjarki"],
    "/events/2016/12/3/playaz-recordings-20th-anniversary": ["DJ Hype", "ANNIX", "MC Daddy Earl"],
}


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag in {"br", "hr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self.skip_depth:
            self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        if tag in {"p", "div", "section", "li", "ul", "ol", "figure", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        if data:
            self.parts.append(data)

    def text(self) -> str:
        content = html.unescape("".join(self.parts))
        content = re.sub(r"\r\n?", "\n", content)
        content = re.sub(r"[ \t]+\n", "\n", content)
        content = re.sub(r"\n{3,}", "\n\n", content)
        return "\n".join(line.strip() for line in content.splitlines() if line.strip()).strip()


@dataclass
class EventRecord:
    title: str
    start_iso: str
    end_iso: str
    date_label: str
    start_local: str
    end_local: str
    artists: list[str]
    artists_text: str
    image_url: str
    event_url: str
    ticket_url: str
    description_text: str
    source_path: str
    source_id: str
    artist_status: str


def fetch_json(url: str) -> dict:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; NOTWArchiveExtractor/1.0)",
            "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
        },
    )
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def ensure_json_format(url: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["format"] = "json-pretty"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def extract_text(html_body: str) -> str:
    parser = TextExtractor()
    parser.feed(html_body or "")
    return parser.text()


def extract_image_url(html_body: str) -> str:
    patterns = [
        r'data-image="([^"]+)"',
        r'data-src="([^"]+)"',
        r'<img[^>]+src="([^"]+)"',
    ]
    for pattern in patterns:
        match = re.search(pattern, html_body or "", flags=re.IGNORECASE)
        if match:
            return html.unescape(match.group(1))
    return ""


def normalize_space(value: str) -> str:
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def strip_title_date_prefix(title: str) -> str:
    title = normalize_space(title)
    return re.sub(
        r"^(?:MON|MONDAY|TUE|TUES|TUESDAY|WED|WEDNESDAY|THU|THUR|THURS|THURSDAY|FRI|FRIDAY|SAT|SATURDAY|SUN|SUNDAY)\s+\d{1,2}(?:ST|ND|RD|TH)?(?:\s+(?:JAN|JANUARY|FEB|FEBRUARY|MAR|MARCH|APR|APRIL|MAY|JUN|JUNE|JUL|JULY|AUG|AUGUST|SEP|SEPT|SEPTEMBER|OCT|OCTOBER|NOV|NOVEMBER|DEC|DECEMBER))?\s*-\s*",
        "",
        title,
        flags=re.IGNORECASE,
    )


def looks_like_generic_event_name(value: str) -> bool:
    lower = normalize_space(value).casefold()
    generic = {
        "what it is",
        "what it is!",
        "uptown live",
        "arcade",
        "run the riddim",
        "industry opening",
        "the hump",
        "the hump live sessions",
        "the hump! live sessions",
        "fine tuned music",
        "gran derby",
        "the afro sessions",
        "the genius of j dilla",
        "this mess warm up session",
    }
    return lower in generic


def is_roundup_title(title: str) -> bool:
    return normalize_space(title).casefold() in {"this week", "this week.", "this month.", "this month"}


def split_artist_blob(blob: str) -> list[str]:
    cleaned = normalize_space(blob)
    if not cleaned:
        return []

    separators = [
        r"\s+\+\s+",
        r"\s+b2b\s+",
        r"\s+[xX]\s+",
        r"\s+w/\s+",
        r"\s+with\s+",
        r"\s+and\s+",
        r"\s*&\s*",
        r"\s*,\s*",
        r"\s+\|\s+",
        r"\s+/\s+",
    ]
    parts = [cleaned]
    for sep in separators:
        next_parts: list[str] = []
        for part in parts:
            next_parts.extend(re.split(sep, part, flags=re.IGNORECASE))
        parts = next_parts

    filtered = []
    for part in parts:
        item = normalize_space(part.strip(":-+"))
        lower = item.lower()
        if not item:
            continue
        if len(item.split()) > 8:
            continue
        if re.search(r"[.!?]", item):
            continue
        if item and item[0].islower():
            continue
        if re.search(r"\b(details coming soon|guest dj'?s|guest selectors|special guests?|more|and more)\b", lower):
            continue
        if re.search(r"\bweekly\b|\bresident\b", lower):
            continue
        if re.search(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|jan|feb|mar|apr|may|jun|july|aug|sep|sept|oct|nov|dec)\b", lower):
            continue
        if "neck of the woods" in lower:
            continue
        if lower in {"lineup", "line up", "support", "support from", "music", "artists below", "tickets"}:
            continue
        filtered.append(item)
    return filtered


def title_artist_candidates(title: str) -> list[str]:
    working = strip_title_date_prefix(title)
    working = re.sub(r"^.*?\bpresents\b[:\s-]*", "", working, flags=re.IGNORECASE)
    working = re.sub(r"^.*?\bpres\.?\b[:\s-]*", "", working, flags=re.IGNORECASE)
    working = re.sub(r"^.*?\bfeat\.?(?:uring)?\b[:\s-]*", "", working, flags=re.IGNORECASE)
    if looks_like_generic_event_name(working):
        return []
    return split_artist_blob(working)


def extract_inline_candidates(line: str) -> list[str]:
    candidates: list[str] = []
    patterns = [
        r"performances? from\s+(.+?)(?:[.!?]|$)",
        r"support from\s+(.+?)(?:[.!?]|$)",
        r"joined by\s+(.+?)(?:[.!?]|$)",
        r"special guest(?:s)?\s+(.+?)(?:[.!?]|$)",
        r"featuring\s+(.+?)(?:[.!?]|$)",
        r"feat[:\s]+\s*(.+?)(?:[.!?]|$)",
        r"with\s+(.+?)(?:[.!?]|$)",
        r"plus special guests?\s+(.+?)(?:[.!?]|$)",
        r"plus guest MC'?s?\s+(.+?)(?:[.!?]|$)",
        r"plus DJs?\s+(.+?)(?:[.!?]|$)",
        r"local legends including\s+(.+?)(?:[.!?]|$)",
        r"warm(?:ing)? up with\s+(.+?)(?:[.!?]|$)",
        r"from local selectahs:\s+(.+?)(?:[.!?]|$)",
        r"meet\s+(.+?)(?:[.!?]|$)",
        r"we have\s+(.+?)\s+on stage(?:[.!?]|$)",
        r"dj(?:'s|s)?\s+(.+?)(?:\s+right here|[.!?]|$)",
        r"lineup for the night features:\s+(.+?)(?:[.!?]|$)",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, line, flags=re.IGNORECASE):
            candidates.extend(split_artist_blob(match.group(1)))
    return candidates


def looks_like_artist_line(line: str) -> bool:
    cleaned = normalize_space(line.strip(" -|"))
    if not cleaned:
        return False
    lower = cleaned.casefold()
    if len(cleaned) > 60:
        return False
    if re.search(r"https?://|www\.|ticket|tickets|door|doors|free entry|details coming soon|more details|facebook|event page|rsvp|presale|pm\b|\$\d", lower):
        return False
    if re.search(r"^\d", cleaned):
        return False
    if lower in {"launch party", "featuring", "support from:", "all this for only", "meanwhile check out"}:
        return False
    words = cleaned.split()
    if len(words) > 8:
        return False
    has_letter = any(ch.isalpha() for ch in cleaned)
    return has_letter


def extract_artist_blocks(lines: list[str]) -> list[str]:
    candidates: list[str] = []
    block: list[str] = []

    def flush() -> None:
        nonlocal block
        if len(block) >= 2:
            for item in block:
                candidates.extend(split_artist_blob(item))
        block = []

    for raw in lines:
        line = normalize_space(raw)
        if looks_like_artist_line(line):
            block.append(line)
        else:
            flush()
    flush()
    return candidates


def extract_artists(title: str, description_text: str, source_path: str = "") -> list[str]:
    if source_path in MANUAL_ARTISTS_BY_PATH:
        return MANUAL_ARTISTS_BY_PATH[source_path]
    if is_roundup_title(title):
        return []

    artists: list[str] = []
    lines = [line.strip(" :-") for line in description_text.splitlines() if line.strip()]
    artists.extend(extract_artist_blocks(lines))

    capture = False
    capture_budget = 0
    for raw_line in lines:
        line = normalize_space(raw_line)
        lower = line.lower().rstrip(":")

        if lower in {
            "lineup",
            "line up",
            "support",
            "support line up",
            "support lineup",
            "artists below",
            "music",
        }:
            capture = True
            capture_budget = 8
            continue

        inline_prefixes = [
            "lineup:",
            "line up:",
            "support:",
            "support from:",
            "artists below:",
            "music:",
            "performances:",
            "hosted by:",
            "performances from:",
        ]
        matched_prefix = next((p for p in inline_prefixes if lower.startswith(p)), None)
        if matched_prefix:
            artists.extend(split_artist_blob(line[len(matched_prefix) :]))
            capture = matched_prefix in {"lineup:", "line up:", "support:", "support from:", "artists below:", "music:"}
            capture_budget = 8 if capture else 0
            continue

        if capture:
            looks_like_sentence = bool(re.search(r"[.!?]", line)) and len(line) > 60
            if looks_like_sentence or line.lower().startswith(("doors open", "late show", "expect ", "welcome ", "this is ", "from ")):
                capture = False
                capture_budget = 0
            else:
                artists.extend(split_artist_blob(line))
                capture_budget -= 1
                if capture_budget <= 0:
                    capture = False
                continue

        artists.extend(extract_inline_candidates(line))

    if not artists:
        artists.extend(title_artist_candidates(title))

    deduped: list[str] = []
    seen: set[str] = set()
    for artist in artists:
        normalized = normalize_space(artist.strip(".,;:"))
        if not normalized:
            continue
        if len(normalized) > 80:
            continue
        key = normalized.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(normalized)
    return deduped


def format_dt(timestamp_ms: int) -> datetime:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=TIMEZONE)


def build_record(item: dict) -> EventRecord:
    start_dt = format_dt(item["startDate"])
    end_dt = format_dt(item["endDate"])
    body_html = item.get("body", "")
    description_text = extract_text(body_html)
    artists = extract_artists(item.get("title", ""), description_text, item.get("fullUrl", ""))
    image_url = extract_image_url(body_html)
    location = item.get("fullUrl", "")
    asset_url = item.get("assetUrl", "")
    artist_status = "auto_extracted" if artists else "unresolved"
    return EventRecord(
        title=item.get("title", "").strip(),
        start_iso=start_dt.isoformat(),
        end_iso=end_dt.isoformat(),
        date_label=start_dt.strftime("%Y-%m-%d"),
        start_local=start_dt.strftime("%Y-%m-%d %I:%M %p"),
        end_local=end_dt.strftime("%Y-%m-%d %I:%M %p"),
        artists=artists,
        artists_text="; ".join(artists),
        image_url=image_url,
        event_url=urljoin(BASE_URL, location),
        ticket_url=asset_url,
        description_text=description_text,
        source_path=location,
        source_id=item.get("id", ""),
        artist_status=artist_status,
    )


def walk_pages() -> tuple[list[EventRecord], dict]:
    current_url = ensure_json_format(urljoin(BASE_URL, START_PATH))
    seen_pages: set[str] = set()
    seen_events: set[str] = set()
    records: list[EventRecord] = []
    meta: dict[str, int] = {"pages": 0, "upcoming": 0, "past": 0}

    while current_url and current_url not in seen_pages:
        seen_pages.add(current_url)
        page = fetch_json(ensure_json_format(current_url))
        meta["pages"] += 1

        for section in ("upcoming", "past"):
            items = page.get(section, [])
            meta[section] += len(items)
            for item in items:
                key = item.get("fullUrl") or item.get("id")
                if not key or key in seen_events:
                    continue
                seen_events.add(key)
                records.append(build_record(item))

        next_page_url = (page.get("pagination") or {}).get("nextPageUrl")
        current_url = ensure_json_format(urljoin(BASE_URL, next_page_url)) if next_page_url else ""

    records.sort(key=lambda record: record.start_iso)
    return records, meta


def write_json(records: Iterable[EventRecord]) -> Path:
    path = OUTPUT_DIR / "notw_events.json"
    serializable = [record.__dict__ for record in records]
    path.write_text(json.dumps(serializable, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def write_csv(records: Iterable[EventRecord]) -> Path:
    path = OUTPUT_DIR / "notw_events.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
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
            ],
        )
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    "date_label": record.date_label,
                    "start_local": record.start_local,
                    "end_local": record.end_local,
                    "title": record.title,
                    "artists_text": record.artists_text,
                    "image_url": record.image_url,
                    "event_url": record.event_url,
                    "ticket_url": record.ticket_url,
                    "description_text": record.description_text,
                    "artist_status": record.artist_status,
                }
            )
    return path


def copy_logo_asset() -> str:
    source = Path(LOGO_PATH)
    destination = OUTPUT_DIR / OUTPUT_LOGO_RELATIVE_PATH
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return OUTPUT_LOGO_RELATIVE_PATH


def write_html(records: list[EventRecord], meta: dict, logo_src: str) -> Path:
    path = OUTPUT_DIR / "index.html"
    payload = json.dumps([record.__dict__ for record in records], ensure_ascii=False)
    html_text = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Neck of the Woods Historical Shows</title>
  <style>
    :root {{
      --bg: #203c2a;
      --bg-2: #203c2a;
      --panel: rgba(17, 17, 17, 0.94);
      --panel-2: rgba(23, 23, 23, 0.96);
      --ink: #f5f1e8;
      --muted: #b5ab9d;
      --accent: #d2302c;
      --accent-soft: rgba(210, 48, 44, 0.12);
      --border: rgba(245, 241, 232, 0.12);
      --shadow: 0 28px 72px rgba(0, 0, 0, 0.42);
      --manual: #f5f1e8;
      --manual-bg: rgba(44, 122, 77, 0.28);
      --auto: #f7c56d;
      --auto-bg: rgba(247, 197, 109, 0.16);
      --unresolved: #ff8e8e;
      --unresolved-bg: rgba(210, 48, 44, 0.18);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Avenir Next Condensed", "Franklin Gothic Medium", "Arial Narrow", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(210, 48, 44, 0.22), transparent 24%),
        radial-gradient(circle at 80% 0%, rgba(210, 48, 44, 0.14), transparent 18%),
        linear-gradient(180deg, var(--bg-2) 0%, var(--bg) 100%);
      letter-spacing: 0.01em;
    }}
    .wrap {{
      width: min(1280px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 32px 0 56px;
    }}
    .hero {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 30px;
      box-shadow: var(--shadow);
      position: relative;
      overflow: hidden;
      min-height: 250px;
    }}
    .hero::before {{
      content: "";
      position: absolute;
      inset: 0 auto 0 0;
      width: 10px;
      background: linear-gradient(180deg, var(--accent), rgba(210, 48, 44, 0.2));
    }}
    h1 {{
      margin: 0 0 12px;
      padding-left: 18px;
      font-size: clamp(2.2rem, 5vw, 4.4rem);
      line-height: 0.92;
      letter-spacing: 0.02em;
      text-transform: uppercase;
      font-weight: 800;
      white-space: nowrap;
    }}
    .hero-kicker {{
      display: block;
      font-size: inherit;
      line-height: inherit;
      margin-top: 10px;
      color: var(--ink);
      letter-spacing: inherit;
    }}
    .hero-copy {{
      position: relative;
      z-index: 1;
      max-width: min(72ch, calc(100% - 260px));
    }}
    .hero-logo {{
      position: absolute;
      right: 22px;
      top: 50%;
      transform: translateY(-50%);
      width: min(440px, 52vw);
      max-width: 440px;
      height: auto;
      opacity: 0.96;
      pointer-events: none;
      filter: drop-shadow(0 12px 28px rgba(0, 0, 0, 0.32));
    }}
    .lede {{
      margin: 0;
      padding-left: 18px;
      max-width: 70ch;
      color: var(--muted);
      font-size: 1.02rem;
      line-height: 1.55;
    }}
    .meta {{
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      margin-top: 20px;
      padding-left: 18px;
    }}
    .pill {{
      padding: 8px 12px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.03);
      border: 1px solid var(--border);
      font-size: 0.82rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }}
    .controls {{
      display: grid;
      grid-template-columns: 1.4fr 0.7fr 0.7fr 0.6fr 0.7fr;
      gap: 12px;
      margin: 20px 0 18px;
    }}
    .controls input,
    .controls select {{
      width: 100%;
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 13px 14px;
      background: rgba(255,255,255,0.04);
      font: inherit;
      color: var(--ink);
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }}
    .controls input::placeholder {{
      color: #9a9083;
      text-transform: uppercase;
    }}
    .controls input:focus,
    .controls select:focus {{
      outline: none;
      border-color: rgba(210, 48, 44, 0.65);
      box-shadow: 0 0 0 3px rgba(210, 48, 44, 0.14);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 18px;
      overflow: hidden;
      box-shadow: var(--shadow);
    }}
    thead th {{
      position: sticky;
      top: 0;
      background: rgba(10, 10, 10, 0.98);
      text-align: left;
      font-size: 0.82rem;
      text-transform: uppercase;
      letter-spacing: 0.14em;
      color: var(--muted);
      padding: 16px;
      border-bottom: 1px solid var(--border);
    }}
    tbody td {{
      vertical-align: top;
      padding: 16px;
      border-bottom: 1px solid var(--border);
      font-size: 0.96rem;
      line-height: 1.45;
    }}
    tbody tr:hover {{
      background: rgba(210, 48, 44, 0.07);
    }}
    img.poster {{
      width: 192px;
      height: 192px;
      object-fit: cover;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #161616;
    }}
    .title {{
      font-size: 1.08rem;
      font-weight: 700;
      margin: 0 0 4px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}
    .small {{
      color: var(--muted);
      font-size: 0.82rem;
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }}
    .badge {{
      display: inline-block;
      margin-top: 8px;
      padding: 4px 8px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }}
    .badge.manual_confirmed {{
      color: var(--manual);
      background: var(--manual-bg);
    }}
    .badge.auto_extracted {{
      color: var(--auto);
      background: var(--auto-bg);
    }}
    .badge.unresolved {{
      color: var(--unresolved);
      background: var(--unresolved-bg);
    }}
    a {{
      color: var(--accent);
      text-decoration: none;
    }}
    a:hover {{
      color: #ff5a55;
    }}
    .artists {{
      max-width: 24ch;
      white-space: pre-wrap;
      font-size: 0.92rem;
    }}
    .description {{
      max-width: 54ch;
      color: var(--muted);
      display: -webkit-box;
      -webkit-line-clamp: 5;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }}
    .empty {{
      padding: 28px 0;
      text-align: center;
      color: var(--muted);
    }}
    @media (max-width: 960px) {{
      .controls {{
        grid-template-columns: 1fr 1fr;
      }}
      .hero {{
        min-height: 0;
        padding-bottom: 24px;
      }}
      .hero-copy {{
        max-width: 100%;
      }}
      h1 {{
        white-space: normal;
      }}
      .hero-logo {{
        position: static;
        display: block;
        width: min(360px, 68vw);
        max-width: 360px;
        transform: none;
        margin: 20px 0 0 18px;
      }}
      table, thead, tbody, th, td, tr {{
        display: block;
      }}
      thead {{
        display: none;
      }}
      tbody tr {{
        padding: 14px;
        border-bottom: 1px solid var(--border);
      }}
      tbody td {{
        border: 0;
        padding: 8px 0;
      }}
      tbody td::before {{
        content: attr(data-label);
        display: block;
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: var(--muted);
        margin-bottom: 4px;
      }}
      img.poster {{
        width: 100%;
        max-width: 260px;
        height: auto;
      }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="hero">
      <div class="hero-copy">
        <h1>Neck of the Woods<span class="hero-kicker">Historical Shows</span></h1>
        <p class="lede">Search by show title, artist, or description. Dates are shown in Pacific/Auckland time. Artist extraction is heuristic, so the description column remains searchable as a backstop.</p>
        <div class="meta">
          <div class="pill"><strong id="visible-count">{len(records)}</strong> of <strong>{len(records)}</strong> events visible</div>
          <div class="pill">Pages fetched: {meta["pages"]}</div>
          <div class="pill">Upcoming on first page: {meta["upcoming"]}</div>
          <div class="pill">Past event slots fetched: {meta["past"]}</div>
        </div>
      </div>
      <img class="hero-logo" src="{logo_src}" alt="Neck of the Woods logo">
    </section>

    <section class="controls">
      <input id="search" type="search" placeholder="Search show, artist, or description">
      <input id="from-date" type="date">
      <input id="to-date" type="date">
      <input id="artist" type="search" placeholder="Filter artist">
      <select id="artist-status">
        <option value="">All statuses</option>
        <option value="manual_confirmed">Manually confirmed</option>
        <option value="auto_extracted">Auto extracted</option>
        <option value="unresolved">Needs review</option>
      </select>
    </section>

    <table>
      <thead>
        <tr>
          <th>Artwork</th>
          <th>Date</th>
          <th>Show</th>
          <th>Artists</th>
          <th>Description</th>
        </tr>
      </thead>
      <tbody id="rows"></tbody>
    </table>
  </div>

  <script>
    const events = {payload};
    const rows = document.getElementById("rows");
    const visibleCount = document.getElementById("visible-count");
    const controls = {{
      search: document.getElementById("search"),
      fromDate: document.getElementById("from-date"),
      toDate: document.getElementById("to-date"),
      artist: document.getElementById("artist"),
      artistStatus: document.getElementById("artist-status"),
    }};

    function matches(event) {{
      const q = controls.search.value.trim().toLowerCase();
      const artistQ = controls.artist.value.trim().toLowerCase();
      const statusQ = controls.artistStatus.value.trim();
      const fromDate = controls.fromDate.value;
      const toDate = controls.toDate.value;

      const haystack = [
        event.title,
        event.artists_text,
        event.description_text,
        event.date_label,
      ].join("\\n").toLowerCase();

      if (q && !haystack.includes(q)) return false;
      if (artistQ && !event.artists_text.toLowerCase().includes(artistQ)) return false;
      if (statusQ && event.artist_status !== statusQ) return false;
      if (fromDate && event.date_label < fromDate) return false;
      if (toDate && event.date_label > toDate) return false;
      return true;
    }}

    function rowTemplate(event) {{
      const image = event.image_url
        ? `<a href="${{event.image_url}}" target="_blank" rel="noreferrer"><img class="poster" loading="lazy" src="${{event.image_url}}" alt=""></a>`
        : `<div class="small">No image found</div>`;
      const artists = event.artists_text || "Not confidently extracted";
      const statusLabel = event.artist_status === "manual_confirmed"
        ? "Manually confirmed"
        : event.artist_status === "auto_extracted"
          ? "Auto extracted"
          : "Needs review";
      const title = `<div class="title">${{event.title}}</div><div class="small"><a href="${{event.event_url}}" target="_blank" rel="noreferrer">Open listing</a></div><div class="badge ${{event.artist_status}}">${{statusLabel}}</div>`;
      return `
        <tr>
          <td data-label="Artwork">${{image}}</td>
          <td data-label="Date"><strong>${{event.date_label}}</strong><div class="small">${{event.start_local}} to ${{event.end_local}}</div></td>
          <td data-label="Show">${{title}}</td>
          <td data-label="Artists" class="artists">${{artists}}</td>
          <td data-label="Description"><div class="description">${{event.description_text}}</div></td>
        </tr>
      `;
    }}

    function render() {{
      const filtered = events.filter(matches);
      visibleCount.textContent = filtered.length;
      if (!filtered.length) {{
        rows.innerHTML = `<tr><td colspan="5" class="empty">No events matched the current filters.</td></tr>`;
        return;
      }}
      rows.innerHTML = filtered.map(rowTemplate).join("");
    }}

    Object.values(controls).forEach((control) => {{
      control.addEventListener("input", render);
    }});

    render();
  </script>
</body>
</html>
"""
    path.write_text(html_text, encoding="utf-8")
    return path


def write_summary(records: list[EventRecord], meta: dict) -> Path:
    path = OUTPUT_DIR / "summary.txt"
    date_range = f"{records[0].date_label} to {records[-1].date_label}" if records else "n/a"
    lines = [
        "Neck of the Woods archive extraction",
        f"Events extracted: {len(records)}",
        f"Pages fetched: {meta['pages']}",
        f"Date range: {date_range}",
        f"Generated at: {datetime.now(TIMEZONE).isoformat()}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_manual_curation_sheet(records: list[EventRecord]) -> Path:
    path = OUTPUT_DIR / "manual_curation_2015_2016.csv"
    unresolved = [
        record
        for record in records
        if record.date_label[:4] in {"2015", "2016"}
        and (not record.artists_text or record.artists_text == record.title)
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "date_label",
                "title",
                "event_url",
                "current_artists_text",
                "status",
                "suggested_action",
                "description_excerpt",
                "confirmed_artists",
                "source_used",
                "notes",
                "reviewed_by",
                "review_date",
            ],
        )
        writer.writeheader()
        for record in unresolved:
            excerpt = record.description_text[:600].replace("\n", " / ")
            writer.writerow(
                {
                    "date_label": record.date_label,
                    "title": record.title,
                    "event_url": record.event_url,
                    "current_artists_text": record.artists_text,
                    "status": "needs_manual_review" if not record.artists_text else "review_title_only_artist",
                    "suggested_action": "Check poster, Facebook event, or venue records and fill in performer names",
                    "description_excerpt": excerpt,
                    "confirmed_artists": "",
                    "source_used": "",
                    "notes": "",
                    "reviewed_by": "",
                    "review_date": "",
                }
            )
    return path


def write_import_ready_corrections_template(records: list[EventRecord]) -> Path:
    path = OUTPUT_DIR / "manual_curation_2015_2016_import_template.csv"
    unresolved = [
        record
        for record in records
        if record.date_label[:4] in {"2015", "2016"}
        and (not record.artists_text or record.artists_text == record.title)
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "date_label",
                "title",
                "event_url",
                "source_path",
                "source_id",
                "existing_artists_text",
                "confirmed_artists",
                "apply_update",
                "source_used",
                "notes",
                "reviewed_by",
                "review_date",
            ],
        )
        writer.writeheader()
        for record in unresolved:
            writer.writerow(
                {
                    "date_label": record.date_label,
                    "title": record.title,
                    "event_url": record.event_url,
                    "source_path": record.source_path,
                    "source_id": record.source_id,
                    "existing_artists_text": record.artists_text,
                    "confirmed_artists": "",
                    "apply_update": "",
                    "source_used": "",
                    "notes": "",
                    "reviewed_by": "",
                    "review_date": "",
                }
            )
    return path


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    records, meta = walk_pages()
    if not records:
        raise SystemExit("No events were extracted.")

    logo_src = copy_logo_asset()
    json_path = write_json(records)
    csv_path = write_csv(records)
    html_path = write_html(records, meta, logo_src)
    summary_path = write_summary(records, meta)
    curation_path = write_manual_curation_sheet(records)
    import_template_path = write_import_ready_corrections_template(records)

    print(f"Extracted {len(records)} unique events")
    print(f"HTML: {html_path}")
    print(f"CSV: {csv_path}")
    print(f"JSON: {json_path}")
    print(f"Summary: {summary_path}")
    print(f"Manual curation sheet: {curation_path}")
    print(f"Import-ready corrections template: {import_template_path}")


if __name__ == "__main__":
    main()
