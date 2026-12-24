"""Persistence for synthetic, price-versioned usage accounting."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class CostBudget(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    learner = models.ForeignKey('identity.Learner', on_delete=models.PROTECT)
    purpose = models.CharField(max_length=24)
    period_start = models.DateTimeField()
    period_end = models.DateTimeField()
    limit_micro_usd = models.PositiveBigIntegerField()
    spent_micro_usd = models.PositiveBigIntegerField(default=0)
    reserved_micro_usd = models.PositiveBigIntegerField(default=0)
    blocked = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['learner', 'purpose', 'period_start', 'period_end'],
                name='usage_unique_cost_period',
            ),
            models.CheckConstraint(
                condition=Q(period_end__gt=F('period_start')),
                name='usage_valid_cost_period',
            ),
        ]


class CostReservation(models.Model):
    class State(models.TextChoices):
        RESERVED = 'reserved'
        DISPATCHED = 'dispatched'
        UNKNOWN = 'unknown'
        SETTLED = 'settled'
        RELEASED = 'released'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    budget = models.ForeignKey(CostBudget, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    resource = models.ForeignKey('access.ScopedResource', on_delete=models.PROTECT)
    command_key = models.CharField(max_length=96)
    request_digest = models.CharField(max_length=64)
    authorization_generation = models.PositiveIntegerField()
    edition_id = models.CharField(max_length=96)
    edition_version = models.PositiveIntegerField()
    price_card = models.JSONField()
    limits = models.JSONField()
    reserved_micro_usd = models.PositiveBigIntegerField()
    state = models.CharField(max_length=12, choices=State.choices, default=State.RESERVED)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['actor', 'command_key'], name='usage_unique_cost_command'),
            models.CheckConstraint(
                condition=Q(state__in=['reserved', 'dispatched', 'unknown', 'settled', 'released']),
                name='usage_valid_cost_state',
            ),
        ]


class CostUsageReceipt(models.Model):
    reservation = models.OneToOneField(CostReservation, on_delete=models.PROTECT)
    provider = models.CharField(max_length=96)
    model = models.CharField(max_length=96)
    request_id = models.CharField(max_length=96)
    units = models.JSONField()
    price_version = models.CharField(max_length=96)
    cost_micro_usd = models.PositiveBigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['provider', 'request_id'], name='usage_unique_cost_receipt'),
        ]
