"""Offline checks for the inputs accepted by the durable cost service."""
from hashlib import sha256
from uuid import uuid4

import pytest

from modules.providers.token_cost import PriceCard
from modules.usage import cost_service


@pytest.mark.parametrize(
    'invalid',
    [
        {'command_key': 'synthetic free text'},
        {'command_key': 'x' * 97},
        {'request_digest': 'raw fixture text'},
        {'request_digest': 'A' * 64},
        {'card': {'provider': 'anthropic'}},
        {'max_input_tokens': True},
        {'max_output_tokens': -1},
        {'max_thinking_tokens': 1},
    ],
)
def test_reservation_rejects_invalid_metadata_before_scope_lookup(monkeypatch, invalid):
    def unexpected_lookup(*args):
        pytest.fail('Invalid reservation metadata reached the scope lookup')

    monkeypatch.setattr(cost_service, '_scope_locked', unexpected_lookup)
    arguments = {
        'actor': object(),
        'resource_id': uuid4(),
        'budget_id': uuid4(),
        'command_key': 'synthetic-key',
        'request_digest': sha256(b'synthetic request').hexdigest(),
        'card': PriceCard('anthropic', 'fixture-model', 'fixture-v1', *(1_000_000,) * 5),
        'max_input_tokens': 50,
        'max_output_tokens': 10,
    }
    # Bypass Django's transaction wrapper so offline tests open no database.
    with pytest.raises(ValueError):
        cost_service.reserve_cost.__wrapped__(**(arguments | invalid))
