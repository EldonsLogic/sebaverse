"""Composition checks with authored byte responses; never constructs a socket."""
import hashlib
import io
import json

import pytest

from modules.providers.offline import encode_request, decode_response
from modules.providers.offline_budget import OfflineBudget
from modules.providers.transport import run_exchange, TransportError


class Connection:
    sock = None
    timeout = None

    def __init__(self, payload):
        self.response = io.BytesIO(json.dumps(payload).encode())
        self.closed = False
        self.status = 200

    def request(self, method, path, **kwargs):
        self.body = kwargs['body']

    def getresponse(self):
        return self

    def getheader(self, name):
        return 'application/json'

    def read(self, size):
        return self.response.read(size)

    def close(self):
        self.closed = True


def test_composed_codec_exchange_and_usage_remain_simulated():
    model = 'claude-haiku-4-5'
    body = encode_request('anthropic', model, 'Reviewed synthetic lesson.', 'Explain this.', 'material.fixture', 'explain')
    connection = Connection({'id': 'fixture.request', 'model': model, 'stop_reason': 'end_turn',
        'content': [{'type': 'text', 'text': 'Synthetic answer.'}], 'usage': {'input_tokens': 20, 'output_tokens': 5}})
    ledger = OfflineBudget(100, 1)
    ledger.reserve('fixture', hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(), 100)
    result = run_exchange('anthropic', model, body, connection_factory=lambda host, timeout: connection)
    decoded = decode_response('anthropic', model, result.payload)
    # Authored fixture accounting, not a production price function or bill.
    ledger.settle('fixture', outcome='usage', actual_micro_usd=25)
    assert result.origin == decoded.receipt.origin == 'simulated'
    assert ledger.snapshot().settled_micro_usd == 25
    assert ledger.snapshot().held_micro_usd == 0
    assert connection.closed


def test_failed_simulated_dispatch_does_not_release_unknown_budget():
    connection = Connection({})
    def fail(*args, **kwargs):
        raise TimeoutError('synthetic transport failure')
    connection.request = fail
    ledger = OfflineBudget(100, 2)
    ledger.reserve('attempt', 'a' * 64, 100)
    with pytest.raises(TransportError) as caught:
        run_exchange('gemini', 'gemini-2.5-flash-lite', {}, connection_factory=lambda host, timeout: connection)
    assert caught.value.billing == 'unknown'
    ledger.settle('attempt', outcome='unknown')
    with pytest.raises(ValueError):
        ledger.reserve('second-provider', 'b' * 64, 1)
    assert ledger.snapshot().held_micro_usd == 100
    assert connection.closed
