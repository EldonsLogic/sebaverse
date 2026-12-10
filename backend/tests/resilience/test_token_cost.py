from dataclasses import FrozenInstanceError, replace

import pytest

from modules.providers.offline import SimulatedReceipt
from modules.providers.token_cost import PriceCard, conservative_reserve, quote_receipt


@pytest.fixture
def fictional_card():
    return PriceCard(
        provider="anthropic",
        model="claude-fixture",
        version="fictional-v1",
        input_micro_usd_per_million=10_000_001,
        output_micro_usd_per_million=20_000_001,
        cache_read_micro_usd_per_million=1_000_001,
        cache_write_micro_usd_per_million=30_000_001,
        thinking_micro_usd_per_million=40_000_001,
    )


@pytest.fixture
def simulated_receipt(fictional_card):
    return SimulatedReceipt(
        provider=fictional_card.provider,
        model=fictional_card.model,
        request_id="fixture-1",
        input_tokens=2_000,
        output_tokens=500,
        cached_input_tokens=1_000,
        cache_creation_tokens=300,
        thoughts_tokens=0,
    )


def test_anthropic_quotes_distinct_buckets_and_rounds_once(fictional_card, simulated_receipt):
    quote = quote_receipt(simulated_receipt, fictional_card)

    assert quote.receipt is simulated_receipt
    assert quote.receipt.origin == "simulated"
    assert quote.price_version == "fictional-v1"
    assert quote.cost_micro_usd == 40_001
    assert (
        quote.uncached_input_tokens, quote.output_tokens,
        quote.cache_read_tokens, quote.cache_write_tokens, quote.thinking_tokens,
    ) == (2_000, 500, 1_000, 300, 0)
    with pytest.raises(FrozenInstanceError):
        quote.cost_micro_usd = 0
    with pytest.raises(FrozenInstanceError):
        fictional_card.version = "fictional-v2"


def test_gemini_quotes_cached_subset_and_separate_thoughts(fictional_card, simulated_receipt):
    card = replace(fictional_card, provider="gemini", model="gemini-fixture")
    receipt = replace(
        simulated_receipt, provider=card.provider, model=card.model,
        cache_creation_tokens=0, thoughts_tokens=200,
    )
    quote = quote_receipt(receipt, card)

    assert quote.cost_micro_usd == 29_001
    assert (
        quote.uncached_input_tokens, quote.output_tokens,
        quote.cache_read_tokens, quote.cache_write_tokens, quote.thinking_tokens,
    ) == (1_000, 500, 1_000, 0, 200)
    assert quote_receipt(replace(receipt, input_tokens=1_000), card).uncached_input_tokens == 0
    with pytest.raises(ValueError, match="Gemini cache"):
        quote_receipt(replace(receipt, input_tokens=999), card)
    with pytest.raises(ValueError, match="Gemini cache"):
        quote_receipt(replace(receipt, cache_creation_tokens=1), card)


def test_price_card_version_tracks_the_explicit_rate_set(fictional_card, simulated_receipt):
    old_quote = quote_receipt(simulated_receipt, fictional_card)
    new_card = replace(
        fictional_card, version="fictional-v2", input_micro_usd_per_million=15_000_001,
    )
    new_quote = quote_receipt(simulated_receipt, new_card)

    assert old_quote.receipt is new_quote.receipt
    assert old_quote.price_version == "fictional-v1"
    assert new_quote.price_version == "fictional-v2"
    assert new_quote.cost_micro_usd - old_quote.cost_micro_usd == 10_000


@pytest.mark.parametrize("change", [
    {"provider": "gemini"}, {"model": "other-fixture"}, {"request_id": "\nforged"},
    {"thoughts_tokens": 1},
])
def test_quote_rejects_invalid_receipt_identity_or_category(
    fictional_card, simulated_receipt, change,
):
    with pytest.raises(ValueError):
        quote_receipt(replace(simulated_receipt, **change), fictional_card)


def test_quote_requires_simulated_origin(fictional_card, simulated_receipt):
    with pytest.raises(ValueError, match="Simulated receipt required"):
        quote_receipt(object(), fictional_card)
    object.__setattr__(simulated_receipt, "origin", "unverified")
    with pytest.raises(ValueError, match="Simulated receipt required"):
        quote_receipt(simulated_receipt, fictional_card)


@pytest.mark.parametrize("field", [
    "input_tokens", "output_tokens", "cached_input_tokens", "cache_creation_tokens", "thoughts_tokens",
])
@pytest.mark.parametrize("count", [False, -1, float("nan"), 10**200])
def test_quote_rejects_invalid_original_counts(fictional_card, simulated_receipt, field, count):
    with pytest.raises(ValueError, match="accounting amount"):
        quote_receipt(replace(simulated_receipt, **{field: count}), fictional_card)


@pytest.mark.parametrize("change", [
    {"provider": "unknown"}, {"provider": 1}, {"model": "unsafe/model"},
    {"version": ""}, {"version": "a" * 97}, {"input_micro_usd_per_million": True},
    {"output_micro_usd_per_million": -1}, {"cache_read_micro_usd_per_million": None},
    {"cache_write_micro_usd_per_million": float("nan")},
    {"thinking_micro_usd_per_million": 10**200},
])
def test_card_rejects_invalid_identity_or_rates(fictional_card, change):
    with pytest.raises(ValueError):
        replace(fictional_card, **change)


def test_accounting_revalidates_cards_and_requires_explicit_rates(fictional_card, simulated_receipt):
    with pytest.raises(ValueError, match="Price card unavailable"):
        quote_receipt(simulated_receipt, None)
    object.__setattr__(fictional_card, "thinking_micro_usd_per_million", False)
    with pytest.raises(ValueError, match="accounting amount"):
        quote_receipt(simulated_receipt, fictional_card)
    with pytest.raises(ValueError, match="accounting amount"):
        conservative_reserve(fictional_card, 0, 0)


def test_anthropic_reserve_covers_cache_writes(fictional_card, simulated_receipt):
    reserve = conservative_reserve(fictional_card, 3_300, 500)

    assert reserve == 109_001
    assert reserve >= quote_receipt(simulated_receipt, fictional_card).cost_micro_usd
    with pytest.raises(ValueError, match="Anthropic thinking"):
        conservative_reserve(fictional_card, 3_300, 500, 1)


def test_gemini_reserve_includes_full_input_and_independent_thinking(fictional_card):
    card = replace(fictional_card, provider="gemini")

    assert conservative_reserve(card, 2_000, 500, 200) == 38_001
    surcharged_reads = replace(card, cache_read_micro_usd_per_million=11_000_000)
    assert conservative_reserve(surcharged_reads, 2_000, 500, 200) == 40_001


@pytest.mark.parametrize("counts", [
    (True, 1, 1), (1, -1, 1), (1, 1, float("nan")), (10**200, 1, 1),
])
def test_reserve_rejects_invalid_limits(fictional_card, counts):
    with pytest.raises(ValueError, match="accounting amount"):
        conservative_reserve(replace(fictional_card, provider="gemini"), *counts)


def test_explicit_zero_price_is_distinct_from_missing_card(fictional_card, simulated_receipt):
    card = PriceCard(fictional_card.provider, fictional_card.model, "fictional-zero", 0, 0, 0, 0, 0)

    assert quote_receipt(simulated_receipt, card).cost_micro_usd == 0
    assert conservative_reserve(card, 10, 10) == 0
