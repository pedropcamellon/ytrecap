"""Tests for scraper.py — unit tests using mock DOM data.

No real browser is launched. All Playwright interactions are mocked.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from ingestion.scraper import (
    _extract_video_id,
    _item_to_record,
    _parse_section_label,
    scrape,
)
from core.models import ScraperError

TODAY = date(2026, 6, 7)
NOW = datetime(2026, 6, 7, 12, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# _extract_video_id
# ---------------------------------------------------------------------------


def test_extract_watch_url():
    assert _extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"


def test_extract_shorts_url():
    assert _extract_video_id("https://www.youtube.com/shorts/VjzdrAu9hiQ") == "VjzdrAu9hiQ"


def test_extract_relative_watch():
    assert _extract_video_id("/watch?v=abc123") == "abc123"


def test_extract_none_returns_none():
    assert _extract_video_id(None) is None


def test_extract_channel_url_returns_none():
    assert _extract_video_id("https://www.youtube.com/channel/UC123") is None


# ---------------------------------------------------------------------------
# _parse_section_label
# ---------------------------------------------------------------------------


def test_section_today():
    assert _parse_section_label("Today", TODAY) == TODAY


def test_section_yesterday():
    assert _parse_section_label("Yesterday", TODAY) == TODAY - timedelta(days=1)


def test_section_month_day():
    result = _parse_section_label("June 1", TODAY)
    assert result == date(2026, 6, 1)


def test_section_with_weekday_prefix():
    result = _parse_section_label("Sunday, June 1", TODAY)
    assert result == date(2026, 6, 1)


def test_section_explicit_year():
    result = _parse_section_label("June 1, 2025", TODAY)
    assert result == date(2025, 6, 1)


def test_section_empty_returns_none():
    assert _parse_section_label("", TODAY) is None


def test_section_future_date_rolls_back_year():
    # "December 31" on June 7 2026 → Dec 31 2025
    result = _parse_section_label("December 31", TODAY)
    assert result == date(2025, 12, 31)


# ---------------------------------------------------------------------------
# _item_to_record
# ---------------------------------------------------------------------------


def _raw(
    url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    title="Never Gonna Give You Up",
    channel="Rick Astley",
):
    return {"url": url, "title": title, "channel": channel}


def test_item_to_record_basic():
    r = _item_to_record(_raw(), date(2026, 6, 6), NOW)
    assert r is not None
    assert r.video_id == "dQw4w9WgXcQ"
    assert r.title == "Never Gonna Give You Up"
    assert r.channel == "Rick Astley"
    assert r.source == "live"
    assert r.watched_at == datetime(2026, 6, 6, tzinfo=timezone.utc)


def test_item_to_record_shorts_normalised_to_watch_url():
    r = _item_to_record(_raw(url="https://www.youtube.com/shorts/VjzdrAu9hiQ"), TODAY, NOW)
    assert r is not None
    assert "watch?v=VjzdrAu9hiQ" in r.url
    assert r.source == "live_short"


def test_item_to_record_missing_title_returns_none():
    assert _item_to_record(_raw(title=""), TODAY, NOW) is None


def test_item_to_record_missing_channel_returns_none():
    assert _item_to_record(_raw(channel=""), TODAY, NOW) is None


def test_item_to_record_bad_url_returns_none():
    assert _item_to_record(_raw(url="https://youtube.com/channel/UC123"), TODAY, NOW) is None


def test_item_to_record_none_section_date_uses_now():
    r = _item_to_record(_raw(), None, NOW)
    assert r is not None
    assert r.watched_at.date() == NOW.date()


# ---------------------------------------------------------------------------
# scrape() — mocked page using sections snapshot format
# ---------------------------------------------------------------------------


def _make_mock_context(sections: list[dict], status: int = 200):
    page = MagicMock()
    page.goto.return_value = MagicMock(status=status)
    page.wait_for_load_state.return_value = None
    page.wait_for_selector.return_value = None
    page.evaluate.return_value = sections
    page.wait_for_timeout.return_value = None
    page.close.return_value = None
    context = MagicMock()
    context.new_page.return_value = page
    return context, page


def _section(label: str, *urls) -> dict:
    return {
        "label": label,
        "items": [
            {"url": u, "title": f"Title {i}", "channel": "Chan"}
            for i, u in enumerate(urls)
        ],
    }


def test_scrape_collects_records_from_sections(tmp_path):
    sections = [
        _section("Today", "https://www.youtube.com/watch?v=aaaaaaaaaaA"),
        _section("Yesterday", "https://www.youtube.com/watch?v=bbbbbbbbbbb"),
        # Older than 7 days — triggers stop on next eval
        _section("May 30", "https://www.youtube.com/watch?v=ccccccccccc"),
    ]
    context, _ = _make_mock_context(sections)
    result = scrape(context, days=7, journal_dir=tmp_path)
    assert len(result) >= 1


def test_scrape_accepts_shorts_urls(tmp_path):
    sections = [
        _section("Today", "https://www.youtube.com/shorts/VjzdrAu9hiQ"),
        _section("May 30"),  # triggers cutoff stop
    ]
    context, _ = _make_mock_context(sections)
    result = scrape(context, days=7, journal_dir=tmp_path)
    from core.journal import JournalStore
    store = JournalStore(tmp_path)
    all_records = [r for week in result for r in store.load(week)]
    assert any("watch?v=" in r.url for r in all_records)


def test_scrape_raises_on_403(tmp_path):
    context, _ = _make_mock_context([], status=403)
    with pytest.raises(ScraperError, match="403"):
        scrape(context, days=7, journal_dir=tmp_path)


def test_scrape_raises_when_selector_not_found(tmp_path):
    context, page = _make_mock_context([])
    page.wait_for_selector.side_effect = Exception("Timeout")
    with pytest.raises(ScraperError, match="No watch history"):
        scrape(context, days=7, journal_dir=tmp_path)


def test_scrape_deduplicates_on_video_id(tmp_path):
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    sections = [
        _section("Today", url, url),
        _section("May 30"),
    ]
    context, _ = _make_mock_context(sections)
    result = scrape(context, days=7, journal_dir=tmp_path)
    from core.journal import JournalStore
    store = JournalStore(tmp_path)
    all_records = [r for week in result for r in store.load(week)]
    ids = [r.video_id for r in all_records]
    assert len(ids) == len(set(ids))


def test_scrape_raises_when_no_records_in_window(tmp_path):
    # Only section older than cutoff — no records collected
    sections = [_section("May 30")]
    context, _ = _make_mock_context(sections)
    with pytest.raises(ScraperError, match="No watch history"):
        scrape(context, days=7, journal_dir=tmp_path)
