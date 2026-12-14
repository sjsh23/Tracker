"""The OpenAI-compatible LLM client and the output contract, with httpx.MockTransport.

No network: every answer below is made up in the test.
"""

import json
from datetime import datetime

import httpx
import pytest

from app.llm import LlmUnavailable, OpenAICompatibleProvider, provider_name, to_drafts
from app.timeutil import WIB

CLOUDFLARE = "https://api.cloudflare.com/client/v4/accounts/fake-account/ai/v1"
MAPPING = {"[AMOUNT_1]": "Rp 189.000", "[BALANCE_1]": "Rp 4.120.500", "[NAME_1]": "SITI AMINAH"}
RECEIVED = datetime(2026, 12, 12, 10, 22, tzinfo=WIB)


def provider(handler, json_mode="json_object", base_url=CLOUDFLARE) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        base_url, "fake-key", "@cf/fake/model", json_mode, transport=httpx.MockTransport(handler)
    )


def chat(content) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_sends_masked_text_and_returns_json():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return chat({"transactions": []})

    assert provider(handler).complete("Bayar [AMOUNT_1]") == {"transactions": []}
    assert seen["url"] == CLOUDFLARE + "/chat/completions"
    assert seen["auth"] == "Bearer fake-key"
    assert seen["body"]["model"] == "@cf/fake/model"
    assert seen["body"]["messages"][1]["content"] == "Bayar [AMOUNT_1]"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["temperature"] == 0


def test_json_mode_off_sends_no_response_format_and_accepts_a_fence():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return chat('```json\n{"transactions": []}\n```')

    assert provider(handler, json_mode="off").complete("x") == {"transactions": []}
    assert "response_format" not in seen["body"]


def test_content_already_parsed_as_an_object():
    answer = httpx.Response(200, json={"choices": [{"message": {"content": {"transactions": []}}}]})
    assert provider(lambda r: answer).complete("x") == {"transactions": []}


@pytest.mark.parametrize(
    ("base_url", "name"),
    [
        (CLOUDFLARE, "cloudflare"),
        ("https://llm.example.com/v1", "llm.example.com"),
    ],
)
def test_provider_name_from_host(base_url, name):
    assert provider_name(base_url) == name
    assert provider(lambda r: chat({}), base_url=base_url).provider == name


NOT_MET = "JSON Mode couldn't be met"


def cloudflare_error(code: int) -> httpx.Response:
    return httpx.Response(
        429, json={"success": False, "errors": [{"code": code, "message": "limit"}]}
    )


@pytest.mark.parametrize(
    ("handler", "reason"),
    [
        (lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=r)), "ReadTimeout"),
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError("down", request=r)), "ConnectError"),
        (lambda r: httpx.Response(429), "http_429"),
        (lambda r: cloudflare_error(3036), "daily_limit"),
        (lambda r: cloudflare_error(3040), "http_429"),
        (
            lambda r: httpx.Response(
                400, json={"errors": [{"message": "JSON Mode couldn't be met"}]}
            ),
            "http_400",
        ),
        (lambda r: httpx.Response(200, json={"success": False, "errors": []}), "bad_json"),
        (lambda r: httpx.Response(500), "http_500"),
        (lambda r: chat("not json"), "bad_json"),
        (lambda r: chat("[1, 2]"), "bad_json"),
        (lambda r: httpx.Response(200, json={"choices": []}), "bad_json"),
    ],
)
def test_failures_raise_llm_unavailable(handler, reason):
    with pytest.raises(LlmUnavailable) as exc:
        provider(handler).complete("x")
    assert exc.value.reason == reason


def test_good_output_becomes_drafts_with_real_values():
    output = {
        "transactions": [
            {
                "amount": "[AMOUNT_1]",
                "direction": "debit",
                "merchant": "[NAME_1]",
                "occurred_at": "2026-12-12T10:20",
            }
        ]
    }
    [draft] = to_drafts(output, MAPPING, RECEIVED)
    assert draft.amount_idr == 189_000
    assert draft.direction == "debit"
    assert draft.merchant == "SITI AMINAH"
    assert draft.occurred_at == datetime(2026, 12, 12, 10, 20, tzinfo=WIB)


def test_empty_list_is_a_valid_answer():
    assert to_drafts({"transactions": []}, MAPPING, RECEIVED) == []


@pytest.mark.parametrize(
    ("item", "reason"),
    [
        ({"amount": "[BALANCE_1]", "direction": "debit"}, "bad_amount"),
        ({"amount": "[AMOUNT_7]", "direction": "debit"}, "bad_amount"),
        ({"amount": "189000", "direction": "debit"}, "bad_amount"),
        ({"amount": "[AMOUNT_1]", "direction": "sideways"}, "bad_schema"),
        (
            {"amount": "[AMOUNT_1]", "direction": "debit", "merchant": "[REF_9]"},
            "unknown_placeholder",
        ),
    ],
)
def test_contract_violations(item, reason):
    output = {"transactions": [item]}
    with pytest.raises(LlmUnavailable) as exc:
        to_drafts(output, MAPPING, RECEIVED)
    assert exc.value.reason == reason
    assert exc.value.response_json == output  # kept for the audit log


def test_too_many_items_breaks_the_contract():
    item = {"amount": "[AMOUNT_1]", "direction": "debit"}
    with pytest.raises(LlmUnavailable):
        to_drafts({"transactions": [item] * 11}, MAPPING, RECEIVED)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, RECEIVED),
        ("garbage", RECEIVED),
        ("2026-12-12", RECEIVED),  # same day: keep the arrival time
        ("2026-12-11", datetime(2026, 12, 11, tzinfo=WIB)),
        ("2025-01-01T10:00", RECEIVED),  # far from arrival: probably misread
        ("2026-12-12T03:00:00+00:00", datetime(2026, 12, 12, 10, 0, tzinfo=WIB)),
    ],
)
def test_occurred_at(value, expected):
    item = {"amount": "[AMOUNT_1]", "direction": "debit", "occurred_at": value}
    output = {"transactions": [item]}
    assert to_drafts(output, MAPPING, RECEIVED)[0].occurred_at == expected
