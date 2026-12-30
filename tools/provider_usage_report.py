#!/usr/bin/env python3
"""Offline private aggregate of the existing operator evaluation ledger."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from modules.providers.api_smoke import _default_ledger


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, 'Invalid report options. Use --help.\n')


def _money(value):
    whole, fraction = divmod(value, 1_000_000)
    return f'${whole}.{fraction:06d}'


def _label(value):
    return '`' + value.replace('\\', '\\\\').replace('`', '\\`').replace('|', '\\|').replace('\n', ' ') + '`'


def _cache(value):
    count = str(value['tokens']) if value['receipts_recorded'] else 'unrecorded'
    details = []
    if value['receipts_missing']:
        details.append(f"{value['receipts_missing']} missing")
    if value['receipts_unverified']:
        details.append(f"{value['receipts_unverified']} unverified")
    return count + (' (' + ', '.join(details) + ')' if details else '')


def _markdown(report):
    budget = report['budget']
    states = report['states']
    lines = [
        '# Operator evaluation usage', '',
        f"Ledger initialized: {'yes' if report['initialized'] else 'no'}. Scope: one OS account on one host.", '',
        f"- Internal evaluation cap: {_money(report['limits']['cap_micro_usd'])}",
        f"- Recorded settled cost: {_money(budget['spent_micro_usd'])}",
        f"- Unreconciled reservations: {_money(budget['held_micro_usd'])}",
        f"- Held-state reservations: {_money(states['held']['reserved_micro_usd'])} ({states['held']['requests']} records)",
        f"- Explicitly unknown reservations: {_money(states['unknown']['reserved_micro_usd'])} ({states['unknown']['requests']} records)",
        f"- Remaining internal allowance: {_money(budget['remaining_micro_usd'])}",
        f"- Recorded requests: {budget['requests']}/{report['limits']['max_requests']}; remaining slots: {report['remaining_request_slots']}",
        f"- Default budget guard: {'blocked' if budget['blocked'] else 'open'}",
        '- Guard reasons: ' + (', '.join(reason.replace('_', ' ') for reason in report['default_guard_reasons']) or 'none'), '',
        '| Model | Price version | Settled receipts | Recorded USD | Input tokens | Output tokens | Cache read | Cache write |',
        '| --- | --- | ---: | ---: | ---: | ---: | --- | --- |',
    ]
    for row in report['recorded_usage']['by_model_price_version']:
        lines.append('| ' + ' | '.join([
            _label(row['model']), _label(row['price_version']), str(row['settled_requests']),
            _money(row['cost_micro_usd']), str(row['input_tokens']), str(row['output_tokens']),
            _cache(row['cache_read_tokens']), _cache(row['cache_write_tokens']),
        ]) + ' |')
    if not report['recorded_usage']['by_model_price_version']:
        lines.extend(['', 'No settled usage receipts are recorded.'])
    lines.extend([
        '', f"Usage remains unmeasured for {report['unmeasured_usage_entries']} unsettled reservations.", '',
        'Coverage: records from this evaluator only. Held state alone does not establish dispatch or billing. '
        'Provider identity is not stored. Learner budgets, provider balances and invoices have separate records. '
        'Historical costs retain their recorded price versions. Zeros from legacy and smoke receipts are unverified. Missing counts '
        'are unrecorded rather than measured zero. Request counts describe operations, not learning outcomes. '
        'Grant eligibility and current pricing are checked by the existing dispatch path.', '',
    ])
    return '\n'.join(lines)


def main(argv=None, *, ledger=None):
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--format', choices=('json', 'markdown'), default='json')
    args = parser.parse_args(argv)
    try:
        report = (ledger if ledger is not None else _default_ledger()).usage_report()
        result = _markdown(report) if args.format == 'markdown' else json.dumps(report, sort_keys=True, ensure_ascii=True, allow_nan=False)
        if len(result.encode('utf-8')) > 131072:
            raise ValueError('Report too large')
    except KeyboardInterrupt:
        print(json.dumps({'status': 'failed', 'reason': 'operator_cancelled'}))
        return 1
    except Exception:
        print(json.dumps({'status': 'failed', 'reason': 'ledger_unavailable'}))
        return 1
    print(result)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
