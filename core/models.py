from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass(frozen=True)
class VideoRecord:
    """Shared data contract used by all modules.

    Always UTC-aware: ``watched_at`` must carry timezone info.
    ``source`` is informational; it does not affect rendering or dedup keys.
    """

    video_id: str  # YouTube 11-char ID
    title: str
    channel: str
    watched_at: datetime  # UTC-aware
    url: str
    source: Literal["live", "live_short", "takeout"]


# ---------------------------------------------------------------------------
# Error hierarchy
# ---------------------------------------------------------------------------


class YtrecapError(Exception):
    """Base exception for all ytrecap domain errors."""


class JournalError(YtrecapError):
    """Raised by JournalStore on I/O or format errors."""


class RendererError(YtrecapError):
    """Raised by Renderer when the source JSON is missing or invalid."""


class IngesterError(YtrecapError):
    """Raised by ingester on missing or unparseable Takeout files."""


class ScraperError(YtrecapError):
    """Raised by scraper on network or DOM errors."""



