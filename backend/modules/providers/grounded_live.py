"""Operator-only, frozen synthetic grounded evaluation and offline replay."""

from datetime import datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import time

from .api_smoke import MODEL, PRICE_UNTIL, PRICE_VERSION, _default_ledger, _usage, price_review_current
from .authentication import make_authenticated_factory
from .grounded_eval import build_request, evaluate_reply, load_pack
from .grounded_prompt_v2 import prepare_preview
from .transport import _decode_object


_ROOT = Path(__file__).resolve().parents[3]
_GRANT_SHA = 'e0fc574351dca0b87230200795770ca15e1dcc5e7cef2aa65bffb20bf108ec5a'
_V2_GRANT_SHA = 'b327ad6b7a1a369296164a886f25217e2bc49a35889bdc5b1f738ec173b50dd9'
_V6_GRANT_SHA = '05581127b28cba0604bc6a853eed7deaf131dad5234ffe98101394fe8870b5d0'
_V5_GRANT_SHA = 'bb04d66fbd99cc86cff5d30ec743868abd521119bb9fdbe5ba1f33b228e43e6f'
_V4_GRANT_SHA = '76d8e52be746eaedbd57919f95eeca0aef0d98e061d44cabdb15c583a4e8e9cf'
_V3_GRANT_SHA = '8396d0f7ebb75996b28be46590da1fffb9d1bdc2b1a90a0904eb0f0a54e5a994'
_CASE_FILE = 'evals/providers/grounded_v1/cases.json'
_MAX_RESPONSE = 65_536
_CASE_TIMEOUT = 15
_BATCH_TIMEOUT = 150
_SOCKET_TIMEOUT = 30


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


def _model(version):
    if version == 'v6':
        return 'claude-sonnet-5-5'
    return 'claude-haiku-5-5' if version in {'v4', 'v5'} else MODEL


def _price_version(version):
    if version == 'v6':
        from .sonnet55_usage import PRICE_VERSION as candidate_price
        return candidate_price
    if version in {'v4', 'v5'}:
        from .haiku55_usage import PRICE_VERSION as candidate_price
        return candidate_price
    return PRICE_VERSION


def _native_receipt(payload, request_id, grant):
    if grant['model'] == 'claude-sonnet-5-5':
        from .sonnet55_usage import _usage as price
    elif grant['model'] == 'claude-haiku-5-5':
        from .haiku55_usage import _usage as price
    else:
        price = _usage
    usage, cost = price(payload, request_id)
    # Frozen pricing adapters default omitted cache fields to zero for arithmetic.
    # Keep only provider-reported counts in the receipt and the case report.
    if 'cache_read_input_tokens' not in payload['usage']:
        usage.pop('cache_read_tokens', None)
    if 'cache_creation_input_tokens' not in payload['usage']:
        usage.pop('cache_write_tokens', None)
    return usage, cost


def _grant_sha(version):
    if type(version) is not str:
        return None
    return {'v1': _GRANT_SHA, 'v2': _V2_GRANT_SHA, 'v3': _V3_GRANT_SHA,
            'v4': _V4_GRANT_SHA, 'v5': _V5_GRANT_SHA, 'v6': _V6_GRANT_SHA}.get(version)


def _prepare(pack_path, grant_path, *, version='v1'):
    expected_sha = _grant_sha(version)
    _require(expected_sha is not None)
    directory = _ROOT / 'evals/providers' / f'grounded_{version}'
    grant_data = _file(directory / 'external-evaluation-grant.json' if grant_path is None else grant_path)
    _require(_digest(grant_data) == expected_sha)
    grant = _decode_object(grant_data)
    _require(type(grant['version']) is int and grant['version'] == int(version[1:]))
    manifest_name = 'manifest.json' if version == 'v1' else 'execution-manifest.json'
    manifest_data = _file(directory / manifest_name)
    _require(_digest(manifest_data) == grant['manifest_sha256'])
    manifest = _decode_object(manifest_data)
    for path, digest in manifest['files'].items():
        _require(_digest(_file(_ROOT / path)) == digest)

    case_file = ('evals/providers/policy_candidate_diagnostic/cases.json' if version in {'v5', 'v6'}
                 else 'evals/providers/grounded_v3/cases.json' if version in {'v3', 'v4'} else _CASE_FILE)
    pack_path = _ROOT / case_file if pack_path is None else pack_path
    _require(_digest(_file(pack_path)) == manifest['files'][case_file])
    pack = load_pack(pack_path)
    if version == 'v1':
        bodies = _v1_bodies(pack, grant)
    else:
        _require(grant['case_timeout_seconds'] == 45 and grant['batch_timeout_seconds'] == 360
                 and grant['max_output_tokens'] == 384)
        if version == 'v6':
            from .grounded_sonnet55 import prepare_preview as prepare_v6_preview
            preview = prepare_v6_preview(pack_path)
        elif version == 'v5':
            from .grounded_policy_candidate import prepare_preview as prepare_v5_preview
            preview = prepare_v5_preview(pack_path)
        elif version == 'v4':
            from .grounded_haiku55 import prepare_preview as prepare_v4_preview
            preview = prepare_v4_preview(pack_path)
        elif version == 'v3':
            from .grounded_prompt_v3 import prepare_preview as prepare_v3_preview

            preview = prepare_v3_preview(pack_path)
        else:
            preview = prepare_preview(pack_path)
        snapshot = _json({'pack': pack, 'requests': preview['requests']}, sorted_keys=True)
        _require(_digest(snapshot) == preview['snapshot_sha256'] == grant['snapshot_sha256'])
        native = [preview['requests'][case['id']] for case in pack['cases']]
        _require(all(request['model'] == grant['model'] and request['max_tokens'] == grant['max_output_tokens']
                     for request in native))
        bodies = [_json(request, sorted_keys=True) for request in native]
        _require({
            case['id']: _digest(body) for case, body in zip(pack['cases'], bodies, strict=True)
        } == grant['request_sha256'])
    _require(grant['provider'] == 'anthropic' and grant['model'] == _model(version)
             and grant['price_version'] == _price_version(version) and len(bodies) == grant['max_calls'] == 8)
    for body in bodies:
        # Conservative planning estimate, not measured tokenization or a vendor guarantee.
        input_estimate = len(body) + grant['input_overhead_margin_tokens']
        cost_estimate = (2 * input_estimate + 10 * grant['max_output_tokens'] if version == 'v6'
                         else input_estimate + 5 * grant['max_output_tokens'])
        _require(len(body) <= grant['max_request_bytes']
                 and cost_estimate <= grant['per_request_hold_micro_usd'])
    return grant, pack['cases'], bodies


def _v1_bodies(pack, grant):
    requests = [build_request(case) for case in pack['cases']]
    snapshot = _json({'pack': pack, 'requests': requests}, sorted_keys=True)
    _require(_digest(snapshot) == grant['snapshot_sha256'])
    bodies = []
    for request in requests:
        _require(request['max_output_tokens'] == grant['max_output_tokens'])
        body = _json({
            'model': MODEL, 'max_tokens': grant['max_output_tokens'], 'system': request['system'],
            'messages': [{'role': 'user', 'content': _json({
                'context': request['context'], 'learner_prompt': request['learner_prompt'],
            }).decode()}],
        })
        bodies.append(body)
    return bodies


def _report(status, rows=(), *, scope=None, version='v1', **extra):
    passed = sum(row['status'] == 'mechanical_pass' for row in rows)
    failed = sum(row['status'] == 'mechanical_fail' for row in rows)
    operational_failed = sum(row['status'] == 'operational_failed' for row in rows)
    unknown = sum(row['status'] == 'billing_unknown' for row in rows)
    attempted = passed + failed + operational_failed + unknown
    unavailable_amount = None if attempted else 0
    return {
        'status': status, 'cases': list(rows), 'semantic_review': 'required',
        'provider': 'anthropic', 'requested_model': _model(version), 'price_version': _price_version(version),
        'evaluation_grant_sha256': _grant_sha(version),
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
        connection.timeout = min(_SOCKET_TIMEOUT, remaining())
        if connection.sock is not None:
            connection.sock.settimeout(min(_SOCKET_TIMEOUT, remaining()))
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
    actual_input = usage['input_tokens'] + usage.get('cache_read_tokens', 0) + usage.get('cache_write_tokens', 0)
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
        **{key: usage.get(key) for key in (
            'input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_write_tokens',
        )},
    }
    if grant['model'] in {'claude-haiku-5-5', 'claude-sonnet-5-5'}:
        details = payload.get('usage', {}).get('output_tokens_details') or {}
        thinking = details.get('thinking_tokens', 0) > 0 or (
            type(content) is list and any(type(b) is dict and b.get('type') in
                                         ('thinking', 'redacted_thinking') for b in content))
        if thinking:
            row.update(status='operational_failed', mechanical_checks_passed=None,
                       reason='unexpected_thinking')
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


def _call_case(case, body, grant, ledger, factory, secret, clock, index, batch_deadline, case_timeout):
    connection = response = reservation = None
    settled = False
    reason = 'budget_unavailable'
    row = {'case_id': case['id'], 'status': 'not_run', 'semantic_review': 'required'}
    try:
        start = _tick(clock)
        deadline = min(start + case_timeout, batch_deadline)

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
        connection = factory('api.anthropic.com', min(_SOCKET_TIMEOUT, remaining()))
        remaining()
        connection.request('POST', '/v1/messages', body=body)
        connection.timeout = min(_SOCKET_TIMEOUT, remaining())
        if connection.sock is not None:
            connection.sock.settimeout(min(_SOCKET_TIMEOUT, remaining()))
        response = connection.getresponse()
        remaining()
        _require(type(response.status) is int and 100 <= response.status <= 599)
        if response.status != 200:
            reason = 'provider_http_error'
            row['http_status'] = response.status
            raise ValueError('Provider returned an unsuccessful status')
        payload = _read_response(response, connection, remaining)
        request_id = response.getheader('request-id')
        reason = 'private_receipt_unverified'
        _capture(ledger, _receipt_binding(grant, reservation, case, body), payload, request_id, secret)
        reason = 'usage_unverified'
        usage, cost = _native_receipt(payload, request_id, grant)
        reason = 'settlement_unverified'
        ledger.settle(reservation, cost, usage, cache_presence_preserved=True)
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


def _expiry(grant, now, version='v1'):
    if version == 'v6':
        from .sonnet55_usage import PRICE_UNTIL as until, price_review_current as current
    elif version in {'v4', 'v5'}:
        from .haiku55_usage import PRICE_UNTIL as until, price_review_current as current
    else:
        until, current = PRICE_UNTIL, price_review_current
    expires = min(datetime.fromisoformat(grant['expires_utc'].replace('Z', '+00:00')), until)
    return expires if current(now) and now < expires else None


def preflight_evaluation(*, now=None, version='v1'):
    """Validate the frozen grant and price window without credential or budget access."""
    try:
        grant, _, _ = _prepare(None, None, version=version)
    except Exception:
        return {'status': 'failed', 'reason': 'grant_unverified'}
    now = datetime.now(timezone.utc) if now is None else now
    if _expiry(grant, now, version) is None:
        return {'status': 'failed', 'reason': 'grant_expired_or_price_unreviewed'}
    return {'status': 'ready'}


def run_evaluation(*, live=False, version='v1', pack_path=None, grant_path=None, key_reader=None,
                   connection_factory=None, ledger=None, clock=time.monotonic, now=None):
    """Plan a frozen evaluation, or explicitly dispatch its single authorized batch."""
    report = partial(_report, version=version)
    try:
        grant, cases, bodies = _prepare(pack_path, grant_path, version=version)
    except Exception:
        return report('failed', reason='grant_unverified')
    rows = [{'case_id': case['id'], 'status': 'not_run', 'semantic_review': 'required'} for case in cases]
    if live is not True:
        return report('dry_run', rows)
    now = datetime.now(timezone.utc) if now is None else now
    expiry = _expiry(grant, now, version)
    if expiry is None:
        return report('failed', rows, reason='grant_expired_or_price_unreviewed')
    case_timeout = _CASE_TIMEOUT if version == 'v1' else grant['case_timeout_seconds']
    batch_timeout = _BATCH_TIMEOUT if version == 'v1' else grant['batch_timeout_seconds']
    try:
        started = _tick(clock)
        batch_deadline = min(started + batch_timeout, started + (expiry - now).total_seconds())
    except (Exception, KeyboardInterrupt):
        return report('failed', rows, reason='clock_unavailable')
    try:
        key = os.environ.get('ANTHROPIC_API_KEY') if key_reader is None else key_reader()
        options = {}
        if connection_factory is not None:
            def connect(host, *, timeout, context):
                return connection_factory(host, timeout)
            options['connection_type'] = connect
        factory_builder = make_authenticated_factory
        if version == 'v6':
            from .sonnet55_authentication import make_authenticated_factory as factory_builder
        factory = factory_builder(
            'anthropic', grant['model'], enabled=True, environ={'ANTHROPIC_API_KEY': key}, **options,
        )
    except (Exception, KeyboardInterrupt):
        return report('failed', rows, reason='credential_unavailable')
    try:
        ledger = _default_ledger() if ledger is None else ledger
        scope = grant['grant_id']
        ledger.open_scope(scope, max_attempts=grant['max_calls'],
                          max_cost_micro_usd=grant['max_cost_micro_usd'], allow_prior_unknown=True)
        _require(ledger.scope_snapshot(scope)['attempts'] == 0)
    except (Exception, KeyboardInterrupt):
        return report('failed', rows, reason='budget_unavailable')

    def result(status, **extra):
        return report(status, rows, scope=_scope_summary(ledger, scope), **extra)

    for index, (case, body) in enumerate(zip(cases, bodies, strict=True)):
        try:
            elapsed = _tick(clock) - started
            if elapsed < 0 or elapsed >= batch_timeout:
                return result('stopped', reason='batch_deadline')
            if now + timedelta(seconds=elapsed) >= expiry:
                return result('stopped', reason='grant_expired_or_price_unreviewed')
        except (Exception, KeyboardInterrupt):
            return result('stopped', reason='batch_deadline')
        row, reason = _call_case(
            case, body, grant, ledger, factory, key, clock, index, batch_deadline, case_timeout,
        )
        rows[index] = row
        if reason is not None:
            return result('stopped', reason=reason)
    return result('completed')


def replay_evaluation(*, version='v1', pack_path=None, grant_path=None, ledger=None):
    """Verify recorded results offline with no dispatch or settlement."""
    try:
        grant, cases, bodies = _prepare(pack_path, grant_path, version=version)
        ledger = _default_ledger() if ledger is None else ledger
        entries = ledger.scope_entries(grant['grant_id'])
        _require(len(entries) <= len(cases))
    except (Exception, KeyboardInterrupt):
        return _report('failed', version=version, reason='replay_unavailable',
                       ledger_changed=False, content_only=True)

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
                usage, cost = _native_receipt(record['response'], record['request_id'], grant)
                if entry['status'] == 'settled':
                    expected = usage
                    if 'cache_presence_preserved' not in entry:
                        # Older native receipts always stored both counts, defaulting omissions to zero.
                        expected = {'cache_read_tokens': 0, 'cache_write_tokens': 0, **usage}
                    _require(entry['usage'] == expected and entry['cost'] == cost)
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
    return _report('replay_completed', rows, version=version, ledger_changed=False, content_only=True,
                   scope=_scope_summary(ledger, grant['grant_id']))
