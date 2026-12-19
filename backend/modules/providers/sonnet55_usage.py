"""Reviewed short-context, global Claude Sonnet 5.5 usage for the operator comparison."""

from datetime import datetime, timezone

from .api_smoke import _native_usage, _price_usage

MODEL = 'claude-sonnet-5-5'
PRICE_VERSION = 'sonnet5.5-20261217'
PRICE_UNTIL = datetime(2026, 12, 18, tzinfo=timezone.utc)
_PRICE_START = datetime(2026, 12, 17, tzinfo=timezone.utc)
_MAX_PRICED_INPUT_TOKENS = 100_000


def price_review_current(now=None):
    now = datetime.now(timezone.utc) if now is None else now
    return (isinstance(now, datetime) and now.tzinfo is not None and now.utcoffset() is not None
            and _PRICE_START <= now < PRICE_UNTIL)


def _usage(payload, http_request_id=None):
    receipt = _native_usage(payload, http_request_id, models={MODEL}, price_version=PRICE_VERSION,
                            geographies=(None, 'global'))
    if payload.get('speed') not in (None, 'standard'):
        raise ValueError('Unsupported speed pricing')
    prompt_tokens = receipt['input_tokens'] + receipt['cache_read_tokens'] + receipt['cache_write_tokens']
    if prompt_tokens > _MAX_PRICED_INPUT_TOKENS:
        raise ValueError('Unsupported context pricing tier')
    return receipt, _price_usage(receipt, input_rate=2_000_000, output_rate=10_000_000,
                                 cache_read_rate=100_000, cache_write_rate=2_500_000)
