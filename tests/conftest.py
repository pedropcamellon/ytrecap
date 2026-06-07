from __future__ import annotations

from datetime import datetime, timezone

import pytest

from core.models import VideoRecord


# ---------------------------------------------------------------------------
# Factory fixture — returns a callable so every test can call make_record(...)
# ---------------------------------------------------------------------------


@pytest.fixture
def make_record():
    def _factory(
        video_id: str,
        title: str,
        channel: str,
        watched_at: datetime,
        source: str = "live",
    ) -> VideoRecord:
        return VideoRecord(
            video_id=video_id,
            title=title,
            channel=channel,
            watched_at=watched_at,
            url=f"https://www.youtube.com/watch?v={video_id}",
            source=source,
        )

    return _factory


# ---------------------------------------------------------------------------
# Shared sample data fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_records(make_record):
    utc = timezone.utc
    return [
        make_record(
            "vid1",
            "Never Gonna Give You Up",
            "Rick Astley",
            datetime(2026, 6, 6, 20, 15, tzinfo=utc),
        ),
        make_record(
            "vid2",
            "Why Black Holes Are Weird",
            "Kurzgesagt",
            datetime(2026, 6, 7, 14, 0, tzinfo=utc),
        ),
        make_record(
            "vid3",
            "100 Seconds of Rust",
            "Fireship",
            datetime(2026, 6, 7, 10, 0, tzinfo=utc),
        ),
    ]
