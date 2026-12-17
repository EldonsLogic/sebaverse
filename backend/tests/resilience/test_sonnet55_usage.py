"""Fake native receipts for the bounded Sonnet 5.5 price review."""
from datetime import datetime, timezone

import pytest

from modules.providers import sonnet55_usage as usage


def payload(**changes):
    return dict(dict(type='message', role='assistant', model='claude-sonnet-5-5',
                id='msg_sonnet_fixture', service_tier='standard', inference_geo='global',
                usage={'input_tokens': 1, 'output_tokens': 1}), **changes)


def test_review_window_is_exact_and_requires_aware_datetime():
    assert usage.PRICE_VERSION == 'sonnet5.5-20261217'
    assert not usage.price_review_current(datetime(2026, 12, 16, 23, 59, 59, tzinfo=timezone.utc))
    assert usage.price_review_current(datetime(2026, 12, 17, tzinfo=timezone.utc))
    assert usage.price_review_current(datetime(2026, 12, 17, 23, 59, 59, tzinfo=timezone.utc))
    assert not usage.price_review_current(datetime(2026, 12, 18, tzinfo=timezone.utc))
    assert not usage.price_review_current(datetime(2026, 12, 17))


def test_native_cache_rounding_and_thinking_counted_once():
    native = {'input_tokens': 11, 'output_tokens': 10, 'cache_read_input_tokens': 7,
              'cache_creation_input_tokens': 5,
              'cache_creation': {'ephemeral_5m_input_tokens': 5},
              'output_tokens_details': {'thinking_tokens': 4}}
    receipt, cost = usage._usage(payload(usage=native), http_request_id='req_fixture')
    assert receipt == dict(model='claude-sonnet-5-5', message_id='msg_sonnet_fixture',
                           request_id='req_fixture', price_version=usage.PRICE_VERSION,
                           input_tokens=11, output_tokens=10, cache_read_tokens=7, cache_write_tokens=5)
    assert cost == 136  # ceil(22 + 100 + .7 + 12.5), including thinking in output.
    native.pop('output_tokens_details')
    assert usage._usage(payload(usage=native))[1] == cost
    assert usage._usage(payload(usage={'input_tokens': 0, 'output_tokens': 0,
        'cache_read_input_tokens': 1}))[1] == 1


@pytest.mark.parametrize('raw', [
    {}, {'input_tokens': True, 'output_tokens': 1},
    {'input_tokens': -1, 'output_tokens': 1}, {'input_tokens': 1.0, 'output_tokens': 1},
    {'input_tokens': 1, 'output_tokens': 1, 'new_billable_unit': 0},
    {'input_tokens': 1, 'output_tokens': 1, 'output_tokens_details': {'thinking_tokens': 2}},
    {'input_tokens': 1, 'output_tokens': 1, 'output_tokens_details': {'thinking_tokens': True}},
    {'input_tokens': 1, 'output_tokens': 1, 'server_tool_use': {'web_search_requests': 1}},
    {'input_tokens': 1, 'output_tokens': 1, 'cache_creation_input_tokens': 1},
    {'input_tokens': 1, 'output_tokens': 1, 'cache_creation_input_tokens': 1,
     'cache_creation': {'ephemeral_1h_input_tokens': 1}},
    {'input_tokens': 99_999, 'output_tokens': 1, 'cache_read_input_tokens': 2},
])
def test_invalid_or_unknown_native_usage_cannot_be_priced(raw):
    with pytest.raises(ValueError):
        usage._usage(payload(usage=raw))


@pytest.mark.parametrize('changes', [
    {'model': 'claude-haiku-5-5'}, {'service_tier': 'priority'},
    {'inference_geo': 'us'}, {'speed': 'fast'},
])
def test_unreviewed_pricing_dimensions_fail(changes):
    with pytest.raises(ValueError):
        usage._usage(payload(**changes))


def test_combined_context_boundary_is_inclusive():
    receipt, cost = usage._usage(payload(usage={
        'input_tokens': 99_999, 'output_tokens': 0, 'cache_read_input_tokens': 1}))
    assert receipt['input_tokens'] + receipt['cache_read_tokens'] == 100_000
    assert cost == 199_999


def test_sonnet_auth_is_opt_in_exact_model_and_does_not_read_other_credentials():
    from modules.providers.sonnet55_authentication import make_authenticated_factory
    class Unreadable:
        def get(self, key):
            pytest.fail('Credential read before validating scope')
    for options in ({}, {'enabled': True, 'provider': 'google'},
                    {'enabled': True, 'model': 'claude-haiku-5-5'}):
        arguments = dict(provider='anthropic', model='claude-sonnet-5-5', environ=Unreadable())
        arguments.update(options)
        with pytest.raises(ValueError):
            make_authenticated_factory(**arguments)
    factory = make_authenticated_factory('anthropic', 'claude-sonnet-5-5', enabled=True,
        environ={'ANTHROPIC_API_KEY': 'synthetic-auth-fixture-key'})
    assert factory.origin == 'authenticated_provider'
    with pytest.raises(ValueError):
        factory('attacker.example', 15)
