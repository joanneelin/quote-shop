"""Read a drawing and return a PartSpec. Never returns prices.

Uploaded file bytes stay in memory and are never logged or written to disk.
"""

import base64
from pathlib import Path

import anthropic
from pydantic import ValidationError

from quoteshop import config
from quoteshop.errors import ExtractionError
from quoteshop.gemini import extract_gemini
from quoteshop.schema import PartSpec
from quoteshop.settings_store import DEFAULT_SETTINGS

MOCK_SPEC_PATH = config.FIXTURES_DIR / "sample_spec_bracket.json"
SYSTEM_PROMPT_PATH = config.PROMPTS_DIR / "extract_system.md"

SUPPORTED_MIME = {"application/pdf", "image/png", "image/jpeg"}
_MIME_ALIASES = {"image/jpg": "image/jpeg"}
_EXT_TO_MIME = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}

MAX_TOKENS = 16000
# Re-run on another model if the requested one declines for policy reasons.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
USER_INSTRUCTION = "Extract the part spec from this drawing."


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


def system_prompt(material_keys: list[str]) -> str:
    keys = ", ".join(f"`{k}`" for k in material_keys)
    return SYSTEM_PROMPT_PATH.read_text().replace("{material_keys}", keys)


def file_block(file_bytes: bytes, mime: str) -> dict:
    data = base64.standard_b64encode(file_bytes).decode("ascii")
    block_type = "document" if mime == "application/pdf" else "image"
    return {"type": block_type, "source": {"type": "base64", "media_type": mime, "data": data}}


def extract(
    file_bytes: bytes,
    mime_type: str,
    material_keys: list[str] | None = None,
    client: anthropic.Anthropic | None = None,
) -> PartSpec:
    """Extract a PartSpec from a drawing.

    In mock mode (QUOTESHOP_MOCK=1 or no API key) this returns the
    sample bracket spec without calling the API.
    """
    mime = normalize_mime(mime_type)
    if not file_bytes:
        raise ExtractionError("The uploaded file is empty.")
    if config.is_mock():
        return load_mock_spec()

    keys = material_keys or list(DEFAULT_SETTINGS["materials"])
    if client is None and config.provider() == "gemini":
        return extract_gemini(file_bytes, mime, system_prompt(keys), USER_INSTRUCTION)

    client = client or anthropic.Anthropic()
    messages: list[dict] = [
        {"role": "user", "content": [file_block(file_bytes, mime), {"type": "text", "text": USER_INSTRUCTION}]}
    ]

    # One retry: if the reply doesn't validate, send the error back and ask again.
    for attempt in range(2):
        response = _call(client, keys, messages)
        if response.stop_reason == "refusal":
            raise ExtractionError("The model declined to read this file. Check that it's a part drawing.")

        text = next((b.text for b in response.content if b.type == "text"), "")
        try:
            return PartSpec.model_validate_json(text)
        except ValidationError as e:
            if attempt == 1:
                raise ExtractionError(
                    "Couldn't read a valid spec from this drawing after two tries. "
                    f"Fill in the specs by hand or try a clearer file. (request {response._request_id})"
                ) from e
            problem = "The reply was cut off." if response.stop_reason == "max_tokens" else str(e)
            messages += [
                {"role": "assistant", "content": response.content},
                {
                    "role": "user",
                    "content": f"That JSON failed validation:\n{problem}\n\nReturn the corrected, complete JSON for the part spec.",
                },
            ]
    raise AssertionError("unreachable")


def _call(client: anthropic.Anthropic, material_keys: list[str], messages: list[dict]):
    try:
        return client.beta.messages.create(
            model=config.MODEL,
            max_tokens=MAX_TOKENS,
            system=system_prompt(material_keys),
            messages=messages,
            output_config={"format": {"type": "json_schema", "schema": anthropic.transform_schema(PartSpec)}},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise ExtractionError("The Anthropic API key was rejected. Check ANTHROPIC_API_KEY.") from e
    except anthropic.PermissionDeniedError as e:
        raise ExtractionError("This API key isn't allowed to use the extraction model.") from e
    except anthropic.RateLimitError as e:
        raise ExtractionError("The AI service is busy right now. Wait a minute and try again.") from e
    except anthropic.BadRequestError as e:
        raise ExtractionError(f"The AI service couldn't process this file: {e.message}") from e
    except anthropic.APIStatusError as e:
        raise ExtractionError(f"The AI service returned an error ({e.status_code}). Try again shortly.") from e
    except anthropic.APIConnectionError as e:
        raise ExtractionError("Couldn't reach the AI service. Check your internet connection.") from e
