"""Synthetic cost ledger integration checks for the native-gated PostgreSQL job."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Barrier
from uuid import uuid4

import django

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from modules.access.models import Course, Enrollment, Entitlement, ScopedResource
from modules.identity.consent import withdraw_consent
from modules.identity.models import ConsentRecord, GuardianRelationship, Learner, Membership, Tenant
from modules.providers.offline import SimulatedReceipt
from modules.providers.token_cost import PriceCard
from modules.usage.cost_models import CostBudget, CostReservation, CostUsageReceipt
from modules.usage.cost_service import (
    Conflict, Denied, QuotaExceeded, mark_dispatch, mark_unknown, release_not_dispatched,
    reserve_cost, settle_cost, summary_cost,
)


CARD = PriceCard('anthropic', 'fixture-cost-model', 'fixture-cost-v1', *(1_000_000,) * 5)
DIGEST = sha256(b'synthetic cost probe').hexdigest()


def expect(error, callback, *args, **kwargs):
    try:
        callback(*args, **kwargs)
    except error:
        return
    raise AssertionError(f'Expected {error.__name__}')


@dataclass
class Fixture:
    actor: object
    guardian: object
    consent: ConsentRecord
    resource: ScopedResource
    budget: CostBudget

    def reserve(self, key, *, tokens=50, actor=None, resource_id=None, budget_id=None, digest=DIGEST, card=CARD):
        return reserve_cost(
            actor or self.actor, resource_id or self.resource.pk, budget_id or self.budget.pk,
            key, digest, card, tokens, 10,
        )

    def summary(self):
        return summary_cost(self.actor, self.resource.pk, self.budget.pk)


def fixture(label, *, limit=100):
    now = timezone.now()
    start = now - timedelta(hours=1)
    end = now + timedelta(hours=1)
    users = get_user_model()
    actor = users.objects.create_user(username=f'fixture-cost-learner-{label}')
    guardian = users.objects.create_user(username=f'fixture-cost-guardian-{label}')
    tenant = Tenant.objects.create()
    Membership.objects.create(tenant=tenant, actor=actor, role='learner')
    Membership.objects.create(tenant=tenant, actor=guardian, role='guardian')
    learner = Learner.objects.create(tenant=tenant, actor=actor)
    relation = GuardianRelationship.objects.create(
        guardian=guardian, learner=learner, verified_at=start, verification_ref='fixture.review',
    )
    consent = ConsentRecord.objects.create(
        relationship=relation, purpose='tutoring', notice_version='fixture.v1',
        notice_locale='ar-EG', evidence_ref='fixture.consent', granted_at=start, expires_at=end,
    )
    course = Course.objects.create(tenant=tenant, edition_id='fixture.cost', edition_version=1)
    enrollment = Enrollment.objects.create(learner=learner, course=course)
    Entitlement.objects.create(
        enrollment=enrollment, purpose='tutoring', starts_at=start, expires_at=end, remaining_units=1,
    )
    resource = ScopedResource.objects.create(
        learner=learner, course=course, kind='job', purpose='tutoring',
        edition_id=course.edition_id, edition_version=1,
    )
    budget = CostBudget.objects.create(
        learner=learner, purpose='tutoring',
        period_start=start, period_end=end, limit_micro_usd=limit,
    )
    return Fixture(actor, guardian, consent, resource, budget)


def receipt(reservation_id, *, input_tokens=20, output_tokens=5):
    return SimulatedReceipt(CARD.provider, CARD.model, str(reservation_id), input_tokens, output_tokens, 0, 0, 0)


def dispatched(scope, key):
    reservation_id = scope.reserve(key).reservation_id
    assert mark_dispatch(reservation_id) is True
    return reservation_id


def parallel(worker):
    barrier = Barrier(2)

    def run(key):
        try:
            barrier.wait(timeout=10)
            return worker(key)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(run, ('race-a', 'race-b')))


def migration_empty_roundtrip():
    executor = MigrationExecutor(connection)
    ledger_migration, = executor.loader.graph.leaf_nodes('usage')
    assert ledger_migration != ('usage', '0001_initial')
    executor.migrate([('usage', '0001_initial')])
    executor = MigrationExecutor(connection)
    assert ledger_migration not in executor.loader.applied_migrations
    executor.migrate([ledger_migration])
    assert not CostBudget.objects.exists()
    budget_only = fixture('budget-only')
    expect(RuntimeError, MigrationExecutor(connection).migrate, [('usage', '0001_initial')])
    assert CostBudget.objects.filter(pk=budget_only.budget.pk).exists()
    budget_only.budget.delete()


def authorization_scope():
    scope = fixture('scope')
    other = fixture('other-scope')
    expect(Denied, scope.reserve, 'actor', actor=other.actor)
    expect(Denied, scope.reserve, 'learner', budget_id=other.budget.pk)
    expect(Denied, scope.reserve, 'other-resource', resource_id=other.resource.pk)
    scope.resource.purpose = 'guardian_reporting'
    scope.resource.save(update_fields=['purpose'])
    expect(Denied, scope.reserve, 'wrong-purpose')
    assert not CostReservation.objects.filter(budget=scope.budget).exists()


def reserve_replay_conflict():
    scope = fixture('replay')
    original = scope.reserve('same-key')
    assert original.created is True
    replay = scope.reserve('same-key')
    assert replay.reservation_id == original.reservation_id and replay.created is False
    assert scope.summary()['held_micro_usd'] == 60
    expect(Conflict, scope.reserve, 'same-key', digest='0' * 64)
    expect(Conflict, scope.reserve, 'same-key', tokens=51)
    expect(Conflict, scope.reserve, 'same-key', card=replace(CARD, version='fixture-cost-v2'))


def dispatch_once():
    scope = fixture('dispatch')
    reservation_id = scope.reserve('dispatch').reservation_id
    with transaction.atomic():
        expect(RuntimeError, mark_dispatch, reservation_id)
    assert CostReservation.objects.get(pk=reservation_id).state == CostReservation.State.RESERVED
    assert sorted(parallel(lambda _: mark_dispatch(reservation_id))) == [False, True]
    pending = scope.reserve('pending', tokens=10).reservation_id
    withdraw_consent(scope.guardian, scope.consent.pk)
    assert mark_dispatch(pending) is False
    now = timezone.now()
    ConsentRecord.objects.create(
        relationship=scope.consent.relationship, purpose='tutoring', notice_version='fixture.v2',
        notice_locale='ar-EG', evidence_ref='fixture.regrant',
        granted_at=now - timedelta(seconds=1), expires_at=now + timedelta(hours=1),
    )
    assert mark_dispatch(pending) is False
    assert release_not_dispatched(pending) is True
    fresh = scope.reserve('fresh', tokens=10).reservation_id
    assert mark_dispatch(fresh) is True

    edition_pending = scope.reserve('old-edition', tokens=5).reservation_id
    Course.objects.filter(pk=scope.resource.course_id).update(edition_version=2)
    ScopedResource.objects.filter(pk=scope.resource.pk).update(edition_version=2)
    assert mark_dispatch(edition_pending) is False
    assert release_not_dispatched(edition_pending) is True
    edition_current = scope.reserve('current-edition', tokens=5).reservation_id
    assert mark_dispatch(edition_current) is True


def unknown_process_restart():
    scope = fixture('restart')
    reservation_id = dispatched(scope, 'unknown')
    assert mark_unknown(reservation_id) is True
    child = subprocess.run(
        [sys.executable, __file__, '--check-unknown', str(scope.actor.pk), str(scope.resource.pk),
         str(scope.budget.pk), str(reservation_id)],
        capture_output=True, timeout=20,
    )
    assert child.returncode == 0, 'Fresh process failed to observe unknown billing hold'


def check_unknown_after_restart(actor_id, resource_id, budget_id, reservation_id):
    actor = get_user_model().objects.get(pk=actor_id)
    result = summary_cost(actor, resource_id, budget_id)
    assert result['spent_micro_usd'] == 0
    assert result['held_micro_usd'] == 60
    assert CostReservation.objects.get(pk=reservation_id).state == CostReservation.State.UNKNOWN
    assert mark_dispatch(reservation_id) is False
    assert release_not_dispatched(reservation_id) is False
    assert settle_cost(reservation_id, receipt(reservation_id)).cost_micro_usd == 25
    assert summary_cost(actor, resource_id, budget_id)['held_micro_usd'] == 0


def settlement_replay():
    scope = fixture('settle')
    reservation_id = dispatched(scope, 'settle')
    expect(Conflict, settle_cost, reservation_id, replace(receipt(reservation_id), request_id=str(uuid4())))
    usage = receipt(reservation_id)
    expect(ValueError, settle_cost, reservation_id, replace(usage, model='wrong-model'))
    assert scope.summary()['held_micro_usd'] == 60
    original = settle_cost(reservation_id, usage)
    assert original.cost_micro_usd == 25 and original.price_version == CARD.version
    assert settle_cost(reservation_id, usage).pk == original.pk
    expect(Conflict, settle_cost, reservation_id, replace(usage, input_tokens=21))
    second = dispatched(scope, 'second')
    expect(Conflict, settle_cost, second, usage)
    assert scope.summary()['held_micro_usd'] == 60
    assert settle_cost(second, receipt(second)).cost_micro_usd == 25
    summary = scope.summary()
    assert (summary['spent_micro_usd'], summary['held_micro_usd'], summary['remaining_micro_usd']) == (50, 0, 50)


def withdrawal_late_settlement():
    scope = fixture('withdraw')
    reservation_id = dispatched(scope, 'withdraw')
    withdraw_consent(scope.guardian, scope.consent.pk)
    expect(Denied, scope.reserve, 'after-withdrawal')
    expect(Denied, scope.summary)
    assert settle_cost(reservation_id, receipt(reservation_id)).cost_micro_usd == 25
    scope.budget.refresh_from_db()
    assert (scope.budget.spent_micro_usd, scope.budget.reserved_micro_usd) == (25, 0)
    expect(Denied, scope.summary)


def expiration_late_settlement():
    scope = fixture('expired')
    reservation_id = dispatched(scope, 'before-expiry')
    CostBudget.objects.filter(pk=scope.budget.pk).update(period_end=timezone.now() - timedelta(minutes=1))
    expect(QuotaExceeded, scope.reserve, 'after-expiry')
    assert settle_cost(reservation_id, receipt(reservation_id)).cost_micro_usd == 25
    scope.budget.refresh_from_db()
    assert (scope.budget.spent_micro_usd, scope.budget.reserved_micro_usd) == (25, 0)


def overage_block():
    scope = fixture('overage')
    reservation_id = dispatched(scope, 'overage')
    settled = settle_cost(reservation_id, receipt(reservation_id, input_tokens=96))
    assert settled.cost_micro_usd == 101
    result = scope.summary()
    assert (result['spent_micro_usd'], result['held_micro_usd'], result['remaining_micro_usd']) == (101, 0, 0)
    assert result['blocked'] is True
    expect(QuotaExceeded, scope.reserve, 'after-overage')

    inside_total = fixture('over-reservation')
    reservation_id = dispatched(inside_total, 'over-reservation')
    assert settle_cost(reservation_id, receipt(reservation_id, input_tokens=60)).cost_micro_usd == 65
    assert inside_total.summary()['remaining_micro_usd'] == 35
    assert inside_total.summary()['blocked'] is True
    expect(QuotaExceeded, inside_total.reserve, 'after-over-reservation', tokens=1)


def reserve_contention():
    scope = fixture('quota-race')

    def reserve(key):
        try:
            return scope.reserve(key).created
        except QuotaExceeded:
            return False

    assert sorted(parallel(reserve)) == [False, True]
    result = scope.summary()
    assert (result['held_micro_usd'], result['remaining_micro_usd']) == (60, 40)
    assert CostReservation.objects.filter(budget=scope.budget).count() == 1


def settlement_contention():
    scope = fixture('settle-race')
    reservation_id = dispatched(scope, 'settle-race')
    usage = receipt(reservation_id)
    first, second = parallel(lambda _: settle_cost(reservation_id, usage).pk)
    assert first == second
    assert CostUsageReceipt.objects.filter(reservation_id=reservation_id).count() == 1
    result = scope.summary()
    assert (result['spent_micro_usd'], result['held_micro_usd']) == (25, 0)


def release_before_dispatch():
    scope = fixture('release')
    reservation_id = scope.reserve('release').reservation_id
    assert release_not_dispatched(reservation_id) is True
    assert release_not_dispatched(reservation_id) is False
    assert mark_dispatch(reservation_id) is False
    assert scope.summary()['held_micro_usd'] == 0
    running = dispatched(scope, 'running')
    assert release_not_dispatched(running) is False
    assert scope.summary()['held_micro_usd'] == 60


def scoped_summary():
    scope = fixture('summary')
    other = fixture('summary-other')
    reservation_id = dispatched(scope, 'summary')
    settle_cost(reservation_id, receipt(reservation_id))
    expect(Denied, summary_cost, scope.guardian, scope.resource.pk, scope.budget.pk)
    expect(Denied, summary_cost, other.actor, scope.resource.pk, scope.budget.pk)
    expect(Denied, summary_cost, other.actor, other.resource.pk, scope.budget.pk)
    assert other.summary()['provider_models'] == []
    second = dispatched(scope, 'summary-cached')
    settle_cost(second, replace(receipt(second), cached_input_tokens=2, cache_creation_tokens=3))
    assert scope.summary()['provider_models'] == [
        {'provider': CARD.provider, 'model': CARD.model, 'cost_micro_usd': 55, 'receipts': 2,
         'input_tokens': 40, 'output_tokens': 10, 'cached_input_tokens': 2,
         'cache_creation_tokens': 3, 'thoughts_tokens': 0},
    ]


def database_constraints():
    scope = fixture('constraints')
    reservation_id = dispatched(scope, 'constraints')

    def invalid_update(query, **fields):
        with transaction.atomic():
            query.update(**fields)

    budget = CostBudget.objects.filter(pk=scope.budget.pk)
    expect(IntegrityError, invalid_update, budget, reserved_micro_usd=-1)
    expect(IntegrityError, invalid_update, budget, period_end=scope.budget.period_start)
    reservation = CostReservation.objects.filter(pk=reservation_id)
    expect(IntegrityError, invalid_update, reservation, state='pending')
    usage = settle_cost(reservation_id, receipt(reservation_id))

    def duplicate_row(record):
        with transaction.atomic():
            record.pk = uuid4() if isinstance(record, CostReservation) else None
            record.save(force_insert=True)

    expect(IntegrityError, duplicate_row, usage)
    expect(IntegrityError, duplicate_row, reservation.get())
    assert scope.summary()['spent_micro_usd'] == 25


def migration_populated_refused():
    reservation = CostReservation.objects.first()
    assert reservation is not None
    executor = MigrationExecutor(connection)
    expect(RuntimeError, executor.migrate, [('usage', '0001_initial')])
    assert CostReservation.objects.filter(pk=reservation.pk).exists()


CHECKS = (
    ('migration-empty-roundtrip', migration_empty_roundtrip),
    ('authorization-scope', authorization_scope),
    ('reserve-replay-conflict', reserve_replay_conflict),
    ('dispatch-once', dispatch_once),
    ('unknown-process-restart', unknown_process_restart),
    ('settlement-replay', settlement_replay),
    ('withdrawal-late-settlement', withdrawal_late_settlement),
    ('expiration-late-settlement', expiration_late_settlement),
    ('overage-block', overage_block),
    ('reserve-contention', reserve_contention),
    ('settlement-contention', settlement_contention),
    ('release-before-dispatch', release_before_dispatch),
    ('scoped-summary', scoped_summary),
    ('database-constraints', database_constraints),
    ('migration-populated-refused', migration_populated_refused),
)


def main():
    assert os.environ.get('SEBAVERSE_TEST_POSTGRES') == '1' and connection.vendor == 'postgresql'
    assert not connection.in_atomic_block
    if sys.argv[1:2] == ['--check-unknown']:
        check_unknown_after_restart(*sys.argv[2:])
        return
    checks = []
    for label, check in CHECKS:
        print(f'cost_probe_case:{label}', file=sys.stderr, flush=True)
        check()
        checks.append(label)
    assert not connection.in_atomic_block
    print(json.dumps({'checks': checks, 'count': len(checks), 'provider_calls': 'none'}))


if __name__ == '__main__':
    main()
