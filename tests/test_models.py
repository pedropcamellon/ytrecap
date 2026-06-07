"""Tests for models.py — VideoRecord dataclass and error hierarchy."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from core.models import (
    IngesterError,
    JournalError,
    RendererError,
    ScraperError,
    VideoRecord,
    YtrecapError,
)


def _make(video_id="v1", title="T", channel="C", source="live"):
    return VideoRecord(
        video_id=video_id,
        title=title,
        channel=channel,
        watched_at=datetime(2026, 6, 6, 20, 0, tzinfo=timezone.utc),
        url=f"https://www.youtube.com/watch?v={video_id}",
        source=source,
    )


# ---------------------------------------------------------------------------
# VideoRecord
# ---------------------------------------------------------------------------


def test_video_record_is_frozen():
    """Spec: VideoRecord is immutable — shared safely across modules."""
    record = _make()
    with pytest.raises(FrozenInstanceError):
        record.title = "Other"  # type: ignore[misc]


def test_video_record_equality():
    dt = datetime(2026, 6, 6, 20, 0, tzinfo=timezone.utc)
    r1 = VideoRecord("v1", "T", "C", dt, "https://youtube.com/watch?v=v1", "live")
    r2 = VideoRecord("v1", "T", "C", dt, "https://youtube.com/watch?v=v1", "live")
    assert r1 == r2


def test_video_record_is_hashable():
    """Frozen dataclasses are hashable — usable in sets and dict keys."""
    r = _make()
    assert hash(r) is not None
    assert r in {r}


# ---------------------------------------------------------------------------
# Error hierarchy — spec: all errors are catchable as YtrecapError
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "exc_class",
    [JournalError, RendererError, IngesterError, ScraperError],
)
def test_errors_are_subclass_of_ytrecap_error(exc_class):
    assert issubclass(exc_class, YtrecapError)


def test_errors_are_catchable_as_base():
    with pytest.raises(YtrecapError):
        raise JournalError("boom")
