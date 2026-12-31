"""Gemini extraction path, tested against a simulated HTTP endpoint."""

import base64
import json

import httpx2
import pytest

from quoteshop import config, gemini
from quoteshop import extract as extract_module
from quoteshop.errors import ExtractionError
from quoteshop.extract import load_mock_spec
from quoteshop.schema import PartSpec

PDF = (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()
GOOD_JSON = (config.FIXTURES_DIR / "sample_spec_bracket.json").read_text()


def reply(text, finish="STOP"):
    return 200, {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": finish}]}


def error(status, message="boom"):
    return status, {"error": {"code": status, "message": message}}


@pytest.fixture(autouse=True)
def gemini_mode(monkeypatch):
    monkeypatch.setenv("QUOTESHOP_MOCK", "0")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")


def run(*replies):
    queue, requests = list(replies), []

    def handler(request):
        requests.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return httpx2.Response(item[0], json=item[1])

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    try:
        return gemini.extract_gemini(PDF, "application/pdf", "SYSTEM", "Extract", client), requests
    except ExtractionError as e:
        return e, requests


def test_request_shape_and_result():
    spec, (req,) = run(reply(GOOD_JSON))
    assert spec == load_mock_spec()
    assert req.headers["x-goog-api-key"] == "test-key"
    assert "test-key" not in str(req.url)
    body = json.loads(req.content)
    doc = body["contents"][0]["parts"][0]["inlineData"]
    assert doc["mimeType"] == "application/pdf"
    assert base64.standard_b64decode(doc["data"]) == PDF
    assert body["systemInstruction"]["parts"][0]["text"] == "SYSTEM"
    assert body["generationConfig"]["responseMimeType"] == "application/json"


def test_schema_requires_every_field():
    schema = gemini.response_schema()
    assert set(schema["required"]) == set(PartSpec.model_fields)
    assert "default" not in json.dumps(schema)


def test_invalid_reply_retries_once_with_error():
    bad = json.dumps({**json.loads(GOOD_JSON), "units": "furlongs"})
    spec, requests = run(reply(bad), reply(GOOD_JSON))
    assert spec.part_number == "BR-1001"
    contents = json.loads(requests[1].content)["contents"]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert "units" in contents[2]["parts"][0]["text"]


def test_truncated_reply_retries():
    spec, requests = run(reply(GOOD_JSON[:100], "MAX_TOKENS"), reply(GOOD_JSON))
    assert spec.part_number == "BR-1001"
    assert "cut off" in json.loads(requests[1].content)["contents"][2]["parts"][0]["text"]


def test_two_invalid_replies_give_clear_error():
    result, requests = run(reply("nope"), reply("{}"))
    assert "after two tries" in str(result)
    assert len(requests) == 2


def test_thoughts_are_ignored():
    body = {"candidates": [{"content": {"parts": [{"text": "hmm", "thought": True}, {"text": GOOD_JSON}]}}]}
    assert run((200, body))[0] == load_mock_spec()


@pytest.mark.parametrize("item", [(200, {"promptFeedback": {"blockReason": "SAFETY"}}), reply("", "SAFETY")])
def test_declined_is_not_retried(item):
    result, requests = run(item)
    assert "declined" in str(result)
    assert len(requests) == 1


@pytest.mark.parametrize("problem", [error(503), error(429), httpx2.ReadTimeout("x")])
def test_busy_slow_or_used_up_model_switches_to_backup(problem):
    spec, requests = run(problem, reply(GOOD_JSON))
    assert spec.part_number == "BR-1001"
    assert config.GEMINI_MODEL in str(requests[0].url)
    assert config.GEMINI_BACKUP_MODELS[0] in str(requests[1].url)


def test_backup_answers_ask_for_the_size_to_be_checked():
    sizes = {"stock_x", "stock_y", "stock_z"}
    assert sizes <= set(run(error(429), reply(GOOD_JSON))[0].uncertain_fields)
    assert not sizes & set(run(reply(GOOD_JSON))[0].uncertain_fields)


@pytest.mark.parametrize(
    "items, message",
    [
        ([error(400, "API key not valid.")], "key was rejected"),
        ([error(401)], "key was rejected"),
        ([error(403)], "isn't allowed"),
        ([error(404)], "isn't available"),
        ([error(429)] * 3, "limit"),
        ([error(400, "bad pdf")], "couldn't process this file: bad pdf"),
        ([error(500)], r"(500)"),
        ([error(503)] * 3, "busy"),
        ([httpx2.ConnectError("x")], "internet"),
        ([httpx2.ReadTimeout("x")] * 3, "too long"),
    ],
)
def test_errors_are_friendly_and_hide_the_key(items, message):
    result, _ = run(*items)
    assert isinstance(result, ExtractionError)
    assert message in str(result)
    assert "test-key" not in str(result)


def test_extract_uses_gemini_when_only_its_key_is_set(monkeypatch):
    seen = {}

    def fake(data, mime, system, instruction):
        seen.update(mime=mime, system=system)
        return load_mock_spec()

    monkeypatch.setattr(extract_module, "extract_gemini", fake)
    extract_module.extract(PDF, "application/pdf", material_keys=["inconel_718"])
    assert seen["mime"] == "application/pdf"
    assert "`inconel_718`" in seen["system"]


def test_provider_choice(monkeypatch):
    assert config.provider() == "gemini" and not config.is_mock()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert config.provider() == "anthropic"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.delenv("GEMINI_API_KEY")
    assert config.provider() is None and config.is_mock()
