"""Model name, paths and constants."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MODEL = os.getenv("QUOTESHOP_MODEL", "claude-sonnet-5-5")
GEMINI_MODEL = os.getenv("QUOTESHOP_GEMINI_MODEL", "gemini-3.6-flash")
# Used in order when the main one is busy, slow or out of free requests. They misread sizes more often.
GEMINI_BACKUP_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")

SETTINGS_PATH = ROOT / "settings.json"
QUOTES_DIR = ROOT / "quotes"
# On Vercel only /tmp can be written to, and it lasts only as long as one copy of the app.
USAGE_PATH = Path("/tmp/usage.db") if os.getenv("VERCEL") else ROOT / "usage.db"
FIXTURES_DIR = ROOT / "fixtures"
PROMPTS_DIR = ROOT / "prompts"

MM_PER_IN = 25.4


def import_local() -> bool:
    """Start new browsers with this computer's settings.json and quotes/. Only dev.sh turns it on."""
    return os.getenv("QUOTESHOP_IMPORT_LOCAL") == "1"


def daily_limits() -> tuple[int, int]:
    """Drawings read per day: (by one visitor, by everyone together)."""
    return int(os.getenv("QUOTESHOP_DAILY_PER_VISITOR") or 20), int(os.getenv("QUOTESHOP_DAILY_TOTAL") or 200)


def trusted_proxies() -> int:
    """How many of the host's proxies, in front of the web app, add to X-Forwarded-For.
    Vercel replaces the header with the visitor's real address, so there it counts as one."""
    return max(0, int(os.getenv("QUOTESHOP_TRUSTED_PROXIES") or (1 if os.getenv("VERCEL") else 0)))


def gemini_key() -> str:
    return os.getenv("GEMINI_API_KEY", "")


def provider() -> str | None:
    """Which AI reads drawings: whichever key is set, Anthropic first if both are."""
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "gemini" if gemini_key() else None


def is_mock() -> bool:
    """Mock mode: explicit QUOTESHOP_MOCK=1, or no API key available."""
    return os.getenv("QUOTESHOP_MOCK") == "1" or provider() is None
