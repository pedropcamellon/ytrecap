"""Tests for ingester.py — all spec acceptance criteria.

Fixture files are built in-memory (no real Takeout data needed).
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from ingestion.ingester import _parse_html, _parse_json, ingest
from core.models import IngesterError


# ---------------------------------------------------------------------------
# Fixture builders
# ---------------------------------------------------------------------------


def _json_entry(
    title="Watched Never Gonna Give You Up",
    url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    channel="Rick Astley",
    time="2026-06-06T20:15:00.000Z",
) -> dict:
    return {
        "title": title,
        "titleUrl": url,
        "subtitles": [{"name": channel}],
        "time": time,
    }


def _json_bytes(*entries) -> bytes:
    return json.dumps(list(entries)).encode()


def _html_bytes(rows: list[tuple[str, str, str, str]]) -> bytes:
    """Build minimal Takeout HTML with one cell per (video_url, title, channel_url, channel, timestamp)."""
    cells = ""
    for video_url, title, channel_url, channel, timestamp in rows:
        cells += f"""
        <div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">
          <a href="{video_url}">{title}</a>
          <br>
          <a href="{channel_url}">{channel}</a>
          <br>
          {timestamp}
        </div>
        """
    return f"<html><body>{cells}</body></html>".encode()


def _make_zip(inner_path: str, content: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(inner_path, content)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# _parse_json
# ---------------------------------------------------------------------------


def test_parse_json_basic():
    raw = _json_bytes(_json_entry())
    records, skipped = _parse_json(raw)
    assert len(records) == 1
    assert skipped == 0
    r = records[0]
    assert r.video_id == "dQw4w9WgXcQ"
    assert r.title == "Never Gonna Give You Up"
    assert r.channel == "Rick Astley"
    assert r.source == "takeout"
    assert r.watched_at.tzinfo is not None


def test_parse_json_strips_watched_prefix():
    raw = _json_bytes(_json_entry(title="Watched Something Cool"))
    records, _ = _parse_json(raw)
    assert records[0].title == "Something Cool"


def test_parse_json_discards_no_subtitle():
    entry = _json_entry()
    entry["subtitles"] = []
    raw = _json_bytes(entry)
    records, skipped = _parse_json(raw)
    assert records == []
    assert skipped == 1


def test_parse_json_discards_no_title_url():
    entry = _json_entry()
    del entry["titleUrl"]
    raw = _json_bytes(entry)
    records, skipped = _parse_json(raw)
    assert records == []
    assert skipped == 1


def test_parse_json_discards_non_watch_url():
    entry = _json_entry(url="https://www.youtube.com/channel/UC123")
    raw = _json_bytes(entry)
    records, skipped = _parse_json(raw)
    assert records == []
    assert skipped == 1


def test_parse_json_multiple_entries():
    raw = _json_bytes(_json_entry(), _json_entry(url="https://www.youtube.com/watch?v=AAAAAAAAAAA", channel="Other"))
    records, skipped = _parse_json(raw)
    assert len(records) == 2
    assert skipped == 0


# ---------------------------------------------------------------------------
# _parse_html
# ---------------------------------------------------------------------------


def test_parse_html_basic():
    raw = _html_bytes([
        (
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "Never Gonna Give You Up",
            "https://www.youtube.com/channel/UC123",
            "Rick Astley",
            "Jun 6, 2026, 8:15:00 PM UTC",
        )
    ])
    records, skipped = _parse_html(raw)
    assert len(records) == 1
    assert skipped == 0
    r = records[0]
    assert r.video_id == "dQw4w9WgXcQ"
    assert r.title == "Never Gonna Give You Up"
    assert r.channel == "Rick Astley"
    assert r.source == "takeout"


def test_parse_html_discards_non_watch_url():
    raw = _html_bytes([
        (
            "https://www.youtube.com/channel/UC123",
            "Some Channel",
            "https://www.youtube.com/channel/UC123",
            "Rick Astley",
            "Jun 6, 2026, 8:15:00 PM UTC",
        )
    ])
    records, skipped = _parse_html(raw)
    assert records == []
    assert skipped == 1


# ---------------------------------------------------------------------------
# ingest — ZIP auto-locate
# ---------------------------------------------------------------------------


def test_ingest_zip_json_format(tmp_path):
    inner = _json_bytes(_json_entry())
    zip_bytes = _make_zip(
        "Takeout/YouTube and YouTube Music/history/watch-history.json", inner
    )
    zip_path = tmp_path / "takeout.zip"
    zip_path.write_bytes(zip_bytes)

    result, _ = ingest(zip_path, journal_dir=tmp_path)

    assert len(result) == 1
    assert all(p.exists() for p in result.values())


def test_ingest_zip_html_format(tmp_path):
    inner = _html_bytes([
        (
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "Never Gonna Give You Up",
            "https://www.youtube.com/channel/UC123",
            "Rick Astley",
            "Jun 6, 2026, 8:15:00 PM UTC",
        )
    ])
    zip_bytes = _make_zip(
        "Takeout/YouTube and YouTube Music/history/watch-history.html", inner
    )
    zip_path = tmp_path / "takeout.zip"
    zip_path.write_bytes(zip_bytes)

    result, _ = ingest(zip_path, journal_dir=tmp_path)
    assert len(result) == 1


def test_ingest_zip_missing_watch_history_raises(tmp_path):
    zip_bytes = _make_zip("Takeout/somefile.txt", b"irrelevant")
    zip_path = tmp_path / "bad.zip"
    zip_path.write_bytes(zip_bytes)

    with pytest.raises(IngesterError, match="No watch history found"):
        ingest(zip_path, journal_dir=tmp_path)


def test_ingest_json_file_directly(tmp_path):
    json_path = tmp_path / "watch-history.json"
    json_path.write_bytes(_json_bytes(_json_entry()))

    result, _ = ingest(json_path, journal_dir=tmp_path)
    assert len(result) == 1


def test_ingest_unsupported_extension_raises(tmp_path):
    bad = tmp_path / "history.csv"
    bad.write_text("garbage")
    with pytest.raises(IngesterError, match="Unrecognised file type"):
        ingest(bad, journal_dir=tmp_path)


# ---------------------------------------------------------------------------
# --days filter
# ---------------------------------------------------------------------------


def test_ingest_days_filter_excludes_old_records(tmp_path):
    old_time = (datetime.now(timezone.utc) - timedelta(days=30)).strftime(
        "%Y-%m-%dT%H:%M:%S.000Z"
    )
    json_path = tmp_path / "watch-history.json"
    json_path.write_bytes(_json_bytes(_json_entry(time=old_time)))

    result, _ = ingest(json_path, days=7, journal_dir=tmp_path)
    # No records within 7 days → no weeks written
    assert result == {}


def test_ingest_days_filter_includes_recent_records(tmp_path):
    recent_time = (datetime.now(timezone.utc) - timedelta(days=1)).strftime(
        "%Y-%m-%dT%H:%M:%S.000Z"
    )
    json_path = tmp_path / "watch-history.json"
    json_path.write_bytes(_json_bytes(_json_entry(time=recent_time)))

    result, _ = ingest(json_path, days=7, journal_dir=tmp_path)
    assert len(result) == 1


def test_ingest_no_days_filter_returns_all(tmp_path):
    old_time = (datetime.now(timezone.utc) - timedelta(days=365)).strftime(
        "%Y-%m-%dT%H:%M:%S.000Z"
    )
    json_path = tmp_path / "watch-history.json"
    json_path.write_bytes(_json_bytes(_json_entry(time=old_time)))

    result, _ = ingest(json_path, days=None, journal_dir=tmp_path)
    assert len(result) == 1


# ---------------------------------------------------------------------------
# dedup / merge
# ---------------------------------------------------------------------------


def test_ingest_merges_into_existing_journal(tmp_path):
    from core.journal import JournalStore
    from core.models import VideoRecord

    store = JournalStore(tmp_path)
    existing = VideoRecord(
        video_id="dQw4w9WgXcQ",
        title="Never Gonna Give You Up",
        channel="Rick Astley",
        watched_at=datetime(2026, 6, 6, 20, 15, tzinfo=timezone.utc),
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        source="live",
    )
    store.save("2026-W23", [existing])

    json_path = tmp_path / "watch-history.json"
    json_path.write_bytes(_json_bytes(_json_entry()))
    ingest(json_path, journal_dir=tmp_path)

    # live record must survive (live wins over takeout)
    loaded = store.load("2026-W23")
    assert len(loaded) == 1
    assert loaded[0].source == "live"
