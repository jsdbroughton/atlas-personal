"""Browser settings shared by drive.py and lift.py. Override with LIFT_CHROME and LIFT_PROFILE."""
import os

from playwright.sync_api import (
    sync_playwright,  # noqa: F401  (re-exported for the drivers)
)

CHROME = os.environ.get("LIFT_CHROME") or os.path.expanduser(
    "~/Library/Caches/ms-playwright/chromium-1243/chrome-mac-arm64/"
    "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
)
# A persistent profile someone signed in to by hand (lift.py only); keep it in a scratch dir, never in git.
PROFILE = os.environ.get("LIFT_PROFILE", "")
ARGS = ["--force-color-profile=srgb", "--hide-scrollbars", "--window-position=40,40"]
