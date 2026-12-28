"""Model name, paths and constants."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MODEL = os.getenv("QUOTESHOP_MODEL", "claude-sonnet-5-5")
GEMINI_MODEL = os.getenv("QUOTESHOP_GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_BACKUP_MODEL = "gemini-3.1-flash-lite"  # used when the main one is overloaded

SETTINGS_PATH = ROOT / "settings.json"
QUOTES_DIR = ROOT / "quotes"
FIXTURES_DIR = ROOT / "fixtures"
PROMPTS_DIR = ROOT / "prompts"

MM_PER_IN = 25.4


def supabase() -> tuple[str, str]:
    """(url, publishable key). Neither is secret; the database rules do the protecting."""
    return os.getenv("SUPABASE_URL", "").rstrip("/"), os.getenv("SUPABASE_PUBLISHABLE_KEY", "")


def import_local() -> bool:
    """Offer this computer's settings.json and quotes/ to a new shop. Only dev.sh turns it on."""
    return os.getenv("QUOTESHOP_IMPORT_LOCAL") == "1"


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
