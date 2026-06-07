# renderer.py — Spec

**Responsibility:** Read a weekly JSON file and write a clean Markdown `.md` file. No browser, no LLM, no network.

## Output format

One file per ISO week: `journal/YYYY-Www.md`.

```markdown
# Week 23 · Jun 2 – Jun 8, 2026

Jun 8  Rick Astley · Never Gonna Give You Up
Jun 8  Kurzgesagt · Why Black Holes Are Weird

Jun 7  Fireship · 100 Seconds of Rust
```

## Formatting rules

- Exactly one `#` heading — the week label (`Week NN · Mon DD – Mon DD, YYYY`). No `##` sub-sections.
- Each entry is a single line: `{Mon DD}  {Channel} · {Title}` — two spaces after the date, `·` (U+00B7) as separator.
- Entries sorted by `watched_at` descending (most recent first); channel ascending as tiebreaker.
- A blank line separates each calendar day's group.
- Dates rendered in the system local timezone; records stored internally as UTC.

## Acceptance Criteria

- `render(week)` reads `journal/{week}.json` and writes `journal/{week}.md`.
- If the JSON file does not exist, raises `RendererError` with a clear message.
- The operation is idempotent — re-running overwrites the `.md` cleanly from the JSON.
- All file writes are atomic: write to `<path>.tmp`, then rename, to avoid partial files on interrupt.
