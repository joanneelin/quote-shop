"""Model name, paths and constants."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MODEL = os.getenv("QUOTESHOP_MODEL", "claude-sonnet-5-5")

SETTINGS_PATH = ROOT / "settings.json"
QUOTES_DIR = ROOT / "quotes"
FIXTURES_DIR = ROOT / "fixtures"
PROMPTS_DIR = ROOT / "prompts"

MM_PER_IN = 25.4


def is_mock() -> bool:
    """Mock mode: explicit QUOTESHOP_MOCK=1, or no API key available."""
    return os.getenv("QUOTESHOP_MOCK") == "1" or not os.getenv("ANTHROPIC_API_KEY")
