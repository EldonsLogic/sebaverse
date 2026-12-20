"""Bounded synthetic demo persistence; independent of real learner accounts."""
from django.db import models
from django.db.models import Q


class SavedAlphaSession(models.Model):
    cookie_hash = models.CharField(max_length=64, primary_key=True)
    payload = models.BinaryField(max_length=524288)
    expires_at = models.DateTimeField(db_index=True)


class AlphaProgressCounter(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    next_revision = models.PositiveBigIntegerField(default=64)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(id=1), name='alpha_single_counter')]
