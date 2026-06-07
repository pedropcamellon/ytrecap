# scraper.py — Spec

**Responsibility:** Return a deduplicated, date-filtered list of watched videos from the live YouTube history feed.

## VideoRecord dataclass

```python
@dataclass
class VideoRecord:
    video_id: str        # YouTube video ID (11 chars)
    title: str
    channel: str
    watched_at: datetime # UTC-normalised; time set to midnight if not available
    url: str
    source: str          # "live" | "takeout"
```

> `VideoRecord` is the shared data contract used by all modules. It is defined here and imported everywhere else.

## JSON store format

One file per ISO week at `journal/YYYY-Www.json`:

```json
{
  "week": "2026-W23",
  "generated_at": "2026-06-07T14:00:00Z",
  "videos": [
    {
      "video_id": "dQw4w9WgXcQ",
      "title": "Never Gonna Give You Up",
      "channel": "Rick Astley",
      "watched_at": "2026-06-06T20:15:00Z",
      "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
      "source": "live"
    }
  ]
}
```

- `source` is informational; it does not affect dedup, rendering, or summarization.
- When the same `video_id` exists in both live and Takeout data, the **live record wins** (more precise timestamp).
- The JSON file is written before the LLM step and survives even if summarization fails.
- Subsequent runs merge new records into the existing weekly JSON (dedup on `video_id`).

## Scrolling strategy

Scroll `window.scrollY` in increments; stop when no new items appear after 3 consecutive scrolls or all visible items are older than `cutoff_date`.

## Acceptance Criteria

- `scrape(context, days=7)` returns only videos whose `watched_at` falls within the last `N` days (inclusive of today, exclusive of `now - N days`).
- Watching the same video twice in the window produces one `VideoRecord` (dedup on `video_id`).
- Records are grouped by ISO week and written to `journal/YYYY-Www.json` before returning.
- If a weekly JSON file already exists, new records are merged in (dedup on `video_id`); existing records are not overwritten.
- If the history feed is empty or inaccessible, `scrape` raises `ScraperError` with a human-readable message.
- Title and channel fields are non-empty strings; records with missing title are discarded with a warning.
