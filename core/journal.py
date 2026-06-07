from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.models import JournalError, VideoRecord


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def week_key(dt: datetime) -> str:
    """Return ISO week string for *dt*, e.g. ``'2026-W23'``."""
    iso = dt.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def week_date_range(week: str) -> tuple[date, date]:
    """Return (monday, sunday) for the given ISO week string e.g. '2026-W23'."""
    year, w = week.split("-W")
    monday = date.fromisocalendar(int(year), int(w), 1)
    return monday, monday + timedelta(days=6)


def _record_to_dict(r: VideoRecord) -> dict:
    return {
        "video_id": r.video_id,
        "title": r.title,
        "channel": r.channel,
        "watched_at": r.watched_at.isoformat(),
        "url": r.url,
        "source": r.source,
    }


def _record_from_dict(d: dict) -> VideoRecord:
    return VideoRecord(
        video_id=d["video_id"],
        title=d["title"],
        channel=d["channel"],
        watched_at=datetime.fromisoformat(d["watched_at"]),
        url=d["url"],
        source=d["source"],
    )


# ---------------------------------------------------------------------------
# JournalStore
# ---------------------------------------------------------------------------


class JournalStore:
    """Read, merge, and persist weekly JSON journal files.

    Each file lives at ``{journal_dir}/{week}.json``, e.g.
    ``journal/2026-W23.json``.  ``journal_dir`` is injected so the store is
    fully testable without touching the real filesystem.
    """

    def __init__(self, journal_dir: Path) -> None:
        self.journal_dir = journal_dir

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load(self, week: str) -> list[VideoRecord]:
        """Return records for *week*, or ``[]`` if the file does not exist."""
        path = self._path(week)
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return [_record_from_dict(v) for v in data["videos"]]
        except (KeyError, ValueError) as exc:
            raise JournalError(f"Malformed journal file: {path}") from exc

    @staticmethod
    def merge(
        existing: list[VideoRecord],
        incoming: list[VideoRecord],
    ) -> list[VideoRecord]:
        """Merge *incoming* into *existing*.

        Dedup on ``video_id``.  Live record wins on conflict — it carries a
        more precise timestamp than a Takeout entry for the same video.
        """
        by_id: dict[str, VideoRecord] = {r.video_id: r for r in existing}
        for record in incoming:
            current = by_id.get(record.video_id)
            if current is None or record.source == "live":
                by_id[record.video_id] = record
        return list(by_id.values())

    def save(self, week: str, records: list[VideoRecord]) -> None:
        """Persist *records* for *week* atomically (write-then-rename)."""
        path = self._path(week)
        path.parent.mkdir(parents=True, exist_ok=True)
        monday, sunday = week_date_range(week)
        payload = {
            "week": week,
            "week_start": monday.isoformat(),
            "week_end": sunday.isoformat(),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "videos": [_record_to_dict(r) for r in records],
        }
        tmp = path.with_suffix(".json.tmp")
        try:
            tmp.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.rename(path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

    def save_records(
        self, records: list[VideoRecord]
    ) -> dict[str, list[VideoRecord]]:
        """Group *records* by ISO week, merge with existing, persist each week.

        Returns a mapping of ``week → merged records`` for every affected week.
        """
        by_week: dict[str, list[VideoRecord]] = {}
        for record in records:
            key = week_key(record.watched_at)
            by_week.setdefault(key, []).append(record)

        result: dict[str, list[VideoRecord]] = {}
        for week, new_records in by_week.items():
            existing = self.load(week)
            merged = self.merge(existing, new_records)
            self.save(week, merged)
            result[week] = merged
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _path(self, week: str) -> Path:
        return self.journal_dir / f"{week}.json"
