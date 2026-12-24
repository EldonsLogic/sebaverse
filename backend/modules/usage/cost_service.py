"""Internal synthetic cost ledger. No dispatch or provider calls occur here."""

from dataclasses import asdict, dataclass
import re
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import BigIntegerField, Count, Sum
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast
from django.utils import timezone

from modules.access.service import authorized_resource
from modules.identity.models import Learner
from modules.providers.offline import SimulatedReceipt
from modules.providers.token_cost import PriceCard, conservative_reserve, quote_receipt

from .cost_models import CostBudget, CostReservation, CostUsageReceipt


class Denied(ValueError):
    pass


class Conflict(ValueError):
    pass


class QuotaExceeded(ValueError):
    pass


@dataclass(frozen=True)
class ReservationResult:
    reservation_id: UUID
    created: bool


State = CostReservation.State


def _uuid(value):
    if isinstance(value, UUID):
        return value
    if type(value) is str and len(value) in (32, 36):
        try:
            return UUID(value)
        except ValueError:
            pass
    raise ValueError('Invalid cost ledger ID')


def _matches(resource, budget):
    return (
        resource is not None
        and resource.learner_id == budget.learner_id
        and resource.purpose == budget.purpose
    )


def _scope_locked(actor, resource_id, budget_id):
    resource = authorized_resource(actor, _uuid(resource_id))
    if resource is None:
        raise Denied('Current cost scope denied')
    budget = CostBudget.objects.select_for_update().filter(
        pk=_uuid(budget_id), learner_id=resource.learner_id, purpose=resource.purpose,
    ).first()
    if budget is None:
        raise Denied('Current cost scope denied')
    Learner.objects.select_for_update().get(pk=budget.learner_id)
    resource = authorized_resource(actor, resource.pk)
    if not _matches(resource, budget):
        raise Denied('Current cost scope denied')
    return resource, budget


def _active(budget):
    return (
        timezone.is_aware(budget.period_start)
        and timezone.is_aware(budget.period_end)
        and budget.period_start <= timezone.now() < budget.period_end
    )


def _remaining(budget):
    return budget.limit_micro_usd - budget.spent_micro_usd - budget.reserved_micro_usd


@transaction.atomic
def reserve_cost(
    actor, resource_id, budget_id, command_key, request_digest, card,
    max_input_tokens, max_output_tokens, max_thinking_tokens=0,
):
    if type(command_key) is not str or not re.fullmatch(r'[A-Za-z0-9._-]{1,96}', command_key):
        raise ValueError('Invalid cost command key')
    if type(request_digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', request_digest):
        raise ValueError('Invalid cost request digest')
    limits = {
        'max_input_tokens': max_input_tokens,
        'max_output_tokens': max_output_tokens,
        'max_thinking_tokens': max_thinking_tokens,
    }
    hold = conservative_reserve(card, **limits)
    resource, budget = _scope_locked(actor, resource_id, budget_id)
    fingerprint = {
        'budget_id': budget.pk,
        'resource_id': resource.pk,
        'request_digest': request_digest,
        'price_card': asdict(card),
        'limits': limits,
    }
    command = CostReservation.objects.filter(actor=actor, command_key=command_key)
    reservation = command.first()
    created = False
    if reservation is None:
        if not _active(budget) or budget.blocked or _remaining(budget) < hold:
            raise QuotaExceeded('Synthetic cost budget unavailable')
        # A command key also contends across buckets. The unique constraint
        # chooses the winner even when the two budget locks are disjoint.
        reservation, created = command.get_or_create(
            actor=actor, command_key=command_key,
            defaults={
                **fingerprint,
                'reserved_micro_usd': hold,
                'authorization_generation': resource.learner.authorization_generation,
                'edition_id': resource.edition_id,
                'edition_version': resource.edition_version,
            },
        )
    if any(getattr(reservation, key) != value for key, value in fingerprint.items()):
        raise Conflict('Cost command key reused with different request')
    if created:
        budget.reserved_micro_usd += hold
        budget.save(update_fields=['reserved_micro_usd'])
    return ReservationResult(reservation.pk, created)


def _locked_reservation(reservation_id):
    reservation_id = _uuid(reservation_id)
    budget_id = CostReservation.objects.values_list('budget_id', flat=True).get(pk=reservation_id)
    budget = CostBudget.objects.select_for_update().get(pk=budget_id)
    reservation = CostReservation.objects.select_for_update().get(pk=reservation_id)
    return budget, reservation


def _set_state(reservation, state):
    reservation.state = state
    reservation.save(update_fields=['state'])


@transaction.atomic(durable=True)
def mark_dispatch(reservation_id):
    """Commit the synthetic dispatch claim before returning permission to act."""
    budget, reservation = _locked_reservation(reservation_id)
    if reservation.state != State.RESERVED or budget.blocked or not _active(budget):
        return False
    Learner.objects.select_for_update().get(pk=budget.learner_id)
    resource = authorized_resource(reservation.actor, reservation.resource_id)
    if not _matches(resource, budget) or not _active(budget) or _remaining(budget) < 0:
        return False
    if (
        resource.learner.authorization_generation != reservation.authorization_generation
        or resource.edition_id != reservation.edition_id
        or resource.edition_version != reservation.edition_version
    ):
        return False
    _set_state(reservation, State.DISPATCHED)
    return True


@transaction.atomic
def mark_unknown(reservation_id):
    """Keep the full hold after an ambiguous dispatched outcome."""
    _, reservation = _locked_reservation(reservation_id)
    if reservation.state != State.DISPATCHED:
        return False
    _set_state(reservation, State.UNKNOWN)
    return True


@transaction.atomic
def release_not_dispatched(reservation_id):
    """Release a hold only if it has never been dispatched."""
    budget, reservation = _locked_reservation(reservation_id)
    if reservation.state != State.RESERVED:
        return False
    budget.reserved_micro_usd -= reservation.reserved_micro_usd
    budget.save(update_fields=['reserved_micro_usd'])
    _set_state(reservation, State.RELEASED)
    return True


def _exceeds_limits(receipt, limits):
    total_input = receipt.input_tokens
    if receipt.provider == 'anthropic':
        total_input += receipt.cached_input_tokens + receipt.cache_creation_tokens
    return (
        total_input > limits['max_input_tokens']
        or receipt.output_tokens > limits['max_output_tokens']
        or receipt.thoughts_tokens > limits['max_thinking_tokens']
    )


@transaction.atomic
def settle_cost(reservation_id, receipt: SimulatedReceipt):
    """Reconcile trusted synthetic evidence, including after expiry or revocation."""
    budget, reservation = _locked_reservation(reservation_id)
    quote = quote_receipt(receipt, PriceCard(**reservation.price_card))
    # Synthetic producer echoes the persisted dispatch nonce, not a vendor ID.
    if receipt.request_id != str(reservation.pk):
        raise Conflict('Receipt belongs to another synthetic dispatch')
    fields = {
        'provider': receipt.provider,
        'model': receipt.model,
        'request_id': receipt.request_id,
        'units': asdict(receipt),
        'price_version': quote.price_version,
        'cost_micro_usd': quote.cost_micro_usd,
    }
    if reservation.state == State.SETTLED:
        existing = CostUsageReceipt.objects.get(reservation=reservation)
        if any(getattr(existing, key) != value for key, value in fields.items()):
            raise Conflict('Cost settlement differs from recorded receipt')
        return existing
    if reservation.state not in (State.DISPATCHED, State.UNKNOWN):
        raise Conflict('Cost reservation cannot settle')
    try:
        with transaction.atomic():
            recorded = CostUsageReceipt.objects.create(reservation=reservation, **fields)
    except IntegrityError as error:
        if CostUsageReceipt.objects.filter(
            provider=receipt.provider, request_id=receipt.request_id,
        ).exists():
            raise Conflict('Provider request ID already settled') from error
        raise
    hold = reservation.reserved_micro_usd
    budget.reserved_micro_usd -= hold
    budget.spent_micro_usd += quote.cost_micro_usd
    if quote.cost_micro_usd > hold or _remaining(budget) < 0 or _exceeds_limits(receipt, reservation.limits):
        budget.blocked = True
    budget.save(update_fields=['reserved_micro_usd', 'spent_micro_usd', 'blocked'])
    _set_state(reservation, State.SETTLED)
    return recorded


@transaction.atomic
def summary_cost(actor, resource_id, budget_id):
    resource, budget = _scope_locked(actor, resource_id, budget_id)
    if actor.pk != resource.learner.actor_id:
        raise Denied('Current cost scope denied')
    provider_models = CostUsageReceipt.objects.filter(reservation__budget=budget).values(
        'provider', 'model',
    ).annotate(
        cost_micro_usd=Sum('cost_micro_usd'), receipts=Count('pk'),
        **{name: Sum(Cast(KeyTextTransform(key, 'units'), BigIntegerField()))
           for name, key in {
               'input_tokens': 'input_tokens', 'output_tokens': 'output_tokens',
               'cached_input_tokens': 'cached_input_tokens',
               'cache_creation_tokens': 'cache_creation_tokens',
               'thoughts_tokens': 'thoughts_tokens',
           }.items()},
    ).order_by(
        'provider', 'model',
    )
    return {
        'spent_micro_usd': budget.spent_micro_usd,
        'held_micro_usd': budget.reserved_micro_usd,
        'remaining_micro_usd': max(0, _remaining(budget)),
        'blocked': budget.blocked,
        'provider_models': list(provider_models),
    }
