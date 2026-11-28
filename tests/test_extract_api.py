"""Real-extraction code path, tested against a simulated Anthropic client."""

import base64
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from quoteshop import config
from quoteshop.extract import FALLBACK_BETA, ExtractionError, extract, load_mock_spec

PDF = (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()
GOOD_JSON = (config.FIXTURES_DIR / "sample_spec_bracket.json").read_text()


def reply(text, stop_reason="end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason=stop_reason,
        _request_id="req_test123",
    )


class FakeClient:
    """Stands in for anthropic.Anthropic: records requests, returns queued replies."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        # Copy messages: extract() keeps appending to the same list.
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def real_mode(monkeypatch):
    monkeypatch.setenv("QUOTESHOP_MOCK", "0")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")


def api_error(cls, status):
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx2.Response(status, request=req), body=None)


# ------------------------------------------------------------- request shape


def test_pdf_request_shape():
    client = FakeClient(reply(GOOD_JSON))
    extract(PDF, "application/pdf", client=client)

    (req,) = client.requests
    assert req["model"] == config.MODEL
    assert req["max_tokens"] >= 4000

    doc, instruction = req["messages"][0]["content"]
    assert doc["type"] == "document"
    assert doc["source"]["media_type"] == "application/pdf"
    assert base64.standard_b64decode(doc["source"]["data"]) == PDF
    assert instruction["type"] == "text"

    # Structured outputs, not forced tool use (Sonnet 5.5 rejects forced tool_choice).
    fmt = req["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert set(fmt["schema"]["properties"]) >= {"units", "material_key", "stock_x", "uncertain_fields"}
    assert "tools" not in req and "tool_choice" not in req

    assert req["fallbacks"] == "default"
    assert req["betas"] == [FALLBACK_BETA]


@pytest.mark.parametrize("mime, expected", [("image/png", "image/png"), ("image/jpg", "image/jpeg")])
def test_image_request_shape(mime, expected):
    client = FakeClient(reply(GOOD_JSON))
    extract(b"\x89PNG...", mime, client=client)
    block = client.requests[0]["messages"][0]["content"][0]
    assert block["type"] == "image"
    assert block["source"]["media_type"] == expected


def test_default_model_matches_decisions():
    # QUOTESHOP_MODEL may override it locally, so check the default itself.
    assert 'os.getenv("QUOTESHOP_MODEL", "claude-sonnet-5-5")' in (config.ROOT / "quoteshop" / "config.py").read_text()


def test_system_prompt_lists_material_keys():
    client = FakeClient(reply(GOOD_JSON))
    extract(PDF, "application/pdf", material_keys=["al_6061", "inconel_718"], client=client)
    system = client.requests[0]["system"]
    assert "`inconel_718`" in system
    assert "{material_keys}" not in system
    assert "Don't guess" in system


def test_default_material_keys_when_none_given():
    client = FakeClient(reply(GOOD_JSON))
    extract(PDF, "application/pdf", client=client)
    assert "`titanium_6al4v`" in client.requests[0]["system"]


# ------------------------------------------------------------------ parsing


def test_valid_reply_returns_partspec():
    client = FakeClient(reply(GOOD_JSON))
    assert extract(PDF, "application/pdf", client=client) == load_mock_spec()


def test_invalid_reply_retries_once_with_error():
    bad = json.dumps({**json.loads(GOOD_JSON), "units": "furlongs"})
    first = reply(bad)
    client = FakeClient(first, reply(GOOD_JSON))

    spec = extract(PDF, "application/pdf", client=client)

    assert spec.part_number == "BR-1001"
    assert len(client.requests) == 2
    retry_msgs = client.requests[1]["messages"]
    assert retry_msgs[1] == {"role": "assistant", "content": first.content}
    assert retry_msgs[2]["role"] == "user"
    assert "failed validation" in retry_msgs[2]["content"]
    assert "units" in retry_msgs[2]["content"]


def test_truncated_reply_retries():
    client = FakeClient(reply(GOOD_JSON[:200], stop_reason="max_tokens"), reply(GOOD_JSON))
    assert extract(PDF, "application/pdf", client=client).part_number == "BR-1001"
    assert "cut off" in client.requests[1]["messages"][2]["content"]


def test_two_invalid_replies_raise_clear_error():
    client = FakeClient(reply("not json"), reply("{}"))
    with pytest.raises(ExtractionError, match="after two tries") as exc:
        extract(PDF, "application/pdf", client=client)
    assert "req_test123" in str(exc.value)
    assert len(client.requests) == 2


def test_no_text_block_counts_as_invalid():
    empty = SimpleNamespace(content=[], stop_reason="end_turn", _request_id="req_x")
    client = FakeClient(empty, reply(GOOD_JSON))
    assert extract(PDF, "application/pdf", client=client).part_number == "BR-1001"


def test_refusal_is_not_retried():
    client = FakeClient(reply("", stop_reason="refusal"))
    with pytest.raises(ExtractionError, match="declined"):
        extract(PDF, "application/pdf", client=client)
    assert len(client.requests) == 1


# ------------------------------------------------------------------- errors


@pytest.mark.parametrize(
    "error, message",
    [
        (api_error(anthropic.AuthenticationError, 401), "API key was rejected"),
        (api_error(anthropic.PermissionDeniedError, 403), "isn't allowed"),
        (api_error(anthropic.RateLimitError, 429), "busy"),
        (api_error(anthropic.BadRequestError, 400), "couldn't process this file"),
        (api_error(anthropic.InternalServerError, 500), r"error \(500\)"),
        (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")), "internet"),
    ],
)
def test_api_errors_become_friendly_messages(error, message):
    with pytest.raises(ExtractionError, match=message):
        extract(PDF, "application/pdf", client=FakeClient(error))


def test_error_messages_never_include_file_contents():
    client = FakeClient(reply("nope"), reply("nope"))
    with pytest.raises(ExtractionError) as exc:
        extract(PDF, "application/pdf", client=client)
    assert base64.standard_b64encode(PDF).decode()[:40] not in str(exc.value)


# ---------------------------------------------------------------- mock mode


def test_mock_mode_never_calls_api(monkeypatch):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    client = FakeClient()
    assert extract(PDF, "application/pdf", client=client) == load_mock_spec()
    assert client.requests == []


# ------------------------------------------- real SDK, simulated HTTP server


def test_real_sdk_round_trip_with_retry():
    """The real anthropic client serializes our request (and the retry's echoed
    assistant content) and parses the reply, against a fake HTTP endpoint."""
    bodies = []
    texts = [json.dumps({**json.loads(GOOD_JSON), "units": "furlongs"}), GOOD_JSON]

    def handler(request):
        body = json.loads(request.content)
        bodies.append((dict(request.headers), body))
        return httpx2.Response(
            200,
            headers={"request-id": f"req_{len(bodies)}"},
            json={
                "id": f"msg_{len(bodies)}",
                "type": "message",
                "role": "assistant",
                "model": body["model"],
                "content": [
                    {"type": "thinking", "thinking": "", "signature": "sig"},
                    {"type": "text", "text": texts[len(bodies) - 1]},
                ],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 10},
            },
        )

    client = anthropic.Anthropic(
        api_key="sk-ant-test",
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
        max_retries=0,
    )
    spec = extract(PDF, "application/pdf", client=client)

    assert spec == load_mock_spec()
    assert len(bodies) == 2
    headers, first = bodies[0]
    assert FALLBACK_BETA in headers["anthropic-beta"]
    assert first["fallbacks"] == "default"
    assert first["output_config"]["format"]["type"] == "json_schema"
    assert "tool_choice" not in first
    # The retry echoes the full assistant content, thinking block included.
    _, second = bodies[1]
    echoed = second["messages"][1]
    assert echoed["role"] == "assistant"
    assert [b["type"] for b in echoed["content"]] == ["thinking", "text"]


# ------------------------------------------------ accuracy check script logic


def _checker():
    import sys

    sys.path.insert(0, str(config.FIXTURES_DIR))
    try:
        import check_real_extraction
    finally:
        sys.path.pop(0)
    return check_real_extraction


def test_compare_identical_specs():
    spec = load_mock_spec()
    assert _checker().compare(spec, spec) == ([], [])


def test_compare_ignores_axis_order_but_flags_wrong_fields():
    expected = load_mock_spec()
    actual = expected.model_copy(
        update={"stock_x": 2.0, "stock_y": 4.0, "quantity": 5, "part_name": "BRACKET"}
    )
    required, other = _checker().compare(expected, actual)
    assert required == ["quantity: expected 25, got 5"]
    assert other == ["part_name: expected 'MOUNTING BRACKET', got 'BRACKET'"]


def test_compare_flags_missing_dimension():
    expected = load_mock_spec()
    required, _ = _checker().compare(expected, expected.model_copy(update={"stock_z": None}))
    assert required and required[0].startswith("stock size")


def test_check_script_refuses_in_mock_mode(monkeypatch, capsys):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    assert _checker().main() == 2
    assert "Mock mode" in capsys.readouterr().out
