"""Actual PostgreSQL check, opt-in only after the phase owner's native pre-use gate."""
import json
from pathlib import Path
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
    cost_cases = {
        'migration-empty-roundtrip', 'authorization-scope', 'reserve-replay-conflict',
        'dispatch-once', 'unknown-process-restart', 'settlement-replay',
        'withdrawal-late-settlement', 'expiration-late-settlement', 'overage-block',
        'reserve-contention', 'settlement-contention', 'release-before-dispatch',
        'scoped-summary', 'database-constraints', 'migration-populated-refused',
    }
    cost_probe = subprocess.run(
        [sys.executable, 'backend/tests/usage/cost_postgres_probe.py'], cwd=root, env=env,
        capture_output=True, text=True, timeout=90,
    )
    if cost_probe.returncode:
        stages = [line.removeprefix('cost_probe_case:') for line in cost_probe.stderr.splitlines()
                  if line.startswith('cost_probe_case:')
                  and line.removeprefix('cost_probe_case:') in cost_cases]
        stage = stages[-1] if stages else 'unknown'
        pytest.fail(f'Synthetic PostgreSQL cost ledger probe failed; stage {stage}; connection details withheld.')
    cost_result = json.loads(cost_probe.stdout)
    assert cost_result['count'] == 15 and set(cost_result['checks']) == cost_cases
    assert cost_result['provider_calls'] == 'none'
    ingestion = subprocess.run(
        [sys.executable, "backend/tests/ingestion/postgres_probe.py"], cwd=root, env=env,
        capture_output=True, text=True, timeout=60,
    )
    if ingestion.returncode:
        allowed_stages = {'migration-roundtrip', 'read-fences', 'write-recovery', 'partial-output',
                          'final-sql-rollback', 'reservation-sql-rollback', 'withdraw-during-write',
                          'outer-atomic', 'reverse-guard', 'competing-reservations', 'legacy-canonical',
                          'injection', 'consent-cleanup', 'cleanup-interrupted', 'cleanup-takeover',
                          'protected-source-writer'}
        stages = [line.removeprefix('ingestion_probe_case:') for line in ingestion.stderr.splitlines()
                  if line.startswith('ingestion_probe_case:')
                  and line.removeprefix('ingestion_probe_case:') in allowed_stages]
        stage = stages[-1] if stages else 'unknown'
        pytest.fail(f"Synthetic PostgreSQL ingestion broker probe failed with exit {ingestion.returncode}; stage {stage}; connection details withheld.")
    ingestion_result = json.loads(ingestion.stdout)
    assert ingestion_result['count'] == 45 and ingestion_result['injection_fixtures'] == 30
    assert {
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
    } <= set(ingestion_result['checks'])
    assert ingestion_result['actual_parser_scanner_or_sandbox'] is False
    result = json.loads(verified.stdout)
    assert result == {"migrations": "applied", "postgres_family": 17, "psycopg_impl": "python", "session_round_trip": "pass", "readiness": "ready"}


def test_postgres_saved_alpha_progress(postgres_integration_environment):
    """Real independent interpreters, within the existing synthetic DB gate."""
    root = Path(__file__).resolve().parents[2]
    migrated = subprocess.run(
        [sys.executable, 'backend/manage.py', 'migrate', '--noinput'],
        cwd=root, env=postgres_integration_environment, capture_output=True, text=True, timeout=60,
    )
    if migrated.returncode:
        pytest.fail('Synthetic PostgreSQL alpha migration failed; details withheld.')
    probe = subprocess.run(
        [sys.executable, 'backend/tests/teaching_alpha/postgres_progress_probe.py'],
        cwd=root, env=postgres_integration_environment, capture_output=True,
        text=True, timeout=90,
    )
    if probe.returncode:
        allowed = {'create', 'recover', 'complete', 'state', 'isolated', 'duplicate',
                   'write-failure', 'commit-failure', 'reset-rollback', 'navigation-rollback',
                   'replacement-rollback', 'scope-withdrawn', 'version-drift', 'source-withdrawn',
                   'payload-swap', 'direct-hint', 'conflicting-command', 'capacity', 'start-only',
                   'corrupt', 'expired', 'cleanup', 'empty-migration-roundtrip'}
        stages = [line.removeprefix('progress_probe_case:') for line in probe.stderr.splitlines()
                  if line.startswith('progress_probe_case:')
                  and line.removeprefix('progress_probe_case:') in allowed]
        stage = stages[-1] if stages else 'unknown'
        pytest.fail(f'Synthetic PostgreSQL alpha progress probe failed; stage {stage}; details withheld.')
    result = json.loads(probe.stdout)
    assert result['count'] == len(result['checks']) == 19
    assert result['provider_calls'] == 'none'
    assert 'restart-hinted-guided-replay' in result['checks']
    assert 'concurrent-duplicate' in result['checks']


def _stop_account_probe_group(process, grace=3):
    """The outer test owns the probe and every descendant in its new session."""
    import os
    import signal
    import time
    def group_exists():
        try:
            os.killpg(process.pid, 0)
            return True
        except ProcessLookupError:
            return False
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + grace
    while group_exists() and time.monotonic() < deadline:
        process.poll()  # Reap the direct child; group checks still cover descendants.
        time.sleep(0.05)
    if group_exists():
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=5)


def test_postgres_authenticated_account_resume(postgres_integration_environment):
    """Account HTTP/session proof runs only inside the existing native CI gate."""
    root = Path(__file__).resolve().parents[2]
    import tempfile
    import os
    registry = tempfile.TemporaryDirectory(prefix='sebaverse-browser-owner-')
    os.chmod(registry.name, 0o700)
    env = dict(postgres_integration_environment, SEBAVERSE_BROWSER_PROCESS_REGISTRY=registry.name)
    migrated = subprocess.run(
        [sys.executable, 'backend/manage.py', 'migrate', '--noinput'],
        cwd=root, env=env, capture_output=True, text=True, timeout=60,
    )
    if migrated.returncode:
        pytest.fail('Synthetic account migration failed; details withheld.')
    (root / 'work/f2-security/authenticated-resume.json').unlink(missing_ok=True)
    (root / 'work/f2-security/account-http-recovery.json').unlink(missing_ok=True)
    (root / 'work/f2-security/account-browser-recovery.json').unlink(missing_ok=True)
    command = [sys.executable, 'backend/tests/teaching_alpha/postgres_account_probe.py']
    process = subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, start_new_session=True)
    try:
        stdout, stderr = process.communicate(timeout=240)
        probe = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    except subprocess.TimeoutExpired:
        pytest.fail('Synthetic account probe timed out; details withheld.')
    finally:
        try:
            _stop_account_probe_group(process)
        finally:
            import runpy
            owner = runpy.run_path(str(root / 'backend/tests/teaching_alpha/browser_process_owner.py'))
            try:
                owner['cleanup_registry'](registry.name)
            finally:
                registry.cleanup()

    import runpy
    CASES = runpy.run_path(str(root / 'backend/tests/teaching_alpha/postgres_account_probe.py'))['CASES']
    if probe.returncode:
        stages = [line.removeprefix('account_probe_case:') for line in probe.stderr.splitlines()
                  if line.startswith('account_probe_case:')
                  and line.removeprefix('account_probe_case:') in CASES]
        stage = stages[-1] if stages else 'unknown'
        details = [line.removeprefix('http_account_case:') for line in probe.stderr.splitlines()
                   if line.startswith('http_account_case:')
                   and line.removeprefix('http_account_case:') in
                   ('network-cookie-csrf', 'restart-hint-deadline', 'summary-logout-relogin', 'owner-denial-cleanup')]
        detail = '/' + details[-1] if details else ''
        diagnostic = runpy.run_path(str(root / 'backend/tests/teaching_alpha/browser_diagnostics.py'))
        detail += diagnostic['failure_details'](probe.stderr)
        pytest.fail(f'Synthetic account probe failed; stage {stage}{detail}; details withheld.')
    result = json.loads(probe.stdout)
    assert result == {'count': len(CASES), 'checks': list(CASES), 'provider_calls': 'none'}


def test_postgres_populated_baseline_roundtrip(postgres_integration_environment):
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, 'backend/tests/teaching_alpha/migration_probe.py'],
        cwd=root, env=postgres_integration_environment, capture_output=True, text=True, timeout=20,
    )
    if result.returncode or result.stdout.strip() != 'populated-baseline-roundtrip-ok':
        pytest.fail('Populated synthetic upgrade/reversal failed; details withheld.')
