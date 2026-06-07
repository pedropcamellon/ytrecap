# auth.py — Spec

**Responsibility:** Provide an authenticated Playwright `BrowserContext`.

| Item             | Detail                                                                                  |
| ---------------- | --------------------------------------------------------------------------------------- |
| Profile path     | `~/.ytrecap/profile/` (configurable via `YTRECAP_PROFILE_DIR` env var)                  |
| Login detection  | Check for cookie `SAPISID` or URL not containing `accounts.google.com` after navigation |
| Headless default | `True`; overridden by `--no-headless` flag                                              |
| Re-auth trigger  | If cookies are stale (403 or redirect to login), delete profile dir and restart         |

## Acceptance Criteria

- Given a fresh install with no saved profile, `get_context()` opens a visible browser window and waits for the user to complete Google sign-in before returning.
- Given a saved valid profile, `get_context()` returns a headless context without prompting for login.
- Given a stale profile (expired cookies), `get_context()` detects the stale state, informs the user via CLI, and repeats the login flow.
