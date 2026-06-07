from __future__ import annotations

from datetime import datetime, tzinfo
from pathlib import Path

from core.journal import JournalStore
from core.models import RendererError, VideoRecord


# ---------------------------------------------------------------------------
# Pure helpers (no I/O — fully unit-testable)
# ---------------------------------------------------------------------------


def _week_bounds(week: str) -> tuple[datetime, datetime]:
    """Return the Monday and Sunday of *week* as naive local datetimes."""
    year_str, w_str = week.split("-W")
    year, w = int(year_str), int(w_str)
    monday = datetime.fromisocalendar(year, w, 1)
    sunday = datetime.fromisocalendar(year, w, 7)
    return monday, sunday


def _week_label(week: str) -> str:
    """Return a human heading, e.g. ``'Week 23 · Jun 1 – Jun 7, 2026'``."""
    _, w_str = week.split("-W")
    monday, sunday = _week_bounds(week)
    start = monday.strftime("%b") + " " + str(monday.day)
    end = sunday.strftime("%b") + " " + str(sunday.day)
    return f"Week {int(w_str)} · {start} – {end}, {monday.year}"


def _local_date_key(dt: datetime, tz: tzinfo | None) -> tuple[int, int, int]:
    local = dt.astimezone(tz)
    return (local.year, local.month, local.day)


def _format_date(dt: datetime, tz: tzinfo | None) -> str:
    local = dt.astimezone(tz)
    return local.strftime("%b") + " " + str(local.day)


def _build_markdown(
    records: list[VideoRecord],
    week: str,
    tz: tzinfo | None = None,
) -> str:
    """Return the video-entry section as a Markdown string (no LLM paragraph).

    *tz* defaults to the system local timezone; pass ``timezone.utc`` in tests
    to avoid date-shift across timezone boundaries.
    """
    label = _week_label(week)

    sorted_records = sorted(
        records,
        key=lambda r: (-r.watched_at.timestamp(), r.channel),
    )

    # Group consecutive records by their local calendar date
    groups: list[list[str]] = []
    current_key: tuple[int, int, int] | None = None
    current_group: list[str] = []

    for record in sorted_records:
        dk = _local_date_key(record.watched_at, tz)
        date_str = _format_date(record.watched_at, tz)
        if dk != current_key:
            if current_group:
                groups.append(current_group)
            current_key = dk
            current_group = []
        current_group.append(f"{date_str}  {record.channel} · {record.title}")

    if current_group:
        groups.append(current_group)

    # Build output lines
    parts: list[str] = [f"# {label}", ""]
    for i, group in enumerate(groups):
        parts.extend(group)
        if i < len(groups) - 1:
            parts.append("")  # blank line between day groups

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------


class Renderer:
    """Reads a weekly JSON file and writes a Markdown ``.md`` file.

    ``journal_dir`` is injected so the renderer is testable with
    ``pytest``'s ``tmp_path`` fixture without touching real files.
    """

    def __init__(self, journal_dir: Path) -> None:
        self.journal_dir = journal_dir
        self._store = JournalStore(journal_dir)

    def render(self, week: str) -> Path:
        """Render *week* JSON → ``.md``, preserving any existing LLM paragraph.

        Raises:
            RendererError: if the JSON file for *week* does not exist.
        """
        json_path = self.journal_dir / f"{week}.json"
        if not json_path.exists():
            raise RendererError(
                f"No journal file found for week {week!r}. "
                f"Run 'scrape' or 'ingest' first."
            )

        records = self._store.load(week)
        md_path = self.journal_dir / f"{week}.md"

        body = _build_markdown(records, week)
        content = body.rstrip() + "\n"

        tmp = md_path.with_suffix(".md.tmp")
        try:
            tmp.write_text(content, encoding="utf-8")
            tmp.rename(md_path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

        return md_path
