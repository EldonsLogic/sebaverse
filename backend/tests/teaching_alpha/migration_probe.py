"""Rehearse the three additive tutoring migrations in a disposable PostgreSQL schema."""
import os
from pathlib import Path
import sys
from uuid import uuid4

DELTA = {
    ('teaching_alpha', '0001_saved_progress'),
    ('teaching_alpha', '0002_owned_progress'),
    ('usage', '0002_cost_ledger'),
}
BASE_USAGE = ('usage', '0001_initial')


def baseline(graph):
    return [node for node in graph.leaf_nodes() if node[0] not in ('teaching_alpha', 'usage')] + [BASE_USAGE]


def check_plan(plan, reverse):
    if (len(plan) != len(DELTA) or {(step.app_label, step.name) for step, _ in plan} != DELTA
            or any(backwards != reverse for _, backwards in plan)):
        raise AssertionError('unexpected migration plan')


def rehearse(connection):
    from datetime import timedelta
    from django.utils import timezone
    from django.db.migrations.executor import MigrationExecutor
    from django.db.migrations.recorder import MigrationRecorder

    def schema():
        return (set(connection.introspection.table_names()),
                set(MigrationRecorder(connection).applied_migrations()))

    executor = MigrationExecutor(connection)
    targets = baseline(executor.loader.graph)
    latest = executor.loader.graph.leaf_nodes()
    apps = executor.migrate(targets).apps
    actor = apps.get_model('auth', 'User').objects.create(username='migration-fixture')
    tenant = apps.get_model('identity', 'Tenant').objects.create()
    learner = apps.get_model('identity', 'Learner').objects.create(tenant=tenant, actor=actor)
    course = apps.get_model('access', 'Course').objects.create(
        tenant=tenant, edition_id='synthetic.roundtrip', edition_version=1)
    budget = apps.get_model('usage', 'Budget').objects.create(
        learner=learner, course=course, purpose='tutoring', limit=100, spent=17, reserved=4)
    rows = (actor, tenant, learner, course, budget)

    def snapshot():
        return [type(row).objects.values().get(pk=row.pk) for row in rows]

    original = snapshot()
    before = schema()
    for cycle in range(2):
        executor = MigrationExecutor(connection)
        check_plan(executor.migration_plan(latest), False)
        current = executor.migrate(latest).apps
        tables, applied = schema()
        assert applied == before[1] | DELTA
        added = [*current.get_app_config('teaching_alpha').get_models(),
                 *(current.get_model('usage', name) for name in ('CostBudget', 'CostReservation', 'CostUsageReceipt'))]
        assert len(added) == 8 and tables == before[0] | {m._meta.db_table for m in added}
        assert snapshot() == original
        if cycle == 0:
            # Never reverse populated new tables. The original budget stays populated.
            if any(model.objects.exists() for model in added):
                raise AssertionError('new tables are occupied')
            executor = MigrationExecutor(connection)
            reverse = [('teaching_alpha', None), BASE_USAGE]
            check_plan(executor.migration_plan(reverse), True)
            executor.migrate(reverse)
            assert schema() == before and snapshot() == original

    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, budget._meta.db_table)
    assert constraints['usage_budget_conservation']['check']
    assert constraints['usage_unique_budget']['unique']
    assert type(actor).objects.create(username='migration-next').pk > actor.pk
    # The ledger guard must stop reversal before any cost rows or tables disappear.
    cost = current.get_model('usage', 'CostBudget')
    now = timezone.now()
    cost.objects.create(learner_id=learner.pk, purpose='tutoring', period_start=now,
                        period_end=now + timedelta(days=1), limit_micro_usd=100)
    recorded = cost.objects.values().get()
    upgraded = schema()
    try:
        MigrationExecutor(connection).migrate([BASE_USAGE])
    except RuntimeError as exc:
        if str(exc) != 'Cannot reverse a populated synthetic cost ledger':
            raise
    else:
        raise AssertionError('populated ledger reversal unexpectedly succeeded')
    assert schema() == upgraded and cost.objects.values().get() == recorded
    assert snapshot() == original
    assert not MigrationExecutor(connection).migration_plan(latest)


def main():
    if (not __debug__ or os.environ.get('SEBAVERSE_TEST_POSTGRES') != '1'
            or os.environ.get('SEBAVERSE_ENV') != 'local'
            or os.environ.get('POSTGRES_HOST') not in ('localhost', '127.0.0.1', '::1')):
        raise RuntimeError('gated synthetic PostgreSQL required')
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
    import django
    django.setup()
    from django.db import connection, transaction
    assert connection.vendor == 'postgresql'
    name = 'synthetic_upgrade_' + uuid4().hex
    quoted = connection.ops.quote_name(name)
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA {quoted}')
            cursor.execute(f'SET LOCAL search_path TO {quoted}')
            cursor.execute('SELECT current_schema()')
            assert cursor.fetchone() == (name,)
            cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
        assert not connection.introspection.table_names()
        rehearse(connection)
        transaction.set_rollback(True)
    with connection.cursor() as cursor:
        cursor.execute('SELECT to_regnamespace(%s)', [name])
        assert cursor.fetchone() == (None,)
    print('populated-baseline-roundtrip-ok')


if __name__ == '__main__':
    main()
