"""Actual PostgreSQL check, opt-in only after the phase owner's native pre-use gate."""
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest


def test_postgres_integration_migrations_sessions_and_readiness(postgres_integration_environment):
    """Use the explicitly authorized local synthetic DB, never an ambient endpoint."""
    root = Path(__file__).resolve().parents[2]
    env = postgres_integration_environment
    migrated = subprocess.run(
        [sys.executable, "backend/manage.py", "migrate", "--noinput"],
        cwd=root, env=env, capture_output=True, text=True, timeout=60,
    )
    if migrated.returncode:
        pytest.fail(f"Synthetic PostgreSQL migration failed with exit {migrated.returncode}; connection details withheld.")
    probe = '''
import json, os, sys
sys.path.insert(0, "backend")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()
import psycopg
assert psycopg.pq.__impl__ == "python", "Expected the reviewed system-libpq Python binding, not bundled wheel libraries."
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.contrib.sessions.backends.db import SessionStore
from django.test import Client
with connection.cursor() as cursor:
    cursor.execute("SHOW server_version_num")
    version = int(cursor.fetchone()[0])
    cursor.execute("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
    assert cursor.fetchone() == (False,), "Synthetic connection unexpectedly negotiated TLS."
    cursor.execute("SELECT gss_authenticated, encrypted FROM pg_stat_gssapi WHERE pid = pg_backend_pid()")
    assert cursor.fetchone() == (False, False), "Synthetic connection unexpectedly used GSS."
assert connection.settings_dict["OPTIONS"]["require_auth"] == "scram-sha-256"
assert connection.settings_dict["OPTIONS"]["gssencmode"] == "disable"
assert 170000 <= version < 180000, "Expected the selected PostgreSQL17 family."
executor = MigrationExecutor(connection)
assert not executor.migration_plan(executor.loader.graph.leaf_nodes()), "Unapplied migrations remain."
session = SessionStore()
try:
    session["synthetic_skeleton_probe"] = True
    session.save()
    assert SessionStore(session_key=session.session_key).get("synthetic_skeleton_probe") is True
finally:
    if session.session_key:
        session.delete()
response = Client(HTTP_HOST="localhost").get("/api/v1/ready/")
assert response.status_code == 200 and response.json() == {"status": "ready"}
connection.close()
print(json.dumps({"migrations": "applied", "postgres_family": 17, "psycopg_impl": "python", "session_round_trip": "pass", "readiness": "ready"}))
'''
    verified = subprocess.run(
        [sys.executable, "-c", probe], cwd=root, env=env,
        capture_output=True, text=True, timeout=30,
    )
    if verified.returncode:
        pytest.fail(f"Synthetic PostgreSQL readiness/session probe failed with exit {verified.returncode}; connection details withheld.")
    access_probe = subprocess.run(
        [sys.executable, "backend/tests/authorization/postgres_probe.py"], cwd=root, env=env,
        capture_output=True, text=True, timeout=60,
    )
    if access_probe.returncode:
        pytest.fail(f"Synthetic PostgreSQL authorization probe failed with exit {access_probe.returncode}; connection details withheld.")
    assert json.loads(access_probe.stdout) == {"negative_scope_cases": 120, "positive_cases": 24,
                                              "revocation_cases": 8, "constraint_cases": 3, "actor_specific_negative_cases": 8}
    resilience = subprocess.run(
        [sys.executable, "backend/tests/resilience/postgres_probe.py"], cwd=root, env=env,
        capture_output=True, text=True, timeout=90,
    )
    if resilience.returncode:
        pytest.fail(f"Synthetic PostgreSQL resilience probe failed with exit {resilience.returncode}; connection details withheld.")
    resilience_result = json.loads(resilience.stdout)
    assert resilience_result['count'] == 14 and resilience_result['provider_calls'] == 'mock-only'
    assert resilience_result['transactions_over_dispatch'] is False
    ingestion = subprocess.run(
        [sys.executable, "backend/tests/ingestion/postgres_probe.py"], cwd=root, env=env,
        capture_output=True, text=True, timeout=60,
    )
    if ingestion.returncode:
        allowed_stages = {'scan-invocation-spend-1-restart', 'scan-invocation-spend-5-unique-dispatch', 'scan-invocation-spend-2-race', 'scan-invocation-spend-2b-holding', 'scan-invocation-spend-3-gate-refusal', 'scan-invocation-spend-3b-redispatch', 'scan-invocation-spend-4-ambiguous-commit', 'scan-invocation-spend-6-reverse-guard', 'scan-invocation-spend-7-constraints', 'migration-roundtrip', 'read-fences', 'write-recovery', 'partial-output',
                          'final-sql-rollback', 'reservation-sql-rollback', 'withdraw-during-write',
                          'outer-atomic', 'reverse-guard', 'competing-reservations', 'legacy-canonical',
                          'injection', 'consent-cleanup', 'cleanup-interrupted', 'cleanup-takeover',
                          'protected-source-writer', 'cleanup-command', 'protected-cleanup-command',
                          'durable-claims-lifecycle', 'durable-claims-failures', 'durable-claims-binding',
                          'durable-claims-constraints', 'durable-claims-rollback', 'authority-bridge', 'broker-transitions', 'registration-fence',
                          'scan-invocation-spend'}
        stages = [line.removeprefix('ingestion_probe_case:') for line in ingestion.stderr.splitlines()
                  if line.startswith('ingestion_probe_case:')
                  and line.removeprefix('ingestion_probe_case:') in allowed_stages]
        stage = stages[-1] if stages else 'unknown'
        pytest.fail(f"Synthetic PostgreSQL ingestion broker probe failed with exit {ingestion.returncode}; stage {stage}; connection details withheld.")
    ingestion_result = json.loads(ingestion.stdout)
    assert ingestion_result['count'] == 98 and ingestion_result['injection_fixtures'] == 30
    assert {
        'bridge-registration-consent-withdraw-both-orders-no-stale-registration',
        'bridge-registration-upload-withdraw-both-orders-no-stale-registration',
        'bridge-registration-unrelated-consent-fence-requires-fresh-original-deadline-snapshot',
        'broker-wrapped-positive-reentry-and-all-io-outside-gate',
        'broker-start-withdraw-order-and-duplicate-conflict',
        'broker-scanner-parser-gate-only-invalidation-denies-live-db-publication',
        'broker-reserve-first-withdraw-held-writer-retains-charge',
        'broker-finalize-withdraw-both-orders-no-stale-publication',
        'broker-reservation-sql-rollback-no-put-or-output-charge',
        'broker-finalize-sql-rollback-retains-obligation-single-cleanup-refund',
        'broker-terminal-failure-retry-old-claim-fenced-unrelated-preserved',
        'bridge-withdraw-commit-first-denies-capture-and-regrant',
        'bridge-shortcapture-first-delays-withdraw-records-teardown',
        'bridge-compute-outside-gate-withdraw-denies-parser',
        'bridge-withdraw-denial-rollback-fences-all-dispatches',
        'bridge-refuses-outer-atomic-and-manual-transactions',
        'bridge-live-durable-owner-snapshot-claim-negatives',
        'bridge-upload-withdraw-selective-object-fence',
        'bridge-upload-withdraw-shortcapture-first-purges-outside-gate',
        'bridge-upload-withdraw-during-compute-denies-parser',
        'bridge-upload-withdraw-denial-rollback-and-tx-guards',
        'bridge-cleanup-capture-first-delays-preparation',
        'bridge-cleanup-preparation-first-denies-capture',
        'bridge-cleanup-purge-outside-gate-replay-preserves-regrant',
        'bridge-cleanup-sql-rollback-preserves-files-and-quota',
        'bridge-cleanup-lease-loss-before-preparation-preserves-state',
        'bridge-witness-pin-cutoff-rejects-overlong-deadline',
        'bridge-witness-pin-expiry-and-replacement-denied',
        'bridge-witness-pin-revocation-and-competing-witness-denied',
        'bridge-witness-pin-unchanged-valid-dispatch-succeeds',
        'durable-claims-empty-migration-roundtrip',
        'durable-claims-commit-before-source-scan-and-parser',
        'durable-claims-survive-source-size-scan-parser-and-controlflow-failures',
        'durable-claims-deny-stale-owner-binding-replay-and-retain-prior-dispatch',
        'durable-claims-real-constraints-and-concurrent-single-winner',
        'durable-claims-sql-rollback-outer-atomic-and-nonempty-reverse-guard',
        'manifest-obligation-migration-roundtrip-preserves-legacy',
        'manifest-final-sql-rollback-retains-reserved-obligation-and-single-refund',
        'manifest-reservation-sql-rollback-writes-no-output',
        'manifest-write-outside-transaction-withdrawal-fences-publication',
        'manifest-processing-refuses-outer-atomic',
        'manifest-migration-reverse-refuses-active-and-settled-binding',
        'legacy-null-binding-canonical-review-resolution-and-purge',
        'competing-manifest-reservations-conserve-quota',
        'protected-receiver-before-open-blocks-then-reconciles-once',
        'retained-partial-manifest-failed-purge-and-single-refund',
        'clean-scan-after-withdrawal-does-not-dispatch-parser',
        'clean-scan-after-consent-withdrawal-does-not-dispatch-parser',
        'clean-scan-after-consent-regrant-does-not-revive-dispatch',
        'newer-dispatch-is-preserved-after-stale-scan',
        'newer-dispatch-is-preserved-after-stale-parse',
        'mutating-parser-cannot-redefine-expected-dispatch',
        'file-kind-drift-during-scan-withdraws-dispatch',
        'file-kind-drift-during-parse-withdraws-dispatch',
        'file-kind-drift-denies-review-and-private-resolution',
        'private-resolve-denies-consent-regrant-during-manifest-read',
        'private-resolve-denies-rights-expiry-during-manifest-read',
        'review-denies-grant-removal-during-manifest-read',
        'cleanup-intent-denial-and-transaction-rollback',
        'cleanup-intent-same-guardian-expired-and-reporting-withdrawals',
        'cleanup-intent-other-guardian-overlap-fences-access-without-purge',
        'cleanup-intent-last-grant-cutoff-survives-regrant-and-replay',
        'cleanup-consumer-overlap-and-regrant-preserve-exact-cohort',
        'cleanup-consumer-open-writer-does-not-starve-later-targets',
        'cleanup-consumer-partial-and-interrupted-purge-replay',
        'cleanup-consumer-stale-lease-loses-settlement-after-takeover',
        'cleanup-consumer-settlement-lock-excludes-expired-lease-claim',
        'cleanup-command-disabled-preserves-committed-intent-files-and-quota',
        'cleanup-command-legacy-purge-preserves-post-regrant-files-and-charge',
        'cleanup-command-replay-preserves-survivor-and-does-not-refund-twice',
        'cleanup-command-rejects-current-protected-manifest-namespace',
        'protected-cleanup-command-default-optout-preserves-obligations-and-quota',
        'protected-cleanup-command-held-source-retains-binding-bytes-and-reservation',
        'protected-cleanup-command-held-manifest-retains-exact-output-and-charge',
        'protected-cleanup-command-directory-sync-failure-never-confirms-or-refunds',
        'protected-cleanup-command-released-writers-single-credit-replay-and-regrant-survivor',
        'scan-invocation-spend-survives-new-bridge-and-gate',
        'scan-invocation-spend-unique-dispatch-refuses-fresh-invocation',
        'scan-invocation-spend-race-two-connections-single-gate-call',
        'scan-invocation-spend-race-holding-commit-refuses-rollback-admits',
        'scan-invocation-spend-then-gate-refusal-row-persists-withdraw-recovers',
        'scan-invocation-spend-ambiguous-commit-refuses-before-gate',
        'scan-invocation-spend-migration-reverse-guard',
        'scan-invocation-spend-constraint-negatives',
    } <= set(ingestion_result['checks'])
    assert ingestion_result['actual_parser_scanner_or_sandbox'] is False
    # AUTH-051 S2: the bound-launcher probe in its simulated mode (no container is started) on this real database.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="s2-simulated-") as s2_out:
        s2 = subprocess.run(
            [sys.executable, "backend/tests/ingestion/scanner_s2_probe.py", "--mode", "simulated", "--out-dir", s2_out],
            cwd=root, env=env, capture_output=True, text=True, timeout=120,
        )
        try:
            s2_result = json.loads(s2.stdout)
        except ValueError:
            s2_result = {}
        if s2.returncode:
            problems = [p for p in s2_result.get('problems', []) if re.fullmatch(r'[a-z0-9:-]{1,80}', str(p))]
            last = [line for line in s2.stderr.splitlines() if line.startswith('Traceback') or 'Error' in line][-1:]
            kind = re.sub(r'[^A-Za-z0-9_.]', '', last[0].split(':', 1)[0])[:60] if last else 'none'
            pytest.fail(f"S2 simulated probe failed with exit {s2.returncode}; problems {problems}; error {kind}; connection details withheld.")
    assert s2_result['mode'] == 'simulated' and s2_result['problems'] == [] and s2_result['scanner_qualified'] is False
    assert len(s2_result['cases']) == 17 and len(s2_result['launch_receipts']) == 6
    result = json.loads(verified.stdout)
    assert result == {"migrations": "applied", "postgres_family": 17, "psycopg_impl": "python", "session_round_trip": "pass", "readiness": "ready"}
