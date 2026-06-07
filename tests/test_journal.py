"""Tests for journal.py — week_key() and JournalStore.

Each test maps to one acceptance criterion from spec/scraper.SPEC.md
(JSON store) and spec/ingester.SPEC.md (merge rules).
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from core.journal import JournalStore, week_key
from core.models import JournalError


# ---------------------------------------------------------------------------
# week_key
# ---------------------------------------------------------------------------


def test_week_key_mid_year():
    # June 6 2026 falls in week 23
    dt = datetime(2026, 6, 6, 20, 0, tzinfo=timezone.utc)
    assert week_key(dt) == "2026-W23"


def test_week_key_start_of_year():
    # Jan 1 2026 is Thursday — it is in week 1 of 2026
    dt = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    assert week_key(dt) == "2026-W01"


def test_week_key_zero_pads_single_digit_weeks():
    dt = datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)
    key = week_key(dt)
    parts = key.split("-W")
    assert len(parts[1]) == 2  # always two digits


# ---------------------------------------------------------------------------
# load
# ---------------------------------------------------------------------------


def test_load_missing_file_returns_empty_list(tmp_path):
    """Spec: load returns [] when the JSON file does not exist."""
    store = JournalStore(tmp_path)
    assert store.load("2026-W23") == []


def test_load_malformed_json_raises_journal_error(tmp_path):
    bad = tmp_path / "2026-W23.json"
    bad.write_text("not json", encoding="utf-8")
    store = JournalStore(tmp_path)
    with pytest.raises(JournalError):
        store.load("2026-W23")


# ---------------------------------------------------------------------------
# save + load round-trip
# ---------------------------------------------------------------------------


def test_save_and_load_round_trip(tmp_path, make_record):
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, 20, 15, tzinfo=timezone.utc)
    original = [make_record("vid1", "Title", "Channel", dt)]
    store.save("2026-W23", original)

    loaded = store.load("2026-W23")

    assert len(loaded) == 1
    assert loaded[0].video_id == "vid1"
    assert loaded[0].watched_at == dt
    assert loaded[0].title == "Title"
    assert loaded[0].source == "live"


def test_save_creates_journal_dir_if_missing(tmp_path):
    nested = tmp_path / "deep" / "journal"
    store = JournalStore(nested)
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)
    store.save("2026-W23", [])
    assert (nested / "2026-W23.json").exists()


def test_save_is_atomic_no_tmp_file_remains(tmp_path, make_record):
    """Spec: write-then-rename — no .tmp file left after a successful save."""
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)
    store.save("2026-W23", [make_record("v1", "T", "C", dt)])
    assert not list(tmp_path.glob("*.tmp"))


# ---------------------------------------------------------------------------
# merge
# ---------------------------------------------------------------------------


def test_merge_deduplicates_on_video_id(make_record):
    """Spec: same video_id in both lists → one record."""
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)
    existing = [make_record("v1", "T", "C", dt, source="takeout")]
    incoming = [make_record("v1", "T", "C", dt, source="takeout")]
    merged = JournalStore.merge(existing, incoming)
    assert len(merged) == 1


def test_merge_live_wins_over_takeout(make_record):
    """Spec: when same video_id exists in both sources, live record wins."""
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)
    existing = [make_record("v1", "T", "C", dt, source="takeout")]
    incoming = [make_record("v1", "T", "C", dt, source="live")]
    merged = JournalStore.merge(existing, incoming)
    assert len(merged) == 1
    assert merged[0].source == "live"


def test_merge_takeout_does_not_overwrite_live(make_record):
    """Spec: live record is retained even when takeout arrives after."""
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)
    existing = [make_record("v1", "T", "C", dt, source="live")]
    incoming = [make_record("v1", "T", "C", dt, source="takeout")]
    merged = JournalStore.merge(existing, incoming)
    assert merged[0].source == "live"


def test_merge_adds_new_records(make_record):
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)
    existing = [make_record("v1", "T1", "C1", dt)]
    incoming = [make_record("v2", "T2", "C2", dt)]
    merged = JournalStore.merge(existing, incoming)
    assert len(merged) == 2


def test_merge_preserves_existing_when_incoming_empty(make_record):
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)
    existing = [make_record("v1", "T", "C", dt)]
    merged = JournalStore.merge(existing, [])
    assert len(merged) == 1


# ---------------------------------------------------------------------------
# save_records — grouping + merging
# ---------------------------------------------------------------------------


def test_save_records_groups_by_week(tmp_path, make_record):
    """Spec: records grouped by ISO week and written to separate files."""
    store = JournalStore(tmp_path)
    records = [
        make_record("v1", "T1", "C1", datetime(2026, 6, 6, tzinfo=timezone.utc)),   # W23
        make_record("v2", "T2", "C2", datetime(2026, 6, 13, tzinfo=timezone.utc)),  # W24
    ]
    result = store.save_records(records)

    assert set(result.keys()) == {"2026-W23", "2026-W24"}
    assert len(result["2026-W23"]) == 1
    assert len(result["2026-W24"]) == 1


def test_save_records_merges_into_existing(tmp_path, make_record):
    """Spec: subsequent runs merge new records; existing records not overwritten."""
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, tzinfo=timezone.utc)

    store.save("2026-W23", [make_record("v1", "T1", "C1", dt)])
    store.save_records([make_record("v2", "T2", "C2", dt)])

    loaded = store.load("2026-W23")
    assert len(loaded) == 2
    assert {r.video_id for r in loaded} == {"v1", "v2"}
