"""Read a drawing and return a PartSpec. Never returns prices.

Uploaded file bytes stay in memory and are never logged or written to disk.
"""

from pathlib import Path

from quoteshop import config
from quoteshop.schema import PartSpec

MOCK_SPEC_PATH = config.FIXTURES_DIR / "sample_spec_bracket.json"

SUPPORTED_MIME = {"application/pdf", "image/png", "image/jpeg"}
_MIME_ALIASES = {"image/jpg": "image/jpeg"}
_EXT_TO_MIME = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


class ExtractionError(Exception):
    """A failure the UI can show to the user as-is."""


def mime_for_filename(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in _EXT_TO_MIME:
        raise ExtractionError(f"Unsupported file type '{ext or filename}'. Upload a PDF, PNG or JPG.")
    return _EXT_TO_MIME[ext]


def normalize_mime(mime_type: str) -> str:
    mime = _MIME_ALIASES.get(mime_type.lower(), mime_type.lower())
    if mime not in SUPPORTED_MIME:
        raise ExtractionError(f"Unsupported file type '{mime_type}'. Upload a PDF, PNG or JPG.")
    return mime


def load_mock_spec(path: Path = MOCK_SPEC_PATH) -> PartSpec:
    return PartSpec.model_validate_json(path.read_text())


def extract(file_bytes: bytes, mime_type: str) -> PartSpec:
    """Extract a PartSpec from a drawing.

    In mock mode (QUOTESHOP_MOCK=1 or no ANTHROPIC_API_KEY) this returns the
    sample bracket spec without calling the API.
    """
    normalize_mime(mime_type)
    if not file_bytes:
        raise ExtractionError("The uploaded file is empty.")
    if config.is_mock():
        return load_mock_spec()
    raise ExtractionError("Real extraction isn't wired up yet (milestone M4). Set QUOTESHOP_MOCK=1.")
