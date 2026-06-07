from __future__ import annotations

import os
from pathlib import Path

# Project directories (relative to this file — easy to override in tests)
PROJECT_ROOT: Path = Path(__file__).parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
JOURNAL_DIR: Path = DATA_DIR / "journal"

# Playwright browser profile
PROFILE_DIR: Path = Path(
    os.getenv("YTRECAP_PROFILE_DIR", str(Path.home() / ".ytrecap" / "profile"))
)

# Scraper
MAX_SCROLL_ROUNDS: int = int(os.getenv("YTRECAP_MAX_SCROLL_ROUNDS", "50"))


