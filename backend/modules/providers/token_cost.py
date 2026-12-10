"""Versioned integer quotes for simulated text token receipts."""

from dataclasses import dataclass
import re

from .offline import Provider, SimulatedReceipt


_TOKENS_PER_MILLION = 1_000_000
_MAX_TOKENS = 1_000_000
_MAX_RATE = 100_000_000_000
_IDENTITY = re.compile(r'[A-Za-z0-9._-]{1,96}')


def _check_identity(value: str) -> None:
    if type(value) is not str or not _IDENTITY.fullmatch(value):
        raise ValueError('Invalid token accounting identity')


def _check_amount(value: int, maximum: int) -> None:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError('Invalid token accounting amount')


@dataclass(frozen=True)
class PriceCard:
    provider: Provider
    model: str
    version: str
    input_micro_usd_per_million: int
    output_micro_usd_per_million: int
    cache_read_micro_usd_per_million: int
    cache_write_micro_usd_per_million: int
    thinking_micro_usd_per_million: int

    def __post_init__(self) -> None:
        _validate_card(self)


def _validate_card(card: PriceCard) -> None:
    if type(card) is not PriceCard:
        raise ValueError('Price card unavailable')
    _check_identity(card.provider)
    _check_identity(card.model)
    _check_identity(card.version)
    if card.provider not in ('anthropic', 'gemini'):
        raise ValueError('Invalid price card provider')
    for rate in (
        card.input_micro_usd_per_million,
        card.output_micro_usd_per_million,
        card.cache_read_micro_usd_per_million,
        card.cache_write_micro_usd_per_million,
        card.thinking_micro_usd_per_million,
    ):
        _check_amount(rate, _MAX_RATE)


@dataclass(frozen=True)
class CostReceipt:
    receipt: SimulatedReceipt
    price_version: str
    cost_micro_usd: int
    uncached_input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    thinking_tokens: int


def _ceil_micro_usd(weighted_tokens: int) -> int:
    return (weighted_tokens + _TOKENS_PER_MILLION - 1) // _TOKENS_PER_MILLION


def quote_receipt(receipt: SimulatedReceipt, card: PriceCard) -> CostReceipt:
    """Quote a simulated receipt using an explicit, matching price card."""
    _validate_card(card)
    if (
        type(receipt) is not SimulatedReceipt
        or type(receipt.origin) is not str
        or receipt.origin != 'simulated'
    ):
        raise ValueError('Simulated receipt required')
    _check_identity(receipt.provider)
    _check_identity(receipt.model)
    _check_identity(receipt.request_id)
    if (receipt.provider, receipt.model) != (card.provider, card.model):
        raise ValueError('Receipt does not match price card')

    uncached = receipt.input_tokens
    output = receipt.output_tokens
    read = receipt.cached_input_tokens
    write = receipt.cache_creation_tokens
    thinking = receipt.thoughts_tokens
    for count in (uncached, output, read, write, thinking):
        _check_amount(count, _MAX_TOKENS)

    if card.provider == 'gemini':
        if read > uncached or write:
            raise ValueError('Invalid Gemini cache token counts')
        uncached -= read
    elif thinking:
        raise ValueError('Unsupported Anthropic thinking token count')

    weighted_tokens = (
        uncached * card.input_micro_usd_per_million
        + output * card.output_micro_usd_per_million
        + read * card.cache_read_micro_usd_per_million
        + write * card.cache_write_micro_usd_per_million
        + thinking * card.thinking_micro_usd_per_million
    )
    return CostReceipt(
        receipt=receipt,
        price_version=card.version,
        cost_micro_usd=_ceil_micro_usd(weighted_tokens),
        uncached_input_tokens=uncached,
        output_tokens=output,
        cache_read_tokens=read,
        cache_write_tokens=write,
        thinking_tokens=thinking,
    )


def conservative_reserve(
    card: PriceCard,
    max_input_tokens: int,
    max_output_tokens: int,
    max_thinking_tokens: int = 0,
) -> int:
    """Quote a ceiling where the input limit includes every cache category."""
    _validate_card(card)
    for count in (max_input_tokens, max_output_tokens, max_thinking_tokens):
        _check_amount(count, _MAX_TOKENS)

    input_rate = max(card.input_micro_usd_per_million, card.cache_read_micro_usd_per_million)
    if card.provider == 'anthropic':
        if max_thinking_tokens:
            raise ValueError('Unsupported Anthropic thinking token limit')
        input_rate = max(input_rate, card.cache_write_micro_usd_per_million)

    return _ceil_micro_usd(
        max_input_tokens * input_rate
        + max_output_tokens * card.output_micro_usd_per_million
        + max_thinking_tokens * card.thinking_micro_usd_per_million
    )
