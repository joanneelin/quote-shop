"""Gemini backend for extraction (works on Google's free tier).

Plain REST calls. File bytes stay in memory and are never logged or written.
"""

import base64

import httpx2
from pydantic import ValidationError

from quoteshop import config
from quoteshop.errors import ExtractionError
from quoteshop.schema import PartSpec

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
MAX_TOKENS = 16000
MAIN_TIMEOUT_S, BACKUP_TIMEOUT_S = 40, 25
_SIZES = ("stock_x", "stock_y", "stock_z")
_DECLINED = {"SAFETY", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"}


def response_schema() -> dict:
    """PartSpec's JSON schema with every field required, so none is silently skipped."""

    def walk(node):
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        out = {k: walk(v) for k, v in node.items() if k != "default"}
        if isinstance(out.get("properties"), dict):
            out["required"] = list(out["properties"])
        return out

    return walk(PartSpec.model_json_schema())


def extract_gemini(
    file_bytes: bytes, mime: str, system: str, instruction: str, client: httpx2.Client | None = None
) -> PartSpec:
    if client is None:
        with httpx2.Client() as own:
            return extract_gemini(file_bytes, mime, system, instruction, own)

    data = base64.standard_b64encode(file_bytes).decode("ascii")
    contents: list[dict] = [
        {"role": "user", "parts": [{"inlineData": {"mimeType": mime, "data": data}}, {"text": instruction}]}
    ]

    # One retry: if the reply doesn't validate, send the error back and ask again.
    for attempt in range(2):
        body, backup = _call(client, system, contents)
        candidate = (body.get("candidates") or [{}])[0]
        finish = candidate.get("finishReason")
        if (body.get("promptFeedback") or {}).get("blockReason") or finish in _DECLINED:
            raise ExtractionError("The model declined to read this file. Check that it's a part drawing.")

        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        try:
            spec = PartSpec.model_validate_json(text)
            if backup:  # ask the person to check the size, which backups get wrong most
                spec.uncertain_fields += [f for f in _SIZES if f not in spec.uncertain_fields]
            return spec
        except ValidationError as e:
            if attempt == 1:
                raise ExtractionError(
                    "Couldn't read a valid spec from this drawing after two tries. "
                    "Fill in the specs by hand or try a clearer file."
                ) from e
            problem = "The reply was cut off." if finish == "MAX_TOKENS" else str(e)
            contents = contents + [
                {"role": "model", "parts": parts or [{"text": "(empty reply)"}]},
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": f"That JSON failed validation:\n{problem}\n\n"
                            "Return the corrected, complete JSON for the part spec."
                        }
                    ],
                },
            ]
    raise AssertionError("unreachable")


def _call(client: httpx2.Client, system: str, contents: list[dict]) -> tuple[dict, bool]:
    """The reply, and whether a backup model wrote it."""
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": MAX_TOKENS,
            "responseMimeType": "application/json",
            "responseJsonSchema": response_schema(),
        },
    }
    # If a model is busy, slow or out of free requests, go down the list.
    models = (config.GEMINI_MODEL, *config.GEMINI_BACKUP_MODELS)
    for i, model in enumerate(models):
        payload["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "medium" if i else "low"}
        try:
            r = client.post(
                f"{BASE_URL}/{model}:generateContent",
                headers={"x-goog-api-key": config.gemini_key()},
                json=payload,
                timeout=BACKUP_TIMEOUT_S if i else MAIN_TIMEOUT_S,
            )
        except httpx2.TimeoutException:
            r = None
            continue
        except httpx2.HTTPError as e:
            raise ExtractionError("Couldn't reach the AI service. Check your internet connection.") from e
        if r.status_code not in (429, 503):
            break
    if r is None:
        raise ExtractionError("The AI service took too long to answer. Try again.")

    if r.status_code == 200:
        return r.json(), model != config.GEMINI_MODEL
    try:
        message = r.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = ""
    if r.status_code == 401 or "api key" in message.lower():
        raise ExtractionError("The Gemini API key was rejected. Check GEMINI_API_KEY.")
    if r.status_code == 403:
        raise ExtractionError("This API key isn't allowed to use the extraction model.")
    if r.status_code == 404:
        raise ExtractionError(f"Gemini model '{model}' isn't available. Check QUOTESHOP_GEMINI_MODEL.")
    if r.status_code == 429:
        raise ExtractionError("Gemini's usage limit was reached. Wait a minute; if it keeps happening, try tomorrow.")
    if r.status_code == 400:
        raise ExtractionError(f"The AI service couldn't process this file: {message}")
    if r.status_code == 503:
        raise ExtractionError("The AI service is busy right now. Wait a minute and try again.")
    raise ExtractionError(f"The AI service returned an error ({r.status_code}). Try again shortly.")
