# Configuration, Errors, Testing & Future — Spec

## Environment variables

All configuration via `.env` or environment variables. No config file format beyond `.env`.

| Variable                    | Required | Default              | Description                        |
| --------------------------- | -------- | -------------------- | ---------------------------------- |
| `YTRECAP_PROFILE_DIR`       | No       | `~/.ytrecap/profile` | Playwright persistent profile path |
| `YTRECAP_MAX_SCROLL_ROUNDS` | No       | `50`                 | Hard cap on scroll iterations      |

## Error handling & edge cases

| Scenario                                         | Behaviour                                                           |
| ------------------------------------------------ | ------------------------------------------------------------------- |
| Google login required (headless)                 | Re-launch visible, prompt user, wait up to 5 min                    |
| History page returns 0 items                     | Exit with message "No watch history found for this period."         |
| Network timeout during scrape                    | Raise `ScraperError`; CLI prints error and exits code 1             |
| Partial file on keyboard interrupt               | `.tmp` file is cleaned up via `atexit` handler                      |
| Takeout file not found / wrong path              | `IngesterError` with clear message; exit code 1                     |
| Takeout ZIP missing expected file                | `IngesterError` lists files found inside the ZIP                    |
| Takeout entry has no `titleUrl`                  | Silently discarded; count reported at end                           |
| Takeout entry is a deleted video                 | Silently discarded; count reported at end                           |
| Conflict: same `video_id` in both live + Takeout | Live record retained (more precise timestamp)                       |

## Testing strategy

> Tests are not yet written. This section defines what must be covered before v1.0.

| Module        | Test type                  | Key cases                                                                                                      |
| ------------- | -------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `scraper.py`  | Unit (mock DOM)            | Date filtering, dedup, missing-title discard, empty feed                                                       |
| `ingester.py` | Unit (fixture files)       | JSON format, HTML format, ZIP auto-locate, deleted-video discard, `--days` filter, live-wins-on-conflict merge |
| `auth.py`     | Integration (real browser) | Fresh profile → login prompt, valid profile → headless, stale → re-auth                                        |
| `main.py`     | E2E (recorded fixture)     | Full run, `ingest` from fixture ZIP, `render` idempotency, bad `--days` value                                  |

## Out-of-scope / future considerations

- Direct Notion API upload (post-v1).
- LLM-powered summaries as an opt-in plugin (post-v1).
- Support for Firefox or WebKit profiles.
- Scheduled / cron mode.
- Multi-account support.
- Persistent local history database for trend analysis.
