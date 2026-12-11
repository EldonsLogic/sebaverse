#!/usr/bin/env python3
"""Offline development checks only; never contacts a model or reads a key."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from modules.providers.grounded_eval import load_pack, build_request, evaluate_batch


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate response key')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError('Invalid JSON constant')


def _write_new(path, value):
    # Never replace founder files or an earlier evaluation result.
    with Path(path).open('x', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write('\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--cases', type=Path, default=ROOT / 'evals/providers/grounded_v1/cases.json')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--responses', type=Path, help='Saved synthetic candidate JSON keyed by case ID.')
    mode.add_argument('--prepare-prompts', type=Path, help='Write model-visible requests without hidden answer checks.')
    parser.add_argument('--report', type=Path, help='Write a new report; requires --responses.')
    args = parser.parse_args(argv)
    if args.report and not args.responses:
        parser.error('--report requires --responses')
    try:
        pack = load_pack(args.cases)
        if args.prepare_prompts:
            prompts = {case['id']: build_request(case) for case in pack['cases']}
            _write_new(args.prepare_prompts, prompts)
            report = {'status': 'prompts_prepared', 'case_count': len(prompts), 'live_calls': 0,
                      'external_dispatch_authorized': False, 'semantic_review': 'required'}
        elif args.responses:
            with args.responses.open('rb') as source:
                raw = source.read(1_048_577)
            if len(raw) > 1_048_576:
                raise ValueError('Response file exceeds bound')
            responses = json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_constant)
            report = evaluate_batch(pack, responses)
        else:
            report = evaluate_batch(pack, {})
        snapshot = {'pack': pack, 'requests': [build_request(c) for c in pack['cases']]}
        report['snapshot_sha256'] = hashlib.sha256(json.dumps(
            snapshot, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False
        ).encode()).hexdigest()
        if args.report:
            _write_new(args.report, report)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, allow_nan=False))
        return 1 if report.get('mechanical_failed', 0) else 0
    except (OSError, ValueError, TypeError, RecursionError):
        print(json.dumps({'status': 'refused', 'reason': 'invalid_input_or_output', 'live_calls': 0}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
