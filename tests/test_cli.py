"""Tests for main.py CLI — argument parsing and routing.

Scrape/ingest/auth are not tested here (they need browser/fixtures).
We test: default command, days validation, render routing, ingest file resolution.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from core.journal import JournalStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def run_main(*args: str) -> int:
    """Run main() with the given argv, return the exit code (0 on success)."""
    from cli import main

    with patch.object(sys, "argv", ["ytrecap", *args]):
        try:
            main()
            return 0
        except SystemExit as exc:
            return int(exc.code) if exc.code is not None else 0


# ---------------------------------------------------------------------------
# render command
# ---------------------------------------------------------------------------


def test_render_exits_1_when_json_missing(tmp_path, monkeypatch):
    """Spec: render fails with exit code 1 if weekly JSON does not exist."""
    monkeypatch.setattr("core.config.JOURNAL_DIR", tmp_path)
    code = run_main("render", "--week", "2026-W23")
    assert code == 1


def test_render_exits_0_and_writes_md(tmp_path, monkeypatch, make_record):
    """Spec: render exits 0 and writes .md when JSON exists."""
    monkeypatch.setattr("core.config.JOURNAL_DIR", tmp_path)
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc)
    store.save("2026-W23", [make_record("v1", "Title", "Channel", dt)])

    code = run_main("render", "--week", "2026-W23")

    assert code == 0
    assert (tmp_path / "2026-W23.md").exists()


def test_render_is_idempotent(tmp_path, monkeypatch, make_record):
    """Spec: re-running render produces identical output."""
    monkeypatch.setattr("core.config.JOURNAL_DIR", tmp_path)
    store = JournalStore(tmp_path)
    dt = datetime(2026, 6, 6, 12, 0, tzinfo=timezone.utc)
    store.save("2026-W23", [make_record("v1", "Title", "Channel", dt)])

    run_main("render", "--week", "2026-W23")
    first = (tmp_path / "2026-W23.md").read_text()
    run_main("render", "--week", "2026-W23")
    second = (tmp_path / "2026-W23.md").read_text()

    assert first == second


# ---------------------------------------------------------------------------
# days validation
# ---------------------------------------------------------------------------


def test_scrape_days_zero_exits_2(monkeypatch):
    """Spec: --days 0 rejected with exit code 2 before browser launch."""
    launched = []
    monkeypatch.setattr("cli.commands.cmd_scrape", lambda *a, **kw: launched.append(1))
    code = run_main("scrape", "--days", "0")
    assert code == 2
    assert launched == [], "browser should not have been launched"


def test_scrape_days_negative_exits_2(monkeypatch):
    monkeypatch.setattr("cli.commands.cmd_scrape", lambda *a, **kw: None)
    code = run_main("scrape", "--days", "-1")
    assert code == 2


# ---------------------------------------------------------------------------
# ingest file resolution
# ---------------------------------------------------------------------------


def test_ingest_no_file_in_data_exits_1(tmp_path, monkeypatch):
    """Spec: ingest without --file, nothing in data/ → exit 1."""
    monkeypatch.setattr("core.config.DATA_DIR", tmp_path)
    monkeypatch.setattr("core.config.JOURNAL_DIR", tmp_path)
    code = run_main("ingest")
    assert code == 1


def test_ingest_explicit_missing_file_exits_1(tmp_path, monkeypatch):
    """Spec: --file PATH where PATH does not exist → exit 1."""
    monkeypatch.setattr("core.config.DATA_DIR", tmp_path)
    monkeypatch.setattr("core.config.JOURNAL_DIR", tmp_path)
    code = run_main("ingest", "--file", str(tmp_path / "nonexistent.zip"))
    assert code == 1


# ---------------------------------------------------------------------------
# default command
# ---------------------------------------------------------------------------


def test_no_args_behaves_like_run(monkeypatch):
    """Spec: no args → run --days 7."""
    calls = []

    def fake_run(days, headless, journal_dir):
        calls.append({"days": days, "headless": headless})

    monkeypatch.setattr("cli.commands.cmd_run", fake_run)
    run_main()

    assert len(calls) == 1
    assert calls[0]["days"] == 7
    assert calls[0]["headless"] is False

    assert len(calls) == 1
    assert calls[0]["days"] == 7
    assert calls[0]["headless"] is False
