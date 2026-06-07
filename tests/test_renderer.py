"""Tests for renderer.py — _build_markdown() (pure) and Renderer (file I/O).

Each test maps to one acceptance criterion from spec/renderer.SPEC.md.
``tz=timezone.utc`` is passed to _build_markdown so date assertions are
timezone-independent — records at noon UTC stay on the same calendar date
in every timezone from UTC-11 to UTC+12.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from core.journal import JournalStore
from core.models import RendererError
from output.renderer import Renderer, _build_markdown, _week_label


# ---------------------------------------------------------------------------
# _week_label — heading format
# ---------------------------------------------------------------------------


def test_week_label_contains_week_number():
    label = _week_label("2026-W23")
    assert "Week 23" in label


def test_week_label_contains_year():
    label = _week_label("2026-W23")
    assert "2026" in label


def test_week_label_uses_en_dash_separator():
    label = _week_label("2026-W23")
    assert "–" in label  # U+2013 EN DASH, not a hyphen


def test_week_label_bounds_match_iso_week():
    """Start and end dates must be the actual Monday and Sunday of the week."""
    from datetime import datetime as dt

    monday = dt.fromisocalendar(2026, 23, 1)
    sunday = dt.fromisocalendar(2026, 23, 7)
    label = _week_label("2026-W23")

    expected_start = monday.strftime("%b") + " " + str(monday.day)
    expected_end = sunday.strftime("%b") + " " + str(sunday.day)
    assert expected_start in label
    assert expected_end in label


# ---------------------------------------------------------------------------
# _build_markdown — entry format
# ---------------------------------------------------------------------------


def test_build_markdown_heading(sample_records):
    md = _build_markdown(sample_records, "2026-W23", tz=timezone.utc)
    assert md.startswith("# Week 23")


def test_build_markdown_entry_uses_middle_dot_separator(make_record):
    """Spec: separator is · (U+00B7), not a hyphen or pipe."""
    r = make_record("v1", "Never Gonna Give You Up", "Rick Astley",
                    datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc))
    md = _build_markdown([r], "2026-W23", tz=timezone.utc)
    assert "Rick Astley · Never Gonna Give You Up" in md


def test_build_markdown_entry_has_two_spaces_after_date(make_record):
    """Spec: ``{Mon DD}  {Channel} · {Title}`` — two spaces after the date."""
    r = make_record("v1", "Title", "Chan",
                    datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc))
    md = _build_markdown([r], "2026-W23", tz=timezone.utc)
    # "Jun 6  Chan · Title"
    assert "Jun 6  Chan" in md


def test_build_markdown_sorted_descending(make_record):
    """Spec: entries sorted by watched_at descending (most recent first)."""
    earlier = make_record("v1", "Earlier", "C",
                          datetime(2026, 6, 6, 10, 0, tzinfo=timezone.utc))
    later = make_record("v2", "Later", "C",
                        datetime(2026, 6, 7, 10, 0, tzinfo=timezone.utc))
    md = _build_markdown([earlier, later], "2026-W23", tz=timezone.utc)
    assert md.index("Later") < md.index("Earlier")


def test_build_markdown_channel_tiebreaker(make_record):
    """Spec: channel ascending as tiebreaker when watched_at is equal."""
    dt = datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc)
    a = make_record("v1", "T1", "Aardvark", dt)
    z = make_record("v2", "T2", "Zebra", dt)
    md = _build_markdown([z, a], "2026-W23", tz=timezone.utc)
    assert md.index("Aardvark") < md.index("Zebra")


def test_build_markdown_day_groups_separated_by_blank_line(make_record):
    """Spec: a blank line separates each calendar day's group."""
    r1 = make_record("v1", "T1", "C1", datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc))
    r2 = make_record("v2", "T2", "C2", datetime(2026, 6, 7, 12, 0, tzinfo=timezone.utc))
    md = _build_markdown([r1, r2], "2026-W23", tz=timezone.utc)
    lines = md.splitlines()
    # There must be at least one blank line in the body (after the heading blank)
    blank_lines = [i for i, ln in enumerate(lines) if ln == "" and i > 1]
    assert blank_lines, "Expected a blank line between day groups"


def test_build_markdown_empty_records_still_renders_heading():
    """Spec: empty week renders a heading without crashing."""
    md = _build_markdown([], "2026-W23", tz=timezone.utc)
    assert md.startswith("# Week 23")


# ---------------------------------------------------------------------------
# Renderer — file I/O
# ---------------------------------------------------------------------------


def test_render_raises_renderer_error_if_json_missing(tmp_path):
    """Spec: raises RendererError if the weekly JSON does not exist."""
    renderer = Renderer(tmp_path)
    with pytest.raises(RendererError, match="2026-W23"):
        renderer.render("2026-W23")


def test_render_writes_md_file(tmp_path, make_record):
    """Spec: render(week) writes journal/{week}.md."""
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc)
    store.save("2026-W23", [make_record("v1", "Title", "Channel", dt)])

    path = Renderer(tmp_path).render("2026-W23")

    assert path.exists()
    assert path.suffix == ".md"
    assert path.name == "2026-W23.md"


def test_render_is_idempotent(tmp_path, make_record):
    """Spec: re-running render overwrites .md cleanly; output is stable."""
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc)
    store.save("2026-W23", [make_record("v1", "Title", "Channel", dt)])

    renderer = Renderer(tmp_path)
    renderer.render("2026-W23")
    first = (tmp_path / "2026-W23.md").read_text(encoding="utf-8")
    renderer.render("2026-W23")
    second = (tmp_path / "2026-W23.md").read_text(encoding="utf-8")

    assert first == second


def test_render_no_tmp_file_remains(tmp_path, make_record):
    """Spec: atomic write — no .tmp file left after a successful render."""
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc)
    store.save("2026-W23", [make_record("v1", "Title", "Channel", dt)])

    Renderer(tmp_path).render("2026-W23")

    assert not list(tmp_path.glob("*.tmp"))


def test_render_output_ends_with_single_newline(tmp_path, make_record):
    """File hygiene: output ends with exactly one newline."""
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc)
    store.save("2026-W23", [make_record("v1", "T", "C", dt)])

    Renderer(tmp_path).render("2026-W23")
    raw = (tmp_path / "2026-W23.md").read_bytes()

    assert raw.endswith(b"\n")
    assert not raw.endswith(b"\n\n")
