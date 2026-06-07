# ytrecap

> **⚠️ Archived — POC only.**
> This project has been archived. Two fundamental blockers made it unviable:
> 1. **Playwright scraping is too flaky** — YouTube's DOM changes frequently (new `yt-lockup-view-model` component, dynamic rendering) and the channel/title selectors break silently, returning 0 videos.
> 2. **Google Takeout requires a manual step** that cannot be automated — you must request the export, wait for Google to prepare it (up to 24 hours), then download a ZIP. There is no API.
>
> The architecture, specs, and code are preserved here as a reference.

---

Personal data lives in silos. ytrecap pulls your YouTube watch history — via live browser scrape or Google Takeout — and turns it into clean, structured outputs you can drop into any workspace.

Designed to feed a personal knowledge base (Notion, Obsidian, a plain folder — whatever you use) without locking you into any platform.

- **Consumer-agnostic** — outputs are standard Markdown and JSON; paste, sync, or pipe them wherever you like.
- **Agent / LLM-friendly** — weekly JSON is the source of truth; Markdown is a first-class derived view, not an afterthought.
- **Composable** — browser and render steps are separate commands; skip what you don't need.

---

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/) (package manager)

---

## Installation

```bash
# 1. Clone the repo
git clone https://github.com/pedropcamellon/ytrecap.git
cd ytrecap

# 2. Install dependencies
uv sync

# 3. Install Playwright's Chromium browser
uv run playwright install chromium
```

---

## Usage

```bash
# Default: live scrape + render for the last 7 days
uv run python main.py

# Same, explicit
uv run python main.py run --days 14

# Pull live history only → writes journal/YYYY-Www.json
uv run python main.py scrape --days 7

# Import from a Google Takeout export — reads from data/ by default
uv run python main.py ingest

# Or point to a specific file
uv run python main.py ingest --file ~/Downloads/takeout-20260601.zip

# Import with a date filter
uv run python main.py ingest --file ~/Downloads/takeout-20260601.zip --days 30

# Render an existing JSON to .md (no browser)
uv run python main.py render --week 2026-W23
```

### Sub-commands

| Command | Browser | What it does |
|---|---|---|
| `run` (default) | Yes | scrape → render |
| `scrape` | Yes | fetch live history → `journal/YYYY-Www.json` |
| `ingest` | No | parse Takeout file → `journal/YYYY-Www.json` |
| `render` | No | JSON → `journal/YYYY-Www.md` |

### Options

| Option | Default | Commands |
|---|---|---|
| `--days N` | `7` | `run`, `scrape`, `ingest` |
| `--file PATH` | first file in `data/` | `ingest` |
| `--week YYYY-Www` | current week | `render` |
| `--headless / --no-headless` | headless | `run`, `scrape` |

### First run — Google sign-in

On first launch, a Chromium window opens at `youtube.com`. Sign in to your Google account. ytrecap saves a **browser profile** to `~/.ytrecap/profile/` so subsequent runs are headless and skip login.

---

## Output

Each run writes two files per ISO week to `journal/`:

- `journal/2026-W23.json` — structured records; agent/LLM-friendly, diffable, survives re-runs
- `journal/2026-W23.md` — rendered Markdown; paste into any editor or knowledge base

```markdown
# Week 23 · Jun 2 – Jun 8, 2026

Jun 8  Rick Astley · Never Gonna Give You Up
Jun 8  Kurzgesagt · Why Black Holes Are Weird

Jun 7  Fireship · 100 Seconds of Rust
```

The `.md` format uses a single `#` heading and flat `Date  Channel · Title` lines — no sub-headers, no tables. Pastes cleanly into Notion via `/Markdown`.

---

## Project layout

```
ytrecap/
├── main.py          # CLI entry point — run / scrape / ingest / render / summarize
├── auth.py          # Playwright session & persistent profile management
├── scraper.py       # Live DOM parsing, pagination, dedup, date filtering → JSON
├── ingester.py      # Google Takeout parser (JSON, HTML, ZIP) → JSON
├── renderer.py      # JSON → weekly .md (no network)
├── summarizer.py    # OpenAI chunking & summarization
├── data/            # drop your Takeout .zip / .json / .html here (git-ignored)
├── journal/         # generated .json + .md files (git-ignored)
├── .env.example
└── pyproject.toml
```

---

## Development

```bash
# Run tests (once added)
uv run pytest

# Lint
uv run ruff check .
```
