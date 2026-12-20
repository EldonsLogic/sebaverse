"""Native Haiku 5.5 billing: price only the reviewed standard global tier."""
from datetime import datetime, timedelta, timezone

import pytest

from modules.providers import api_smoke, haiku55_usage as usage


def payload(**changes):
    return {
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "id": "msg_haiku55_fixture",
        "service_tier": "standard",
        "inference_geo": "global",
        "content": [{"type": "text", "text": "fixture"}],
        "usage": {"input_tokens": 1, "output_tokens": 1},
        **changes,
    }


def test_price_version_is_utc_bounded_and_legacy_rates_remain_unchanged():
    assert usage.MODEL == "claude-haiku-5-5"
    assert usage.PRICE_VERSION == "haiku5.5-20261215"
    assert usage.price_review_current(datetime(2026, 12, 15, tzinfo=timezone.utc))
    assert usage.price_review_current(datetime(2026, 12, 17, 23, 59, 59, tzinfo=timezone.utc))
    assert not usage.price_review_current(datetime(2026, 12, 18, tzinfo=timezone.utc))
    assert usage.price_review_current(datetime(2026, 12, 15, tzinfo=timezone(timedelta(hours=-1))))

    old, old_cost = api_smoke._usage({
        "type": "message", "role": "assistant", "model": "claude-haiku-4-5-20251001",
        "id": "msg_legacy", "usage": {"input_tokens": 10, "output_tokens": 1},
    })
    assert old["price_version"] == "haiku4.5-20261211"
    assert old_cost == 15


def test_native_cache_and_thinking_usage_are_included_and_rounded_up():
    receipt, cost = usage._usage(payload(
        usage={
            "input_tokens": 11,
            "output_tokens": 10,
            "cache_read_input_tokens": 7,
            "cache_creation_input_tokens": 5,
            "cache_creation": {"ephemeral_5m_input_tokens": 5},
            "output_tokens_details": {"thinking_tokens": 4},
        },
    ), http_request_id="req_fixture")

    assert receipt == {
        "model": "claude-haiku-5-5",
        "message_id": "msg_haiku55_fixture",
        "request_id": "req_fixture",
        "price_version": "haiku5.5-20261215",
        "input_tokens": 11,
        "output_tokens": 10,
        "cache_read_tokens": 7,
        "cache_write_tokens": 5,
    }
    # Thinking is a breakdown of output_tokens, not an extra charge.
    assert cost == 7


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"model": "claude-haiku-4-5-20251001"}, "model"),
        ({"service_tier": "priority"}, "tier"),
        ({"inference_geo": "us"}, "geo"),
        ({"speed": "fast"}, "speed"),
        ({"usage": {"input_tokens": 1, "output_tokens": 1,
                     "server_tool_use": {"web_search_requests": 1}}}, "tools"),
        ({"usage": {"input_tokens": 100_001, "output_tokens": 0}}, "context"),
        ({"usage": {"input_tokens": 1, "output_tokens": 10,
                     "cache_creation_input_tokens": 5,
                     "cache_creation": {"ephemeral_1h_input_tokens": 5}}}, "hour-cache"),
    ],
)
def test_unsupported_pricing_dimensions_are_rejected(changes, message):
    with pytest.raises(ValueError):
        usage._usage(payload(**changes))

