# ingester.py — Spec

**Responsibility:** Parse a Google Takeout export file and return a list of `VideoRecord` objects. No browser, no network.

## Default file location

`data/` inside the project root. On `ingest`, the tool scans `data/` for any `.zip`, `.json`, or `.html` file and uses the first match. Pass `--file PATH` to override with any path.

## Supported Takeout formats

| Format | File inside ZIP                                                | How to get it                              |
| ------ | -------------------------------------------------------------- | ------------------------------------------ |
| JSON   | `Takeout/YouTube and YouTube Music/history/watch-history.json` | Select "JSON" format at takeout.google.com |
| HTML   | `Takeout/YouTube and YouTube Music/history/watch-history.html` | Default export format                      |

## JSON entry shape (Google's format)

```json
{
  "title": "Watched Never Gonna Give You Up",
  "titleUrl": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
  "subtitles": [{ "name": "Rick Astley" }],
  "time": "2026-06-06T20:15:00.000Z"
}
```

- `video_id` is extracted from the `v=` query parameter of `titleUrl`.
- Title is normalized by stripping the `"Watched "` prefix.
- `channel` comes from `subtitles[0].name`; records with no subtitle (e.g. deleted videos) are discarded with a warning.
- Records with no `titleUrl` or unparseable `video_id` are discarded with a warning.

## HTML parsing

BeautifulSoup locates each `.content-cell.mdl-cell--6-col` block; title link, channel link, and timestamp are extracted from child elements.

## `--days` filter

Applied after parsing — only records within the requested window are returned and written to JSON.

## Acceptance Criteria

- `ingest(file_path=None, days=None)` resolves the file in order: explicit `file_path` argument → first `.zip`/`.json`/`.html` found in `data/`. Raises `IngesterError` if nothing is found.
- When `file_path` is provided, it accepts a `.json`, `.html`, or `.zip` file and returns a list of `VideoRecord` objects with `source="takeout"`.
- When `days` is given, only records within the window are returned; when `None`, all records in the file are returned.
- Records are grouped by ISO week and merged into `journal/YYYY-Www.json` (dedup on `video_id`; live record wins on conflict).
- Deleted-video entries (no `titleUrl`, empty subtitle list, or `titleUrl` is not a `youtube.com/watch` URL) are silently discarded; a final count is printed: `Skipped N entries (deleted or unrecognised)`.
- Passing a ZIP file directly (the raw Takeout download) is supported; `ingester` locates the correct file inside the archive automatically.
- If the expected file is not found inside the ZIP, `ingester` raises `IngesterError` with a clear message listing what was found.
