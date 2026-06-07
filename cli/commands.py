from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.text import Text

from core import config
from core.journal import week_key
from datetime import datetime, timezone
from core.models import IngesterError, RendererError, ScraperError
from output.renderer import Renderer
import sys

console = Console()
err_console = Console(stderr=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def current_week() -> str:
    return week_key(datetime.now(timezone.utc))


def print_success(label: str, path: Path) -> None:
    console.print(f"  [green]✓[/green] {label}: [bold]{path}[/bold]")


def die(msg: str, code: int = 1) -> None:
    err_console.print(f"[bold red]Error:[/bold red] {msg}")
    sys.exit(code)


def validate_days(days: int) -> None:
    if days <= 0:
        err_console.print(
            "[bold red]Usage error:[/bold red] --days must be a positive integer."
        )
        sys.exit(2)


def resolve_takeout_file(file_arg: str | None, data_dir: Path) -> Path:
    if file_arg:
        p = Path(file_arg)
        if not p.exists():
            die(f"File not found: {p}")
        return p
    for ext in ("*.zip", "*.json", "*.html"):
        matches = list(data_dir.glob(ext))
        if matches:
            return matches[0]
    die(
        f"No Takeout file found in {data_dir}. "
        "Pass --file PATH or drop a .zip/.json/.html into data/."
    )


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_render(week: str, journal_dir: Path) -> None:
    renderer = Renderer(journal_dir)
    with console.status(f"[cyan]Rendering {week}…"):
        try:
            md_path = renderer.render(week)
        except RendererError as exc:
            die(str(exc))
    print_success("Markdown", md_path)


def cmd_ingest(
    file_arg: str | None,
    days: int | None,
    data_dir: Path,
    journal_dir: Path,
) -> None:
    from ingestion.ingester import ingest  # lazy — no playwright needed

    takeout_path = resolve_takeout_file(file_arg, data_dir)
    console.print(f"[cyan]→[/cyan] Source: [bold]{takeout_path}[/bold]")

    with console.status("[cyan]Locating watch history inside archive…[/cyan]"):
        # ingest() itself does the locate+parse; we split feedback via a callback
        try:
            weeks, stats = ingest(takeout_path, days=days, journal_dir=journal_dir)
        except IngesterError as exc:
            die(str(exc))

    console.print(
        f"[cyan]→[/cyan] Parsed [bold]{stats['total']}[/bold] records  "
        f"([dim]skipped {stats['skipped']}[/dim])"
    )
    if days is not None:
        console.print(
            f"[cyan]→[/cyan] After {days}-day filter: [bold]{stats['kept']}[/bold] records"
        )
    console.print(f"[cyan]→[/cyan] Saved to [bold]{stats['weeks']}[/bold] week(s)")

    for week, json_path in weeks.items():
        print_success(f"JSON ({week})", json_path)

    cmd_render(current_week(), journal_dir)


def cmd_scrape(days: int, headless: bool, journal_dir: Path) -> None:
    from ingestion.scraper import scrape  # lazy — needs playwright
    from ingestion.auth import get_context

    with console.status("[cyan]Authenticating…"):
        try:
            context = get_context(headless=headless)
        except ScraperError as exc:
            die(str(exc))

    console.print("[cyan]→[/cyan] Scraping…")
    try:
        weeks = scrape(context, days=days, journal_dir=journal_dir)
    except ScraperError as exc:
        die(str(exc))

    for week, json_path in weeks.items():
        print_success(f"JSON ({week})", json_path)


def cmd_run(days: int, headless: bool, journal_dir: Path) -> None:
    cmd_scrape(days, headless, journal_dir)
    cmd_render(current_week(), journal_dir)
