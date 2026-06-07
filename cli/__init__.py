from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from core import config
from core.models import YtrecapError
from cli import commands


console = Console()
err_console = Console(stderr=True)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ytrecap",
        description="Turn your YouTube watch history into structured weekly Markdown.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Run without arguments to scrape the last 7 days and render to .md.\n"
            "All outputs land in journal/  (git-ignored)."
        ),
    )

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    run_p = sub.add_parser("run", help="scrape → render  (default)")
    run_p.add_argument("--days", type=int, default=7, metavar="N")
    run_p.add_argument("--headless", action=argparse.BooleanOptionalAction, default=False)

    scrape_p = sub.add_parser("scrape", help="fetch live history → JSON only")
    scrape_p.add_argument("--days", type=int, default=7, metavar="N")
    scrape_p.add_argument("--headless", action=argparse.BooleanOptionalAction, default=False)

    ingest_p = sub.add_parser("ingest", help="parse Takeout file → JSON only")
    ingest_p.add_argument("--file", metavar="PATH", default=None)
    ingest_p.add_argument("--days", type=int, default=None, metavar="N")

    render_p = sub.add_parser("render", help="JSON → .md  (no browser)")
    render_p.add_argument(
        "--week",
        metavar="YYYY-Www",
        default=None,
        help="ISO week to render (default: current week)",
    )

    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.command is None:
        args.command = "run"
        args.days = 7
        args.headless = False

    console.print(
        Panel(
            Text("ytrecap", style="bold cyan", justify="center"),
            subtitle=f"[dim]{args.command}[/dim]",
            expand=False,
        )
    )

    journal_dir = config.JOURNAL_DIR
    data_dir = config.DATA_DIR

    try:
        if args.command == "run":
            commands.validate_days(args.days)
            commands.cmd_run(args.days, args.headless, journal_dir)

        elif args.command == "scrape":
            commands.validate_days(args.days)
            commands.cmd_scrape(args.days, args.headless, journal_dir)

        elif args.command == "ingest":
            if args.days is not None:
                commands.validate_days(args.days)
            commands.cmd_ingest(args.file, args.days, data_dir, journal_dir)

        elif args.command == "render":
            week = args.week or commands.current_week()
            commands.cmd_render(week, journal_dir)

    except YtrecapError as exc:
        err_console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)
    except KeyboardInterrupt:
        err_console.print("\n[yellow]Interrupted.[/yellow]")
        sys.exit(1)
