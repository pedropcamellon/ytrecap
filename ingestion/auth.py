from __future__ import annotations

import shutil
from pathlib import Path

from playwright.sync_api import BrowserContext, Playwright, sync_playwright

from core import config
from core.models import ScraperError

_HISTORY_URL = "https://www.youtube.com/feed/history"
_LOGIN_WAIT_MS = 5 * 60 * 1000  # 5 minutes


def _is_logged_in(context: BrowserContext) -> bool:
    """Return True if the profile has a valid SAPISID cookie."""
    cookies = context.cookies("https://www.youtube.com")
    return any(c["name"] == "SAPISID" for c in cookies)


def _launch_and_wait_for_login(pw: Playwright, profile_dir: Path) -> BrowserContext:
    """Open a visible browser window and block until the user signs in."""
    browser = pw.chromium.launch_persistent_context(
        str(profile_dir),
        headless=False,
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = browser.new_page() if not browser.pages else browser.pages[0]
    page.goto("https://accounts.google.com/signin/v2/identifier?service=youtube")

    print("ytrecap: Please sign in to your Google account in the browser window.")
    print(f"         Waiting up to 5 minutes…")

    # Wait until the user lands back on YouTube (not accounts.google.com)
    try:
        page.wait_for_url(
            lambda url: "accounts.google.com" not in url,
            timeout=_LOGIN_WAIT_MS,
        )
    except Exception as exc:
        browser.close()
        raise ScraperError("Login timed out after 5 minutes.") from exc

    return browser


def get_context(headless: bool = True) -> BrowserContext:
    """Return an authenticated Playwright BrowserContext.

    - First run (no profile): opens a visible window for Google sign-in.
    - Subsequent runs with a valid profile: returns headless context immediately.
    - Stale profile (redirect to login): deletes profile dir, repeats login flow.
    """
    profile_dir = config.PROFILE_DIR
    pw = sync_playwright().start()

    # Try the saved profile first
    if profile_dir.exists():
        context = pw.chromium.launch_persistent_context(
            str(profile_dir),
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        if _is_logged_in(context):
            return context

        # Stale — close, wipe profile, fall through to re-auth
        context.close()
        print("ytrecap: Saved profile is stale. Clearing and re-authenticating…")
        shutil.rmtree(profile_dir, ignore_errors=True)

    # Fresh install or wiped profile — interactive login
    profile_dir.mkdir(parents=True, exist_ok=True)
    return _launch_and_wait_for_login(pw, profile_dir)
