from __future__ import annotations

import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

from core.journal import JournalStore
from core.models import IngesterError, VideoRecord

# Paths inside a Takeout ZIP that contain watch history
_ZIP_JSON_PATH = "Takeout/YouTube and YouTube Music/history/watch-history.json"
_ZIP_HTML_PATH = "Takeout/YouTube and YouTube Music/history/watch-history.html"


# ---------------------------------------------------------------------------
# Internal parsers
# ---------------------------------------------------------------------------


def _extract_video_id(url: str) -> str | None:
    """Return the YouTube video ID from a watch URL, or None."""
    try:
        qs = parse_qs(urlparse(url).query)
        ids = qs.get("v", [])
        return ids[0] if ids else None
    except Exception:
        return None


def _is_watch_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return "youtube.com" in parsed.netloc and parsed.path == "/watch"
    except Exception:
        return False


def _parse_json(raw: bytes) -> tuple[list[VideoRecord], int]:
    """Parse a Google Takeout watch-history.json byte string."""
    entries = json.loads(raw.decode("utf-8"))
    records: list[VideoRecord] = []
    skipped = 0

    for entry in entries:
        url = entry.get("titleUrl", "")
        if not url or not _is_watch_url(url):
            skipped += 1
            continue

        video_id = _extract_video_id(url)
        if not video_id:
            skipped += 1
            continue

        subtitles = entry.get("subtitles") or []
        if not subtitles:
            skipped += 1
            continue

        channel = subtitles[0].get("name", "").strip()
        if not channel:
            skipped += 1
            continue

        raw_title: str = entry.get("title", "")
        title = raw_title.removeprefix("Watched ").strip()
        if not title:
            skipped += 1
            continue

        try:
            watched_at = datetime.fromisoformat(
                entry["time"].replace("Z", "+00:00")
            )
        except (KeyError, ValueError):
            skipped += 1
            continue

        records.append(
            VideoRecord(
                video_id=video_id,
                title=title,
                channel=channel,
                watched_at=watched_at,
                url=url,
                source="takeout",
            )
        )

    return records, skipped


def _parse_html(raw: bytes) -> tuple[list[VideoRecord], int]:
    """Parse a Google Takeout watch-history.html byte string."""
    soup = BeautifulSoup(raw.decode("utf-8", errors="replace"), "html.parser")
    cells = soup.select(".content-cell.mdl-cell--6-col")

    records: list[VideoRecord] = []
    skipped = 0

    for cell in cells:
        links = cell.find_all("a", href=True)
        if len(links) < 2:
            skipped += 1
            continue

        video_link = links[0]
        channel_link = links[1]

        url: str = video_link["href"]
        if not _is_watch_url(url):
            skipped += 1
            continue

        video_id = _extract_video_id(url)
        if not video_id:
            skipped += 1
            continue

        title = video_link.get_text(strip=True)
        channel = channel_link.get_text(strip=True)

        if not title or not channel:
            skipped += 1
            continue

        # Timestamp is the last text node inside the cell
        texts = [t.strip() for t in cell.strings if t.strip()]
        if not texts:
            skipped += 1
            continue

        try:
            # Google's HTML timestamps look like "Jun 6, 2026, 8:15:00 PM UTC"
            watched_at = datetime.strptime(texts[-1], "%b %d, %Y, %I:%M:%S %p UTC")
            watched_at = watched_at.replace(tzinfo=timezone.utc)
        except ValueError:
            skipped += 1
            continue

        records.append(
            VideoRecord(
                video_id=video_id,
                title=title,
                channel=channel,
                watched_at=watched_at,
                url=url,
                source="takeout",
            )
        )

    return records, skipped


def _read_from_zip(zip_path: Path) -> tuple[bytes, str]:
    """Extract watch-history content from a Takeout ZIP.

    Tries exact canonical paths first, then falls back to a recursive
    scan for any file named ``watch-history.json`` or ``watch-history.html``.
    Returns (raw_bytes, format) where format is "json" or "html".
    """
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        if _ZIP_JSON_PATH in names:
            return zf.read(_ZIP_JSON_PATH), "json"
        if _ZIP_HTML_PATH in names:
            return zf.read(_ZIP_HTML_PATH), "html"
        # Recursive scan — handle non-standard nesting
        for name in names:
            lower = name.lower()
            if lower.endswith("watch-history.json"):
                return zf.read(name), "json"
            if lower.endswith("watch-history.html"):
                return zf.read(name), "html"
        raise IngesterError(
            f"No watch history found inside {zip_path.name}.\n"
            f"The file only contains: {', '.join(names[:10])}"
            + (" …" if len(names) > 10 else "") +
            "\nMake sure you have the correct Takeout part "
            "(watch history is usually in part 2 or later)."
        )


def _read_from_dir(dir_path: Path) -> tuple[bytes, str]:
    """Scan an extracted Takeout directory for watch-history.{json,html}."""
    for candidate in dir_path.rglob("watch-history.json"):
        return candidate.read_bytes(), "json"
    for candidate in dir_path.rglob("watch-history.html"):
        return candidate.read_bytes(), "html"
    raise IngesterError(
        f"No watch-history.json or watch-history.html found under {dir_path}."
    )


def _apply_days_filter(
    records: list[VideoRecord], days: int
) -> list[VideoRecord]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    return [r for r in records if r.watched_at >= cutoff]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def ingest(
    file_path: Path,
    *,
    days: int | None = None,
    journal_dir: Path,
) -> tuple[dict[str, Path], dict]:
    """Parse *file_path* and merge records into the journal.

    Returns ``(week_map, stats)`` where *week_map* is ``{week: json_path}``
    and *stats* has keys ``total``, ``skipped``, ``kept``, ``weeks``.
    Raises ``IngesterError`` on unrecognised file type or missing ZIP entry.
    """
    if file_path.is_dir():
        raw, fmt = _read_from_dir(file_path)
    else:
        suffix = file_path.suffix.lower()
        if suffix == ".zip":
            raw, fmt = _read_from_zip(file_path)
        elif suffix == ".json":
            raw, fmt = file_path.read_bytes(), "json"
        elif suffix in (".html", ".htm"):
            raw, fmt = file_path.read_bytes(), "html"
        else:
            raise IngesterError(
                f"Unrecognised file type: {file_path.suffix!r}. "
                "Pass a .json, .html, .zip Takeout file, or extracted directory."
            )

    if fmt == "json":
        records, skipped = _parse_json(raw)
    else:
        records, skipped = _parse_html(raw)

    total = len(records)

    if days is not None:
        records = _apply_days_filter(records, days)

    kept = len(records)

    store = JournalStore(journal_dir)
    week_map = store.save_records(records)

    stats = {
        "total": total,
        "skipped": skipped,
        "kept": kept,
        "weeks": len(week_map),
    }

    return {week: journal_dir / f"{week}.json" for week in week_map}, stats
