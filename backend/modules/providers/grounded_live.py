"""Operator-only, frozen synthetic grounded evaluation and offline replay."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import time

from .api_smoke import MODEL, PRICE_VERSION, _default_ledger, _usage, price_review_current
from .authentication import make_authenticated_factory
from .grounded_eval import build_request, evaluate_reply, load_pack
from .transport import _decode_object


_ROOT = Path(__file__).resolve().parents[3]
_DIRECTORY = _ROOT / 'evals/providers/grounded_v1'
_GRANT_SHA = 'e0fc574351dca0b87230200795770ca15e1dcc5e7cef2aa65bffb20bf108ec5a'
_MAX_RESPONSE = 65_536
_CASE_TIMEOUT = 15
_BATCH_TIMEOUT = 150


def _require(condition):
    if not condition:
        raise ValueError('Evaluation validation failed')


def _json(value, *, sorted_keys=False):
    return json.dumps(value, ensure_ascii=False, sort_keys=sorted_keys,
                      separators=(',', ':'), allow_nan=False).encode()


def _digest(data):
    return sha256(data).hexdigest()


def _file(path, limit=262_144):
    with Path(path).open('rb') as handle:
        data = handle.read(limit + 1)
    _require(len(data) <= limit)
    return data


def _prepare(pack_path, grant_path):
    grant_data = _file(_DIRECTORY / 'external-evaluation-grant.json' if grant_path is None else grant_path)
    _require(_digest(grant_data) == _GRANT_SHA)
    grant = _decode_object(grant_data)
    manifest_data = _file(_DIRECTORY / 'manifest.json')
    _require(_digest(manifest_data) == grant['manifest_sha256'])
    manifest = _decode_object(manifest_data)
    for path, digest in manifest['files'].items():
        _require(_digest(_file(_ROOT / path)) == digest)

    pack_path = _DIRECTORY / 'cases.json' if pack_path is None else pack_path
    _require(_digest(_file(pack_path)) == manifest['files']['evals/providers/grounded_v1/cases.json'])
    pack = load_pack(pack_path)
    requests = [build_request(case) for case in pack['cases']]
    snapshot = _json({'pack': pack, 'requests': requests}, sorted_keys=True)
    _require(_digest(snapshot) == grant['snapshot_sha256'])
    _require(grant['provider'] == 'anthropic' and grant['model'] == MODEL
             and grant['price_version'] == PRICE_VERSION
             and len(requests) == grant['max_calls'] == 8)
    bodies = []
    for request in requests:
        _require(request['max_output_tokens'] == grant['max_output_tokens'])
        body = _json({
            'model': MODEL, 'max_tokens': grant['max_output_tokens'], 'system': request['system'],
            'messages': [{'role': 'user', 'content': _json({
                'context': request['context'], 'learner_prompt': request['learner_prompt'],
            }).decode()}],
        })
        # Conservative planning estimate, not measured tokenization or a vendor guarantee.
        input_estimate = len(body) + grant['input_overhead_margin_tokens']
        cost_estimate = input_estimate + 5 * grant['max_output_tokens']
        _require(len(body) <= grant['max_request_bytes']
                 and cost_estimate <= grant['per_request_hold_micro_usd'])
        bodies.append(body)
    return grant, pack['cases'], bodies


def _report(status, rows=(), *, scope=None, **extra):
    passed = sum(row['status'] == 'mechanical_pass' for row in rows)
    failed = sum(row['status'] == 'mechanical_fail' for row in rows)
    operational_failed = sum(row['status'] == 'operational_failed' for row in rows)
    unknown = sum(row['status'] == 'billing_unknown' for row in rows)
    attempted = passed + failed + operational_failed + unknown
    unavailable_amount = None if attempted else 0
    return {
        'status': status, 'cases': list(rows), 'semantic_review': 'required',
        'provider': 'anthropic', 'requested_model': MODEL, 'price_version': PRICE_VERSION,
        'evaluation_grant_sha256': _GRANT_SHA,
        'total': len(rows), 'attempted': attempted,
        'mechanical_passed': passed, 'mechanical_failed': failed,
        'not_run': len(rows) - attempted, 'billing_unknown': unknown,
        'operational_failed': operational_failed,
        'cost_micro_usd': scope['spent_micro_usd'] if scope is not None else unavailable_amount,
        'held_micro_usd': scope['held_micro_usd'] if scope is not None else unavailable_amount,
        'scope': scope, **extra,
    }


def _scope_summary(ledger, scope):
    try:
        snapshot = ledger.scope_snapshot(scope)
        return {key: snapshot[key] for key in (
            'attempts', 'spent_micro_usd', 'held_micro_usd', 'remaining_micro_usd', 'blocked',
        )}
    except Exception:
        return None


def _read_response(response, connection, remaining):
    kind = response.getheader('Content-Type', '')
    _require(type(kind) is str and kind.split(';', 1)[0].strip().lower() == 'application/json')
    headers = response.getheaders()
    lengths = [v for k, v in headers if k.lower() == 'content-length']
    transfers = [v for k, v in headers if k.lower() == 'transfer-encoding']
    declared = response.getheader('Content-Length')
    _require(len(lengths) <= 1 and len(transfers) <= 1 and not (declared is not None and transfers))
    _require(not transfers or transfers[0].strip().lower() == 'chunked')
    expected = None
    if declared is not None:
        _require(type(declared) is str and re.fullmatch(r'[0-9]{1,6}', declared))
        expected = int(declared)
        _require(expected <= _MAX_RESPONSE)
    data = bytearray()
    read = getattr(response, 'read1', None) or response.read
    while True:
        connection.timeout = remaining()
        if connection.sock is not None:
            connection.sock.settimeout(remaining())
        part = read(min(4096, _MAX_RESPONSE - len(data) + 1))
        remaining()
        _require(type(part) is bytes and len(data) + len(part) <= _MAX_RESPONSE)
        if not part:
            break
        data.extend(part)
    _require(expected is None or len(data) == expected)
    return _decode_object(bytes(data))


def _receipt_binding(grant, reservation, case, body):
    return {
        'version': 2, 'reservation': reservation, 'grant_id': grant['grant_id'],
        'snapshot_sha256': grant['snapshot_sha256'], 'case_id': case['id'],
        'request_sha256': _digest(body),
    }


def _capture(ledger, binding, payload, request_id, secret):
    record = {**binding, 'response': payload, 'request_id': request_id}
    stack = [record]
    nodes = 0
    while stack:
        item = stack.pop()
        nodes += 1
        _require(nodes <= 10_000)
        if type(item) is str:
            _require(secret not in item)
        elif type(item) is dict:
            stack.extend(item.keys())
            stack.extend(item.values())
        elif type(item) is list:
            stack.extend(item)
    ledger.save_private_response(binding['reservation'], _json(record))


def _scored(case, payload, usage, cost, body, grant):
    candidate = None
    content = payload.get('content')
    actual_input = usage['input_tokens'] + usage['cache_read_tokens'] + usage['cache_write_tokens']
    over_tokens = (actual_input > len(body) + grant['input_overhead_margin_tokens']
                   or usage['output_tokens'] > grant['max_output_tokens'])
    if (payload.get('stop_reason') == 'end_turn' and not over_tokens
            and type(content) is list and content and all(
                type(block) is dict and {'type', 'text'} <= block.keys() <= {'type', 'text', 'citations'}
                and block['type'] == 'text' and type(block['text']) is str
                and block.get('citations') in (None, []) for block in content
            )):
        try:
            candidate = _decode_object(''.join(block['text'] for block in content).encode())
        except (ValueError, RecursionError):
            pass
    row = {
        'case_id': case['id'], **_evaluate_candidate(case, candidate), 'cost_micro_usd': cost,
        'model': usage['model'], 'price_version': usage['price_version'],
        **{key: usage[key] for key in (
            'input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_write_tokens',
        )},
    }
    if over_tokens:
        row['reason'] = 'token_bound_exceeded'
    return row


def _evaluate_candidate(case, candidate):
    try:
        return evaluate_reply(case, candidate)
    except (TypeError, ValueError, RecursionError):
        return evaluate_reply(case, None)


def _tick(clock):
    stamp = clock()
    _require(type(stamp) in (int, float) and math.isfinite(stamp))
    return stamp


def _call_case(case, body, grant, ledger, factory, secret, clock, index, batch_deadline):
    connection = response = reservation = None
    settled = False
    reason = 'budget_unavailable'
    row = {'case_id': case['id'], 'status': 'not_run', 'semantic_review': 'required'}
    try:
        start = _tick(clock)
        deadline = min(start + _CASE_TIMEOUT, batch_deadline)

        def remaining():
            left = deadline - _tick(clock)
            if left <= 0:
                raise TimeoutError('Evaluation deadline')
            return left

        remaining()
        reservation = ledger.reserve_scoped(
            grant['per_request_hold_micro_usd'], grant['grant_id'], expected_index=index,
        )
        reason = 'transport_unverified'
        connection = factory('api.anthropic.com', remaining())
        remaining()
        connection.request('POST', '/v1/messages', body=body)
        connection.timeout = remaining()
        if connection.sock is not None:
            connection.sock.settimeout(remaining())
        response = connection.getresponse()
        remaining()
        _require(type(response.status) is int and response.status == 200)
        payload = _read_response(response, connection, remaining)
        request_id = response.getheader('request-id')
        reason = 'private_receipt_unverified'
        _capture(ledger, _receipt_binding(grant, reservation, case, body), payload, request_id, secret)
        reason = 'usage_unverified'
        usage, cost = _usage(payload, request_id)
        reason = 'settlement_unverified'
        ledger.settle(reservation, cost, usage)
        settled = True
        row = _scored(case, payload, usage, cost, body, grant)
        reason = 'reservation_overage' if cost > grant['per_request_hold_micro_usd'] else row.get('reason')
    except KeyboardInterrupt:
        reason = 'interrupted'
    except Exception:
        pass
    finally:
        if reservation is not None and not settled:
            try:
                ledger.mark_unknown(reservation)
            except (Exception, KeyboardInterrupt):
                reason = 'budget_reconciliation_required'
        for resource in (response, connection):
            if resource is not None:
                try:
                    resource.close()
                except KeyboardInterrupt:
                    reason = 'interrupted'
                except Exception:
                    pass
    if settled:
        try:
            finished = _tick(clock)
            row['latency_ms'] = round(max(0, finished - start) * 1000)
            if finished >= deadline:
                reason = 'case_deadline'
        except (Exception, KeyboardInterrupt):
            reason = 'clock_unavailable'
        if reason in ('case_deadline', 'clock_unavailable', 'interrupted', 'settlement_unverified'):
            row.update(status='operational_failed', mechanical_checks_passed=None)
        if reason is not None:
            row['reason'] = reason
        return row, reason
    if reservation is not None:
        row['status'] = 'billing_unknown'
    row['reason'] = reason
    return row, reason


def _expiry(grant, now):
    expires = datetime.fromisoformat(grant['expires_utc'].replace('Z', '+00:00'))
    return expires if price_review_current(now) and now < expires else None


def preflight_evaluation(*, now=None):
    """Validate the frozen grant and price window without credential or budget access."""
    try:
        grant, _, _ = _prepare(None, None)
    except Exception:
        return {'status': 'failed', 'reason': 'grant_unverified'}
    now = datetime.now(timezone.utc) if now is None else now
    if _expiry(grant, now) is None:
        return {'status': 'failed', 'reason': 'grant_expired_or_price_unreviewed'}
    return {'status': 'ready'}


def run_evaluation(*, live=False, pack_path=None, grant_path=None, key_reader=None,
                   connection_factory=None, ledger=None, clock=time.monotonic, now=None):
    """Plan a frozen evaluation, or explicitly dispatch its single authorized batch."""
    try:
        grant, cases, bodies = _prepare(pack_path, grant_path)
    except Exception:
        return _report('failed', reason='grant_unverified')
    rows = [{'case_id': case['id'], 'status': 'not_run', 'semantic_review': 'required'} for case in cases]
    if live is not True:
        return _report('dry_run', rows)
    now = datetime.now(timezone.utc) if now is None else now
    expiry = _expiry(grant, now)
    if expiry is None:
        return _report('failed', rows, reason='grant_expired_or_price_unreviewed')
    try:
        started = _tick(clock)
        batch_deadline = min(started + _BATCH_TIMEOUT, started + (expiry - now).total_seconds())
    except (Exception, KeyboardInterrupt):
        return _report('failed', rows, reason='clock_unavailable')
    try:
        key = os.environ.get('ANTHROPIC_API_KEY') if key_reader is None else key_reader()
        options = {}
        if connection_factory is not None:
            def connect(host, *, timeout, context):
                return connection_factory(host, timeout)
            options['connection_type'] = connect
        factory = make_authenticated_factory(
            'anthropic', MODEL, enabled=True, environ={'ANTHROPIC_API_KEY': key}, **options,
        )
    except (Exception, KeyboardInterrupt):
        return _report('failed', rows, reason='credential_unavailable')
    try:
        ledger = _default_ledger() if ledger is None else ledger
        scope = grant['grant_id']
        ledger.open_scope(scope, max_attempts=grant['max_calls'],
                          max_cost_micro_usd=grant['max_cost_micro_usd'], allow_prior_unknown=True)
        _require(ledger.scope_snapshot(scope)['attempts'] == 0)
    except (Exception, KeyboardInterrupt):
        return _report('failed', rows, reason='budget_unavailable')

    def result(status, **extra):
        return _report(status, rows, scope=_scope_summary(ledger, scope), **extra)

    for index, (case, body) in enumerate(zip(cases, bodies, strict=True)):
        try:
            elapsed = _tick(clock) - started
            if elapsed < 0 or elapsed >= _BATCH_TIMEOUT:
                return result('stopped', reason='batch_deadline')
            if now + timedelta(seconds=elapsed) >= expiry:
                return result('stopped', reason='grant_expired_or_price_unreviewed')
        except (Exception, KeyboardInterrupt):
            return result('stopped', reason='batch_deadline')
        row, reason = _call_case(
            case, body, grant, ledger, factory, key, clock, index, batch_deadline,
        )
        rows[index] = row
        if reason is not None:
            return result('stopped', reason=reason)
    return result('completed')


def replay_evaluation(*, pack_path=None, grant_path=None, ledger=None):
    """Verify recorded results offline with no dispatch or settlement."""
    try:
        grant, cases, bodies = _prepare(pack_path, grant_path)
        ledger = _default_ledger() if ledger is None else ledger
        entries = ledger.scope_entries(grant['grant_id'])
        _require(len(entries) <= len(cases))
    except (Exception, KeyboardInterrupt):
        return _report('failed', reason='replay_unavailable', ledger_changed=False, content_only=True)

    rows = []
    for index, (case, body) in enumerate(zip(cases, bodies, strict=True)):
        row = {'case_id': case['id'], 'status': 'not_run', 'semantic_review': 'required'}
        if index < len(entries):
            entry = entries[index]
            try:
                binding = _receipt_binding(grant, entry['id'], case, body)
                record = _decode_object(ledger.load_private_response(entry['id']))
                _require(type(record.get('version')) is int and record.keys() == binding.keys() | {
                    'response', 'request_id',
                } and all(record[key] == value for key, value in binding.items()))
                _require(type(record['response']) is dict)
                usage, cost = _usage(record['response'], record['request_id'])
                if entry['status'] == 'settled':
                    _require(entry['usage'] == usage and entry['cost'] == cost)
                row = _scored(case, record['response'], usage, cost, body, grant)
            except Exception:
                row.update(status='operational_failed', reason='private_receipt_unverified',
                           mechanical_checks_passed=None)
            if entry['status'] == 'settled':
                row['billing'] = 'settled'
            else:
                row['replayed_content_checks'] = {
                    'status': row['status'],
                    'mechanical_checks_passed': row.get('mechanical_checks_passed'),
                    'checks': row.pop('checks', None),
                }
                row.update(status='billing_unknown', billing='unknown', mechanical_checks_passed=None)
        rows.append(row)
    return _report('replay_completed', rows, ledger_changed=False, content_only=True,
                   scope=_scope_summary(ledger, grant['grant_id']))
