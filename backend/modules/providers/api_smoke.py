"""Operator-only, one-request Anthropic connectivity check; disabled by default.

No curriculum, learner data or answer keys are sent. This is not tutoring
qualification. Only a native usage response is priced; uncertainty remains held.
"""
from datetime import datetime, timezone
import json
import math
import os
import pwd
import sys
from pathlib import Path
import re
import time

from .authentication import make_authenticated_factory
from .operator_budget import EvaluationLedger
from .transport import _decode_object

MODEL = 'claude-haiku-4-5'
MODELS = {MODEL, 'claude-haiku-4-5-20251001'}
PRICE_VERSION = 'haiku4.5-20261211'
PRICE_UNTIL = datetime(2026, 12, 18, tzinfo=timezone.utc)
HOLD = 10_000
MAX_OUTPUT = 8
_TIMEOUT = 15.0
_MAX_BYTES = 65_536
_ID = re.compile(r'[A-Za-z0-9._-]{1,96}')


def _default_ledger():
    # Shared by all checkouts for this OS account; no environment path override.
    home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    if sys.platform == 'darwin':
        parent = home / 'Library/Application Support/Sebaverse'
    else:
        parent = home / '.local/share/sebaverse'
    if parent.is_symlink():
        raise ValueError('Unsafe evaluation directory')
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return EvaluationLedger(parent / 'provider-evaluation')


def _native_usage(payload, http_request_id, *, models, price_version, geographies):
    if (type(payload) is not dict or payload.get('type') != 'message' or payload.get('role') != 'assistant'
            or type(payload.get('model')) is not str or payload['model'] not in models
            or type(payload.get('id')) is not str or not _ID.fullmatch(payload['id'])):
        raise ValueError('Unverified provider response')
    raw = payload.get('usage')
    if type(raw) is not dict:
        raise ValueError('Unverified provider usage')
    allowed = {'input_tokens', 'output_tokens', 'cache_creation_input_tokens',
               'cache_read_input_tokens', 'cache_creation', 'server_tool_use',
               'service_tier', 'inference_geo', 'speed', 'output_tokens_details'}
    if any(field not in allowed for field in raw):
        raise ValueError('Unknown usage dimension')
    result = {'model': payload['model'], 'message_id': payload['id'], 'price_version': price_version}
    if http_request_id is not None:
        if type(http_request_id) is not str or not _ID.fullmatch(http_request_id):
            raise ValueError('Unverified HTTP request ID')
        result['request_id'] = http_request_id
    fields = {'input_tokens': 'input_tokens', 'output_tokens': 'output_tokens',
              'cache_read_tokens': 'cache_read_input_tokens', 'cache_write_tokens': 'cache_creation_input_tokens'}
    for target, source in fields.items():
        value = raw.get(source, 0 if target.startswith('cache_') else None)
        if type(value) is not int or not 0 <= value <= 1_000_000:
            raise ValueError('Unverified provider usage')
        result[target] = value
    details = raw.get('output_tokens_details')
    if details is not None:
        if (type(details) is not dict or set(details) != {'thinking_tokens'}
                or type(details['thinking_tokens']) is not int
                or not 0 <= details['thinking_tokens'] <= result['output_tokens']):
            raise ValueError('Invalid output token breakdown')
    # The breakdown is included in the authoritative output total, never added.
    # No server tools, cache creation, search, premium service tier or thinking
    # requested. Unknown billable dimensions cannot be priced as zero.
    for tier in (payload.get('service_tier'), raw.get('service_tier')):
        if tier not in (None, 'standard'):
            raise ValueError('Unsupported service tier')
    if any(geo not in geographies for geo in (payload.get('inference_geo'), raw.get('inference_geo'))):
        raise ValueError('Unsupported geographic pricing')
    if raw.get('speed') not in (None, 'standard'):
        raise ValueError('Unsupported speed pricing')
    tools = raw.get('server_tool_use')
    if tools is not None:
        if type(tools) is not dict or any(
            k not in {'web_search_requests', 'web_fetch_requests', 'code_execution_requests'}
            or type(v) is not int or v != 0 for k, v in tools.items()
        ):
            raise ValueError('Unsupported usage dimension')
    cache = raw.get('cache_creation')
    if result['cache_write_tokens'] and cache is None:
        raise ValueError('Cache duration unknown')
    if cache is not None:
        if type(cache) is not dict or any(k not in {'ephemeral_5m_input_tokens', 'ephemeral_1h_input_tokens'} for k in cache):
            raise ValueError('Unsupported cache pricing')
        hour = cache.get('ephemeral_1h_input_tokens', 0)
        if type(hour) is not int or hour != 0:
            raise ValueError('Unsupported cache pricing')
        five = cache.get('ephemeral_5m_input_tokens', 0)
        if type(five) is not int or five != result['cache_write_tokens']:
            raise ValueError('Unsupported cache pricing')
    return result


def _price_usage(usage, *, input_rate, output_rate, cache_read_rate, cache_write_rate):
    """Return the rounded-up micro-USD charge using rates per million tokens."""
    weighted = (usage['input_tokens'] * input_rate + usage['output_tokens'] * output_rate
                + usage['cache_read_tokens'] * cache_read_rate + usage['cache_write_tokens'] * cache_write_rate)
    return (weighted + 999_999) // 1_000_000


def _usage(payload, http_request_id=None):
    result = _native_usage(payload, http_request_id, models=MODELS, price_version=PRICE_VERSION,
                           geographies=(None, 'global', 'not_available'))
    return result, _price_usage(result, input_rate=1_000_000, output_rate=5_000_000,
                                cache_read_rate=100_000, cache_write_rate=1_250_000)


def price_review_current(now=None):
    now = datetime.now(timezone.utc) if now is None else now
    return (isinstance(now, datetime) and now.tzinfo is not None and now.utcoffset() is not None
            and datetime(2026, 12, 11, tzinfo=timezone.utc) <= now < PRICE_UNTIL)


def _save_response(ledger, reservation, payload, request_id, secret):
    # Only fixed-prompt operator responses, in private storage outside Git.
    stack = [payload, request_id]
    nodes = 0
    while stack:
        item = stack.pop()
        nodes += 1
        if nodes > 10_000:
            raise ValueError('Unsafe receipt')
        if type(item) is str and secret in item:
            raise ValueError('Unsafe receipt')
        if type(item) is dict:
            stack.extend(item.keys())
            stack.extend(item.values())
        elif type(item) is list:
            stack.extend(item)
    record = {'version': 1, 'reservation': reservation, 'model': MODEL,
              'response': payload, 'request_id': request_id}
    data = json.dumps(record, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()
    ledger.save_private_response(reservation, data)


def replay_latest(*, ledger=None):
    """Validate a saved local response without network, key or settlement."""
    try:
        ledger = _default_ledger() if ledger is None else ledger
        reservation, data = ledger.load_latest_response()
        record = _decode_object(data)
        if (set(record) != {'version', 'reservation', 'model', 'response', 'request_id'}
                or type(record['version']) is not int or record['version'] != 1
                or record['reservation'] != reservation or record['model'] != MODEL
                or type(record['response']) is not dict):
            raise ValueError('Invalid receipt')
        usage, cost = _usage(record['response'], record['request_id'])
        return {'status': 'replay_validated', 'cost_micro_usd': cost,
                'input_tokens': usage['input_tokens'], 'output_tokens': usage['output_tokens'],
                'ledger_changed': False}
    except Exception:
        return {'status': 'failed', 'reason': 'private_receipt_unverified', 'ledger_changed': False}


def run_smoke(*, live=False, key_reader=None, connection_factory=None, ledger=None,
              clock=time.monotonic, now=None, retry_unknown=False, final_verification=False, operator_diagnostic=False):
    """One opt-in call; injected readers/connections are for offline tests only."""
    base = {'model': MODEL, 'reserved_micro_usd': HOLD, 'max_output_tokens': MAX_OUTPUT}
    if live is not True:
        return {**base, 'status': 'dry_run'}
    if (any(type(flag) is not bool for flag in (retry_unknown, final_verification, operator_diagnostic))
            or sum((retry_unknown, final_verification, operator_diagnostic)) > 1):
        return {**base, 'status': 'failed', 'reason': 'invalid_retry_selection'}
    if not price_review_current(now):
        return {**base, 'status': 'failed', 'reason': 'price_review_required'}
    try:
        key = os.environ.get('ANTHROPIC_API_KEY') if key_reader is None else key_reader()
        options = {}
        if connection_factory is not None:
            def connect(host, *, timeout, context):
                return connection_factory(host, timeout)
            options['connection_type'] = connect
        factory = make_authenticated_factory('anthropic', MODEL, enabled=True,
            environ={'ANTHROPIC_API_KEY': key}, **options)
    except Exception:
        return {**base, 'status': 'failed', 'reason': 'credential_unavailable'}

    reservation = None
    connection = response = None
    settled = False
    reason = 'budget_unavailable'
    stage = 'budget'
    http_status = None
    validation_detail = None
    private_receipt_saved = False
    result = None
    try:
        ledger = _default_ledger() if ledger is None else ledger
        if operator_diagnostic:
            reservation = ledger.reserve(HOLD, operator_diagnostic=True)
        elif final_verification:
            reservation = ledger.reserve(HOLD, final_verification=True)
        elif retry_unknown:
            reservation = ledger.reserve(HOLD, diagnostic_retry=True)
        else:
            reservation = ledger.reserve(HOLD)  # Durable before connection/send.
        reason = 'transport_unverified'
        start = clock()
        if type(start) not in (int, float) or not math.isfinite(start):
            raise ValueError('Invalid evaluation clock')
        deadline = start + _TIMEOUT
        def remaining():
            left = deadline - clock()
            if not math.isfinite(left) or left <= 0:
                raise TimeoutError('Evaluation deadline')
            return left
        stage = 'connection_setup'
        connection = factory('api.anthropic.com', remaining())
        body = json.dumps({'model': MODEL, 'max_tokens': MAX_OUTPUT,
            'messages': [{'role': 'user', 'content': 'Reply exactly OK.'}]}, separators=(',', ':')).encode()
        stage = 'request_send'
        connection.request('POST', '/v1/messages', body=body)
        remaining()
        stage = 'response_headers'
        response = connection.getresponse()
        remaining()
        if type(response.status) is not int or not 100 <= response.status <= 599:
            raise ValueError('Unverified HTTP status')
        if response.status != 200:
            reason = 'provider_http_error'
            http_status = response.status
            raise ValueError('Provider refused request')
        stage = 'response_body'
        content_type = response.getheader('Content-Type', '')
        if type(content_type) is not str or content_type.split(';', 1)[0].strip().lower() != 'application/json':
            raise ValueError('Unverified response format')
        headers = response.getheaders()
        lengths = [v for k, v in headers if k.lower() == 'content-length']
        transfers = [v for k, v in headers if k.lower() == 'transfer-encoding']
        declared = response.getheader('Content-Length')
        if len(lengths) > 1 or len(transfers) > 1 or (declared is not None and transfers):
            raise ValueError('Ambiguous response framing')
        if transfers and transfers[0].strip().lower() != 'chunked':
            raise ValueError('Unsupported response framing')
        expected_length = None
        if declared is not None:
            if type(declared) is not str or not re.fullmatch(r'[0-9]{1,6}', declared):
                raise ValueError('Invalid response length')
            expected_length = int(declared)
            if expected_length > _MAX_BYTES:
                raise ValueError('Oversized response')
        data = bytearray()
        read = getattr(response, 'read1', response.read)
        while True:
            connection.timeout = remaining()
            if connection.sock is not None:
                connection.sock.settimeout(remaining())
            part = read(min(4096, _MAX_BYTES - len(data) + 1))
            remaining()
            if type(part) is not bytes or len(data) + len(part) > _MAX_BYTES:
                raise ValueError('Unverified response size')
            if not part:
                break
            data.extend(part)
        if expected_length is not None and len(data) != expected_length:
            raise ValueError('Truncated response')
        reason = 'response_unverified'
        stage = 'usage_validation'
        payload = _decode_object(bytes(data))
        request_id = response.getheader('request-id')
        if final_verification or operator_diagnostic:
            stage = 'private_receipt'
            _save_response(ledger, reservation, payload, request_id, key)
            private_receipt_saved = True
            stage = 'usage_validation'
        usage, cost = _usage(payload, request_id)
        if any(key in value for value in usage.values() if type(value) is str):
            raise ValueError('Credential-like response metadata')
        stage = 'settlement'
        ledger.settle(reservation, cost, usage)
        settled = True
        content = payload.get('content')
        valid_text = (type(content) is list and bool(content)
                      and all(type(p) is dict and {'type', 'text'} <= set(p) <= {'type', 'text', 'citations'}
                              and p['type'] == 'text' and type(p['text']) is str
                              and p.get('citations') in (None, []) for p in content))
        expected = (valid_text and ''.join(p['text'] for p in content) == 'OK'
                    and payload.get('stop_reason') == 'end_turn'
                    and usage['output_tokens'] <= MAX_OUTPUT
                    and usage['input_tokens'] + usage['cache_read_tokens'] + usage['cache_write_tokens'] <= 1024)
        result = {**base, 'status': 'passed' if expected else 'unexpected_output',
                  'cost_micro_usd': cost, 'input_tokens': usage['input_tokens'],
                  'output_tokens': usage['output_tokens'], 'usage_origin': 'provider_reported'}
        if final_verification or operator_diagnostic:
            result['private_receipt_saved'] = private_receipt_saved
    except KeyboardInterrupt:
        reason = 'interrupted'
    except ValueError as error:
        if stage == 'usage_validation':
            # Only local fixed messages are mapped. Never print provider data,
            # unknown field names, exception values or body fragments.
            validation_detail = {
                'Unverified provider response': 'message_identity',
                'Unverified provider usage': 'token_counts',
                'Unknown usage dimension': 'unsupported_usage_fields',
                'Unverified HTTP request ID': 'http_request_id',
                'Unsupported service tier': 'service_tier',
                'Unsupported geographic pricing': 'geographic_pricing',
                'Unsupported speed pricing': 'speed_pricing',
                'Unsupported usage dimension': 'server_tools',
                'Cache duration unknown': 'cache_duration',
                'Unsupported cache pricing': 'cache_pricing',
                'Invalid output token breakdown': 'output_token_breakdown',
                'Credential-like response metadata': 'unsafe_metadata',
            }.get(str(error), 'invalid_response_json')
    except Exception:
        pass
    finally:
        if reservation is not None and not settled:
            try:
                ledger.mark_unknown(reservation)
            except Exception:
                reason = 'budget_reconciliation_required'
        for resource in (response, connection):
            try:
                if resource is not None:
                    resource.close()
            except Exception:
                pass
    # Late completions retain their accounted cost but are not an interactive pass.
    if result is not None:
        try:
            remaining()
        except Exception:
            result['status'] = 'late_completion'
        return result
    diagnostic = {'stage': stage}
    if final_verification or operator_diagnostic:
        diagnostic['private_receipt_saved'] = private_receipt_saved
    if http_status is not None:
        diagnostic['http_status'] = http_status
    if validation_detail is not None:
        diagnostic['validation_detail'] = validation_detail
    return {**base, **diagnostic, 'status': 'failed', 'reason': reason,
            'billing': 'unknown' if reservation is not None and not settled else 'not_dispatched'}
