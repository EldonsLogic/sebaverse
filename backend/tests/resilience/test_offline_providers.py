import json
import os
import socket

import pytest

from modules.providers.offline import decode_response, encode_request


CLAUDE = "claude-haiku-4-5"
GEMINI = "gemini-2.5-flash-lite"
HINT = "ابدأ بتحديد المعطيات."


@pytest.fixture
def claude_response():
    return {
        "id": "msg_fixture",
        "type": "message",
        "role": "assistant",
        "model": CLAUDE,
        "content": [{"type": "text", "text": HINT}],
        "stop_reason": "end_turn",
        "usage": {
            "input_tokens": 100,
            "cache_read_input_tokens": 25,
            "cache_creation_input_tokens": 17,
            "output_tokens": 9,
        },
    }


@pytest.fixture
def gemini_response():
    return {
        "responseId": "fixture-response",
        "modelVersion": GEMINI,
        "candidates": [
            {
                "content": {"role": "model", "parts": [{"text": HINT}]},
                "finishReason": "STOP",
            }
        ],
        "usageMetadata": {
            "promptTokenCount": 100,
            "cachedContentTokenCount": 25,
            "candidatesTokenCount": 9,
            "thoughtsTokenCount": 5,
            "totalTokenCount": 114,
        },
    }


def test_anthropic_keeps_all_input_billing_buckets_distinct(claude_response):
    result = decode_response("anthropic", CLAUDE, claude_response)
    receipt = result.receipt
    assert result.text == HINT
    assert receipt.origin == "simulated"
    assert (receipt.provider, receipt.model, receipt.request_id) == (
        "anthropic",
        CLAUDE,
        "msg_fixture",
    )
    assert receipt.input_tokens == 100
    assert receipt.cached_input_tokens == 25
    assert receipt.cache_creation_tokens == 17
    assert receipt.output_tokens == 9
    assert receipt.thoughts_tokens == 0


@pytest.mark.parametrize("include_total", [True, False])
def test_gemini_reports_cached_prompt_subset_and_thoughts_separately(
    gemini_response, include_total
):
    if not include_total:
        del gemini_response["usageMetadata"]["totalTokenCount"]
    result = decode_response("gemini", GEMINI, gemini_response)
    receipt = result.receipt
    assert result.text == HINT
    assert receipt.origin == "simulated"
    assert (receipt.provider, receipt.model, receipt.request_id) == (
        "gemini",
        GEMINI,
        "fixture-response",
    )
    assert receipt.input_tokens == 100
    assert receipt.cached_input_tokens == 25
    assert receipt.cache_creation_tokens == 0
    assert receipt.output_tokens == 9
    assert receipt.thoughts_tokens == 5


@pytest.mark.parametrize(
    "field,value",
    [
        ("input_tokens", True),
        ("output_tokens", -1),
        ("cache_read_input_tokens", False),
        ("cache_creation_input_tokens", "17"),
    ],
)
def test_anthropic_rejects_malformed_usage(claude_response, field, value):
    claude_response["usage"][field] = value
    with pytest.raises(ValueError):
        decode_response("anthropic", CLAUDE, claude_response)


@pytest.mark.parametrize(
    "field,value",
    [
        ("promptTokenCount", True),
        ("candidatesTokenCount", -1),
        ("cachedContentTokenCount", 101),
        ("thoughtsTokenCount", False),
        ("totalTokenCount", 109),
    ],
)
def test_gemini_rejects_malformed_usage(gemini_response, field, value):
    gemini_response["usageMetadata"][field] = value
    with pytest.raises(ValueError):
        decode_response("gemini", GEMINI, gemini_response)


@pytest.mark.parametrize(
    "provider,model,fixture,usage_field,required_field",
    [
        ("anthropic", CLAUDE, "claude_response", "usage", "output_tokens"),
        ("gemini", GEMINI, "gemini_response", "usageMetadata", "candidatesTokenCount"),
    ],
)
def test_missing_mandatory_usage_rejects_response(
    request, provider, model, fixture, usage_field, required_field
):
    envelope = request.getfixturevalue(fixture)
    del envelope[usage_field][required_field]
    with pytest.raises(ValueError):
        decode_response(provider, model, envelope)


@pytest.mark.parametrize("reason", ["max_tokens", "tool_use", "refusal"])
def test_anthropic_rejects_incomplete_or_disallowed_finishes(claude_response, reason):
    claude_response["stop_reason"] = reason
    with pytest.raises(ValueError):
        decode_response("anthropic", CLAUDE, claude_response)


@pytest.mark.parametrize("reason", ["MAX_TOKENS", "SAFETY", "RECITATION"])
def test_gemini_rejects_incomplete_or_disallowed_finishes(gemini_response, reason):
    gemini_response["candidates"][0]["finishReason"] = reason
    with pytest.raises(ValueError):
        decode_response("gemini", GEMINI, gemini_response)


def test_anthropic_rejects_tool_content_even_on_normal_finish(claude_response):
    claude_response["content"].append(
        {"type": "tool_use", "id": "fixture-tool", "name": "grade", "input": {}}
    )
    with pytest.raises(ValueError):
        decode_response("anthropic", CLAUDE, claude_response)


def test_gemini_rejects_tool_content_even_on_normal_finish(gemini_response):
    gemini_response["candidates"][0]["content"]["parts"].append(
        {"functionCall": {"name": "grade", "args": {}}}
    )
    with pytest.raises(ValueError):
        decode_response("gemini", GEMINI, gemini_response)


def test_gemini_rejects_ambiguous_multiple_candidates(gemini_response):
    gemini_response["candidates"] *= 2
    with pytest.raises(ValueError):
        decode_response("gemini", GEMINI, gemini_response)


@pytest.mark.parametrize(
    "provider,model,fixture,model_field,other_model",
    [
        ("anthropic", CLAUDE, "claude_response", "model", "claude-sonnet-4"),
        ("gemini", GEMINI, "gemini_response", "modelVersion", "gemini-2.5-flash"),
    ],
)
def test_rejects_unexpected_model(
    request, provider, model, fixture, model_field, other_model
):
    envelope = request.getfixturevalue(fixture)
    envelope[model_field] = other_model
    with pytest.raises(ValueError):
        decode_response(provider, model, envelope)


def test_rejects_oversize_output(claude_response, gemini_response):
    oversize = "س" * 4_001
    claude_response["content"][0]["text"] = oversize
    gemini_response["candidates"][0]["content"]["parts"][0]["text"] = oversize
    with pytest.raises(ValueError):
        decode_response("anthropic", CLAUDE, claude_response)
    with pytest.raises(ValueError):
        decode_response("gemini", GEMINI, gemini_response)


@pytest.mark.parametrize(
    "provider,model,fixture",
    [
        ("anthropic", CLAUDE, "claude_response"),
        ("gemini", GEMINI, "gemini_response"),
    ],
)
def test_codecs_build_vendor_envelopes_offline_without_credentials(
    request, monkeypatch, provider, model, fixture
):
    def deny_network(*args, **kwargs):
        pytest.fail("An offline codec attempted to open a network socket")

    monkeypatch.setattr(socket, "socket", deny_network)
    monkeypatch.setattr(socket, "create_connection", deny_network)
    credential_names = {"ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"}
    read_env = type(os.environ).__getitem__

    def deny_credential_reads(environ, name):
        if name in credential_names:
            pytest.fail("An offline codec attempted to read an API credential")
        return read_env(environ, name)

    monkeypatch.setattr(type(os.environ), "__getitem__", deny_credential_reads)

    source = "وحدة تدريبية عن الكسور."
    query = "كيف أبدأ؟"
    envelope = encode_request(
        provider, model, source, query, "fractions.intro", "guided",
        max_output_tokens=37,
    )
    if provider == "anthropic":
        assert envelope["model"] == model
        assert envelope["max_tokens"] == 37
        message = envelope["messages"][0]
        assert message["role"] == "user"
        context = json.loads(message["content"])
    else:
        assert envelope["generationConfig"]["maxOutputTokens"] == 37
        message = envelope["contents"][0]
        assert message["role"] == "user"
        context = json.loads(message["parts"][0]["text"])

    serialized = json.dumps(envelope, ensure_ascii=False)
    assert context == {
        "source": source,
        "query": query,
        "anchor": "fractions.intro",
        "stage": "guided",
    }
    assert "Authorization" not in serialized
    assert '"answer_key"' not in serialized
    assert '"tools"' not in serialized

    result = decode_response(provider, model, request.getfixturevalue(fixture))
    assert result.text == HINT


@pytest.mark.parametrize("max_output_tokens", [True, 0, 257])
def test_request_rejects_invalid_output_limit(max_output_tokens):
    with pytest.raises(ValueError):
        encode_request(
            "anthropic", CLAUDE, "Lesson excerpt", "What is the first step?",
            "fractions.intro", "guided", max_output_tokens=max_output_tokens,
        )


@pytest.mark.parametrize(
    "provider,model",
    [("anthropic", GEMINI), ("gemini", CLAUDE), ("openai", "fixture-model")],
)
def test_request_rejects_unapproved_provider_model_pairs(provider, model):
    with pytest.raises(ValueError):
        encode_request(
            provider, model, "Lesson excerpt", "What is the first step?",
            "fractions.intro", "guided",
        )


def test_gemini_prompt_block_overrides_success_shape(gemini_response):
    gemini_response['promptFeedback'] = {'blockReason': 'SAFETY'}
    with pytest.raises(ValueError):
        decode_response('gemini', GEMINI, gemini_response)


@pytest.mark.parametrize('count', [1, True, -1, '0'])
def test_gemini_tool_usage_is_not_a_text_only_result(gemini_response, count):
    gemini_response['usageMetadata'].pop('totalTokenCount')
    gemini_response['usageMetadata']['toolUsePromptTokenCount'] = count
    with pytest.raises(ValueError):
        decode_response('gemini', GEMINI, gemini_response)
