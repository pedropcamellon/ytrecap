# main.py (CLI) — Spec

**Responsibility:** Expose three composable sub-commands plus a default `run` that chains them. Each sub-command can be invoked independently, enabling iterative workflows without re-running expensive browser sessions.

## Commands

```
usage: main.py [COMMAND] [OPTIONS]

Commands
  run        (default) scrape → render
  scrape     Authenticate + pull history → JSON only
  ingest     Parse a Takeout file → JSON only (no browser)
  render     JSON → .md  (no browser)

Global options
  --days N                     Days of history to fetch/filter. Default: 7.
                               Applies to: run, scrape, ingest.
  --week YYYY-Www              Target a specific ISO week's JSON (render).
                               Defaults to the current week.
  --file PATH                  Path to Takeout .json, .html, or .zip file (ingest only).
                               Default: first matching file found in data/.
  --headless / --no-headless   Show/hide Chromium window. Default: headless.
```

## Sub-command matrix

| Command  | Reads                   | Writes                  | Browser? |
| -------- | ----------------------- | ----------------------- | -------- |
| `scrape` | YouTube feed (live)     | `journal/YYYY-Www.json` | Yes      |
| `ingest` | Takeout file            | `journal/YYYY-Www.json` | No       |
| `render` | `journal/YYYY-Www.json` | `journal/YYYY-Www.md`   | No       |
| `run`    | YouTube feed (live)     | JSON + `.md`            | Yes      |

## Acceptance Criteria

- `uv run python main.py` (no args) behaves identically to `uv run python main.py run --days 7`.
- `scrape --days 0` or negative values are rejected with a usage error before any browser is launched; exit code `2`.
- `ingest` without `--file` looks for a Takeout file in `data/`; if none is found, exits with a clear error message and code `1`.
- `ingest --file PATH` where PATH does not exist is rejected with a clear error; exit code `1`.
- `render` fails with a clear error if the target weekly JSON does not exist; exit code `1`.
- `render` is idempotent — re-running it overwrites the `.md` cleanly from the JSON.
- All file writes are atomic (write to `<path>.tmp`, then rename) to avoid partial files on interrupt.
- Progress is shown via Rich: spinner during scrape/ingest, final paths printed on success.
- Exit code `0` on success, `1` on any handled error, `2` on usage error.
