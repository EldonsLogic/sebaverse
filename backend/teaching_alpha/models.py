"""Bounded synthetic demo persistence; independent of real learner accounts."""
import uuid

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


class SyntheticLearner(models.Model):
    learner = models.OneToOneField('identity.Learner', on_delete=models.PROTECT)
    enabled = models.BooleanField(default=False)


class OwnedLessonProgress(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    learner = models.ForeignKey('identity.Learner', on_delete=models.PROTECT)
    resource = models.ForeignKey('access.ScopedResource', on_delete=models.PROTECT)
    lesson_id = models.CharField(max_length=96)
    lesson_version = models.PositiveIntegerField()
    authorization_generation = models.PositiveIntegerField()
    core_session_id = models.CharField(max_length=96)
    payload = models.BinaryField(max_length=524288)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['learner', 'lesson_id', 'lesson_version'], name='alpha_unique_owned_lesson')]


class SyntheticLoginWindow(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    window_start = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(id=1), name='alpha_single_login_window')]
