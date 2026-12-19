#!/usr/bin/env python3
"""Explicit isolated synthetic evaluation; default is offline planning only."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from modules.providers.grounded_live import run_evaluation, replay_evaluation, preflight_evaluation


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, 'Invalid options. Use --help; never pass an API key as an argument.\n')


def main(argv=None):
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--live', action='store_true', help='Run the authorized batch once, at most eight requests.')
    mode.add_argument('--replay', action='store_true', help='Inspect private saved responses offline, without settlement.')
    parser.add_argument('--version', choices=('v1', 'v2', 'v3', 'v4', 'v5', 'v6'), help='Select the frozen request contract (default: v1).')
    args = parser.parse_args(argv)
    selection = {} if args.version is None else {'version': args.version}
    prompted = False
    try:
        if args.replay:
            report = replay_evaluation(**selection)
        elif args.live:
            report = preflight_evaluation(**selection)
            if report.get('status') == 'ready':
                if not os.environ.get('ANTHROPIC_API_KEY'):
                    if not sys.stdin.isatty() or not sys.stderr.isatty():
                        report = {'status': 'failed', 'reason': 'interactive_key_required'}
                    else:
                        with warnings.catch_warnings():
                            warnings.simplefilter('error', getpass.GetPassWarning)
                            key = getpass.getpass('Anthropic API key (hidden; this process only): ')
                        os.environ['ANTHROPIC_API_KEY'] = key
                        prompted = True
                if report.get('status') == 'ready':
                    report = run_evaluation(live=True, **selection)
        else:
            report = run_evaluation(**selection)
    except (KeyboardInterrupt, EOFError):
        report = {'status': 'failed', 'reason': 'operator_cancelled'}
    except Exception:
        report = {'status': 'failed', 'reason': 'local_operator_error'}
    finally:
        if prompted:
            os.environ.pop('ANTHROPIC_API_KEY', None)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True, allow_nan=False))
    good = report.get('status') in {'dry_run', 'completed', 'replay_completed'}
    failures = any(report.get(key, 0) for key in ('mechanical_failed', 'operational_failed', 'billing_unknown'))
    return 0 if good and not failures else 1


if __name__ == '__main__':
    raise SystemExit(main())
