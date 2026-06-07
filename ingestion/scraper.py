from __future__ import annotations

import warnings
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import BrowserContext
from rich.console import Console
from rich.live import Live
from rich.text import Text

from core import config
from core.journal import JournalStore
from core.models import ScraperError, VideoRecord

_HISTORY_URL = "https://www.youtube.com/feed/history"
_SCROLL_STEP_PX = 1500


# ---------------------------------------------------------------------------
# URL / video-id helpers
# ---------------------------------------------------------------------------


def _extract_video_id(url: str | None) -> str | None:
    """Return the YouTube video ID from a watch or shorts URL, or None."""
    if not url:
        return None
    try:
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        if qs.get("v"):
            return qs["v"][0]
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "shorts":
            return parts[1]
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Section-aware DOM snapshot
# ---------------------------------------------------------------------------

_SNAPSHOT_JS = """
() => {
    const sections = [];
    document.querySelectorAll('ytd-item-section-renderer').forEach(sec => {
        // ── date label ──────────────────────────────────────────────────────
        const headerEl = sec.querySelector(
            'ytd-item-section-header-renderer #title, ' +
            'ytd-item-section-header-renderer yt-formatted-string, ' +
            '#title.ytd-item-section-header-renderer'
        );
        const label = headerEl ? headerEl.textContent.trim() : null;

        // ── items: walk every watch/shorts link inside the section ──────────
        const seen = new Set();
        const items = [];

        // Strategy: find every non-empty-text link to a watch/shorts URL,
        // then resolve the channel from its nearest ancestor container.
        // This handles both legacy ytd-*-renderer and the new yt-lockup-view-model.
        sec.querySelectorAll('a[href*="/watch"], a[href*="/shorts/"]').forEach(link => {
            const href = link.getAttribute('href');
            if (!href || seen.has(href)) return;
            if (link.getAttribute('aria-hidden') === 'true') return;

            const title = link.textContent.trim();
            if (!title) return;  // skip thumbnail/icon links with no text

            // Walk up to the nearest meaningful container (stop at section boundary)
            let container = link;
            for (let i = 0; i < 20; i++) {
                if (!container.parentElement) break;
                container = container.parentElement;
                const tag = container.tagName;
                // Stop at any known video-level container
                if (tag === 'YTD-VIDEO-RENDERER' ||
                    tag === 'YTD-COMPACT-VIDEO-RENDERER' ||
                    tag === 'YTD-GRID-VIDEO-RENDERER' ||
                    tag === 'YTD-REEL-ITEM-RENDERER' ||
                    tag === 'YTD-RICH-ITEM-RENDERER' ||
                    tag === 'YT-LOCKUP-VIEW-MODEL' ||
                    tag === 'YTD-REEL-SHELF-RENDERER') break;
            }

            // Channel resolution — unified approach across all container types.
            // 1. Any channel link by href pattern (most reliable, works for both old and new)
            const videoHref = href;
            let channelEl = null;
            const allLinks = Array.from(container.querySelectorAll(
                'a[href*="/@"], a[href*="/channel/"], a[href*="/user/"]'
            ));
            for (const a of allLinks) {
                const h = a.getAttribute('href') || '';
                if (h === videoHref || h.includes('/watch') || h.includes('/shorts')) continue;
                channelEl = a;
                break;
            }

            // 2. Legacy named elements
            if (!channelEl) {
                channelEl = container.querySelector(
                    'ytd-channel-name a, ytd-channel-name yt-formatted-string, ' +
                    '#channel-name a, #channel-name yt-formatted-string'
                );
            }

            // 3. yt-lockup-view-model: first non-empty, non-numeric span/a in metadata div
            if (!channelEl && container.tagName === 'YT-LOCKUP-VIEW-MODEL') {
                const metaDiv = container.querySelector('div > div');
                if (metaDiv) {
                    const candidates = metaDiv.querySelectorAll('span, a, yt-formatted-string');
                    for (const el of candidates) {
                        const txt = el.textContent.trim();
                        // Skip empty, pure numbers, view counts, durations, bullet separators
                        if (!txt || /^[\d,.:KMBkmbhms•·]+$/.test(txt)) continue;
                        channelEl = el;
                        break;
                    }
                }
            }

            const channel = channelEl ? channelEl.textContent.trim() : null;

            seen.add(href);
            items.push({
                url: href.startsWith('http') ? href : 'https://www.youtube.com' + href,
                title,
                channel,
            });
        });

        if (label || items.length) {
            sections.push({ label: label || '', items });
        }
    });
    return sections;
}
"""

_DIAG_JS = """
() => {
    const sec = document.querySelector('ytd-item-section-renderer');
    if (!sec) return {found: false};
    const links = Array.from(sec.querySelectorAll('a[href]'))
        .map(a => ({tag: a.tagName, href: a.getAttribute('href'), text: a.textContent.trim().slice(0,40)}))
        .slice(0, 20);
    const childTags = Array.from(sec.children).map(c => c.tagName);
    const contentsTags = sec.querySelector('#contents')
        ? Array.from(sec.querySelector('#contents').children).map(c => c.tagName)
        : [];
    const lockup = sec.querySelector('yt-lockup-view-model');
    const lockupHtml = lockup ? lockup.innerHTML.slice(0, 800) : null;
    return {found: true, childTags, contentsTags, links, lockupHtml};
}
"""


# ---------------------------------------------------------------------------
# Section label → date
# ---------------------------------------------------------------------------


def _parse_section_label(label: str, today: date) -> date | None:
    """Convert YouTube section header text to a calendar date."""
    label = label.strip()
    if not label:
        return None
    low = label.lower()
    if low == "today":
        return today
    if low == "yesterday":
        return today - timedelta(days=1)

    # Strip leading weekday e.g. "Sunday, June 1" -> "June 1"
    if "," in label:
        parts = label.split(",", 1)
        if not any(c.isdigit() for c in parts[0]):
            label = parts[1].strip()

    for fmt in ("%B %d", "%B %d, %Y"):
        try:
            d = datetime.strptime(label, fmt)
            year = d.year if d.year != 1900 else today.year
            candidate = date(year, d.month, d.day)
            if candidate > today:
                candidate = date(year - 1, d.month, d.day)
            return candidate
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------------------
# Item -> VideoRecord
# ---------------------------------------------------------------------------


def _item_to_record(
    item: dict,
    section_date: date | None,
    now: datetime,
) -> VideoRecord | None:
    url = item.get("url") or ""
    title = (item.get("title") or "").strip()
    channel = (item.get("channel") or "").strip()

    if not title:
        warnings.warn(f"Discarding record with missing title (url={url!r})")
        return None
    if not channel:
        warnings.warn(f"Discarding record with missing channel (url={url!r})")
        return None

    video_id = _extract_video_id(url)
    if not video_id:
        return None

    if section_date:
        watched_at = datetime(
            section_date.year, section_date.month, section_date.day,
            tzinfo=timezone.utc,
        )
    else:
        watched_at = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Normalise Shorts URL to watch form and tag the source
    parsed = urlparse(url)
    is_short = parsed.path.startswith("/shorts/")
    if is_short:
        url = f"https://www.youtube.com/watch?v={video_id}"

    return VideoRecord(
        video_id=video_id,
        title=title,
        channel=channel,
        watched_at=watched_at,
        url=url,
        source="live_short" if is_short else "live",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def scrape(
    context: BrowserContext,
    *,
    days: int = 7,
    journal_dir: Path,
) -> dict[str, Path]:
    """Scrape the YouTube history feed and persist records to the journal."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    now = datetime.now(timezone.utc)
    today = now.date()
    cutoff_date = cutoff.date()

    page = context.new_page()
    try:
        response = page.goto(_HISTORY_URL, wait_until="domcontentloaded")
    except Exception as exc:
        raise ScraperError(f"Failed to load YouTube history page: {exc}") from exc

    if response and response.status == 403:
        raise ScraperError(
            "YouTube returned 403 — your session may have expired. "
            "Delete ~/.ytrecap/profile/ and run again to re-authenticate."
        )

    try:
        page.wait_for_load_state("networkidle", timeout=20_000)
    except Exception:
        pass

    try:
        page.wait_for_selector("ytd-item-section-renderer", timeout=20_000)
    except Exception as exc:
        raise ScraperError(
            "No watch history found for this period, or the page failed to load."
        ) from exc

    seen_ids: dict[str, VideoRecord] = {}
    max_rounds = config.MAX_SCROLL_ROUNDS
    console = Console()
    console.print("[cyan]→[/cyan] Navigated to history feed")
    oldest_seen_date: date | None = None

    with Live(console=console, refresh_per_second=4) as live:
        for round_num in range(max_rounds):
            sections = page.evaluate(_SNAPSHOT_JS)

            if round_num == 0:
                console.log(f"First pass: {len(sections)} date sections")
                if sections:
                    s = sections[0]
                    console.log(
                        f"  First section label={s.get('label')!r}  "
                        f"items={len(s.get('items', []))}"
                    )
                    if s.get("items"):
                        sample = s["items"][0]
                        console.log(
                            f"  Sample: title={sample.get('title')!r}  "
                            f"channel={sample.get('channel')!r}  "
                            f"url={sample.get('url')!r}"
                        )
                    else:
                        # Diagnostic: dump DOM structure of first section
                        try:
                            diag = page.evaluate(_DIAG_JS)
                            if isinstance(diag, dict):
                                console.log(f"  [yellow]DIAG[/yellow] childTags={diag.get('childTags')}")
                                console.log(f"  [yellow]DIAG[/yellow] contentsTags={diag.get('contentsTags')}")
                                for lnk in diag.get("links", [])[:10]:
                                    console.log(f"  [yellow]DIAG link[/yellow] {lnk}")
                        except Exception:
                            pass

            new_this_round = 0
            for section in sections:
                label = section.get("label", "")
                section_date = _parse_section_label(label, today)
                if section_date and (oldest_seen_date is None or section_date < oldest_seen_date):
                    oldest_seen_date = section_date

                for raw in section.get("items", []):
                    record = _item_to_record(raw, section_date, now)
                    if record is None:
                        continue
                    if record.video_id not in seen_ids and record.watched_at >= cutoff:
                        seen_ids[record.video_id] = record
                        new_this_round += 1

            oldest_str = oldest_seen_date.isoformat() if oldest_seen_date else "unknown"
            live.update(
                Text(
                    f"scroll {round_num + 1}/{max_rounds}  "
                    f"collected {len(seen_ids)} videos  "
                    f"+{new_this_round} this pass  "
                    f"oldest section: {oldest_str}  cutoff: {cutoff_date}",
                    style="dim",
                )
            )

            if oldest_seen_date and oldest_seen_date < cutoff_date:
                console.log(
                    f"Oldest section ({oldest_str}) passed cutoff ({cutoff_date}) — done"
                )
                break

            page.evaluate(f"window.scrollBy(0, {_SCROLL_STEP_PX})")
            page.wait_for_timeout(900)

    page.close()

    records = list(seen_ids.values())
    console.print(f"[green]✓[/green] Scrape complete — {len(records)} unique videos")
    if not records:
        raise ScraperError("No watch history found for this period.")

    store = JournalStore(journal_dir)
    week_map = store.save_records(records)
    return {week: journal_dir / f"{week}.json" for week in week_map}
