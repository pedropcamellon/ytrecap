# Architecture

## Diagram

```
                   Playwright         ┌───────────────┐
                ┌─────────────────────▶   auth.py     │  browser profile
                │                     └───────────────┘
┌──────────┐    │  BS4 + DOM          ┌───────────────┐
│ main.py  │    ├────────────────────▶│  scraper.py   │  live history
│  (CLI)   │    │                     └───────┬───────┘
│          │    │  BS4/JSON parse     ┌───────┴───────┐
│  scrape ─┼────┘ ┌──────────────────▶ ingester.py   │  Takeout file
│  ingest ─┼──────┘                  └───────┬───────┘
│          │                                 │ VideoRecord list
│          │                    ┌────────────▼────────────┐
│          │                    │  journal/YYYY-Www.json   │  (source of truth)
│          │                    └────────────┬────────────┘
│  render ─┼────────────────────────────────▶  renderer.py  → .md
│   run   ─┼── scrape + render              │
└──────────┘                                └─────────────────────────────────
```

## JSON as the persistence layer

The weekly JSON file is the **single source of truth**:

- Written by both `scrape` and `ingest` before any rendering.
- Survives interrupted runs and network failures.
- Agent/LLM friendly — structured, versioned, diffable.
- `render` is a pure transformation over it; re-running is free and safe.
- Records from different sources coexist in the same file and are merged on `video_id`.

## Data flow

1. **Live path:** `auth.py` launches Chromium with a persistent profile. `scraper.py` navigates to `youtube.com/feed/history`, scrolls, parses DOM, and normalizes records to `VideoRecord`.
2. **Takeout path:** `ingester.py` parses the Takeout export file (HTML or JSON) and normalizes records to the same `VideoRecord` dataclass. No browser required.
3. Both paths group records by ISO week, merge into `journal/YYYY-Www.json` (dedup on `video_id`), and return the record list.
4. `main.py` orchestrates via sub-commands, renders Rich progress, and writes output atomically.
