#!/usr/bin/env python3
"""Explicit operator connectivity check; default is inert, no key collection."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from modules.providers.api_access_check import check_access
from modules.providers.api_smoke import _default_ledger, price_review_current, run_smoke, replay_latest


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, 'Invalid command options. Use --help; never pass a key as an argument.\n')


def main(argv=None):
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--live', action='store_true', help='Make exactly one billed Anthropic request, using the approved evaluation budget.')
    group.add_argument('--status', action='store_true', help='Show the persistent operator budget without a provider call.')
    group.add_argument('--check-access', action='store_true', help='Check the API key with one Models GET; no inference or budget changes.')
    parser.add_argument('--retry-unknown-once', action='store_true', help='With --live only: preserve the initial unknown hold and reserve one additional USD0.01 attempt.')
    group.add_argument('--replay-last', action='store_true', help='Validate the latest private response offline without settlement.')
    parser.add_argument('--verify-schema-once', action='store_true', help='With --live: one authorized final attempt, keeping both prior holds and saving a private response.')
    group.add_argument('--diagnose-live', action='store_true', help='One explicitly authorized recovery request with mandatory private capture; preserve all existing holds.')
    args = parser.parse_args(argv)
    if args.verify_schema_once and (not args.live or args.retry_unknown_once):
        parser.error('Final verification requires --live and no retry option')
    if args.retry_unknown_once and not args.live:
        parser.error('Retry requires --live')
    prompted = False
    try:
        if args.replay_last:
            result = replay_latest()
        elif args.status:
            result = {'status': 'budget', **_default_ledger().snapshot()}
        elif (args.live or args.diagnose_live) and not price_review_current():
            result = {'status': 'failed', 'reason': 'price_review_required'}
        else:
            if (args.live or args.check_access or args.diagnose_live) and not os.environ.get('ANTHROPIC_API_KEY'):
                if not sys.stdin.isatty() or not sys.stderr.isatty():
                    result = {'status': 'failed', 'reason': 'interactive_key_required'}
                    print(json.dumps(result))
                    return 1
                with warnings.catch_warnings():
                    warnings.simplefilter('error', getpass.GetPassWarning)
                    key = getpass.getpass('Anthropic API key (hidden; kept only for this process): ')
                os.environ['ANTHROPIC_API_KEY'] = key
                prompted = True
            if args.diagnose_live:
                result = run_smoke(live=True, operator_diagnostic=True)
            elif args.check_access:
                result = check_access(enabled=True)
            elif args.verify_schema_once:
                result = run_smoke(live=True, final_verification=True)
            elif args.retry_unknown_once:
                result = run_smoke(live=True, retry_unknown=True)
            else:
                result = run_smoke(live=args.live)
    except (KeyboardInterrupt, EOFError):
        result = {'status': 'failed', 'reason': 'operator_cancelled'}
    except Exception:
        result = {'status': 'failed', 'reason': 'local_operator_error'}
    finally:
        if prompted:
            os.environ.pop('ANTHROPIC_API_KEY', None)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0 if result.get('status') in {'dry_run', 'budget', 'passed', 'replay_validated'} else 1


if __name__ == '__main__':
    raise SystemExit(main())
