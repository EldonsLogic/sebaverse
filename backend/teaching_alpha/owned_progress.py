"""Owner-qualified, terminal-attempt storage for the local synthetic backend."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from time import monotonic
from uuid import UUID, uuid4

from .progress_store import PostgresStore


class OwnedProgressStore(PostgresStore):
    def __init__(self, actor_id, auth_session_key, *, resource_id=None, progress_id=None):
        if (type(actor_id) is not int or actor_id <= 0 or type(auth_session_key) is not str
                or not auth_session_key or (resource_id is None and progress_id is None)
                or any(x is not None and not isinstance(x, UUID) for x in (resource_id, progress_id))):
            raise ValueError('Invalid owned identity')
        self.actor_id, self.auth_session_key = actor_id, auth_session_key
        self.resource_id = resource_id
        self.progress_id = progress_id or uuid4()
        self._requested_progress = progress_id
        self.row = self.lesson = None
        self._entered = False

    @property
    def handle(self):
        return hashlib.sha256(('owned-progress:' + self.progress_id.hex).encode('ascii')).hexdigest()

    def _binding(self):
        row = self.row
        return hashlib.sha256((':'.join(map(str, (self.handle, self.learner.pk, self.resource.pk,
            self.lesson.lesson_id, self.lesson.version, self.learner.authorization_generation,
            row.core_session_id, row.expires_at.isoformat())))).encode()).hexdigest()

    def _owned_check(self):
        self._check()
        if not self._entered:
            raise ValueError('Owned operation required')

    def _authorize(self):
        from django.contrib.auth import get_user_model, BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
        from django.utils.crypto import constant_time_compare
        from modules.access.service import authorized_resource
        from modules.identity.models import Membership
        from modules.identity.consent_policy import qualifying_consents
        from modules.access.models import Entitlement
        from .models import SyntheticLearner
        self.actor = get_user_model().objects.get(pk=self.actor_id)
        now = datetime.now(timezone.utc)
        data = self.auth_session.get_decoded()
        from django.conf import settings
        from .service import AlphaError
        if (self.auth_session.expire_date <= now or data.get(SESSION_KEY) != str(self.actor_id)
                or data.get(BACKEND_SESSION_KEY) not in settings.AUTHENTICATION_BACKENDS
                or not constant_time_compare(data.get(HASH_SESSION_KEY, ''), self.actor.get_session_auth_hash())):
            raise AlphaError('authentication_required', 401)
        if (not self.actor.is_active or self.actor.is_staff or self.actor.is_superuser
                or self.learner.actor_id != self.actor_id
                or self.resource.learner_id != self.learner.pk
                or not SyntheticLearner.objects.filter(pk__in=self._marker_ids, learner=self.learner, enabled=True).exists()
                or not Membership.objects.filter(pk__in=self._member_ids, actor=self.actor, tenant_id=self.learner.tenant_id,
                                                  role='learner', active=True).exists()
                or not self._enrollment_ids
                or not Entitlement.objects.filter(pk__in=self._entitlement_ids, enrollment_id__in=self._enrollment_ids, purpose='tutoring',
                    starts_at__lte=now, expires_at__gt=now, revoked_at__isnull=True, remaining_units__gt=0).exists()
                or not qualifying_consents(self.learner, 'tutoring', now).filter(pk__in=self._consent_ids,
                    relationship__guardian_id__in=self._guardian_ids).exists()
                or authorized_resource(self.actor, self.resource.pk) is None
                or self.resource.kind != 'course'
                or self.resource.purpose != 'tutoring'
                or self.resource.course.edition_id != self.lesson.edition_id
                or self.resource.course.edition_version != self.lesson.version):
            raise AlphaError('scope_denied', 403)
        if self.row is not None:
            row = self.row
            if (row.learner_id != self.learner.pk or row.resource_id != self.resource.pk
                    or row.lesson_id != self.lesson.lesson_id or row.lesson_version != self.lesson.version
                    or row.authorization_generation != self.learner.authorization_generation):
                raise AlphaError('scope_denied', 403)
            if row.expires_at <= now:
                raise AlphaError('expired_session', 410)

    @contextmanager
    def operation(self):
        from django.contrib.auth import get_user_model
        from django.contrib.sessions.models import Session
        from modules.identity.models import Learner, Tenant, Membership, GuardianRelationship, ConsentRecord
        from modules.access.models import ScopedResource, Course, Enrollment, Entitlement
        from .models import OwnedLessonProgress, SyntheticLearner
        from .lessons import LESSONS
        with super().operation():
            # Discover only the lock anchor; authorization follows locked fresh facts.
            from .service import AlphaError
            anchor = self.resource_id
            if self._requested_progress is not None:
                requested = OwnedLessonProgress.objects.filter(pk=self.progress_id).first()
                if requested is None:
                    raise AlphaError('progress_not_found', 404)
                anchor = requested.resource_id
            discovered = ScopedResource.objects.filter(pk=anchor).first()
            if discovered is None or not Learner.objects.filter(pk=discovered.learner_id, actor_id=self.actor_id).exists():
                raise AlphaError('progress_not_found', 404)
            self.learner = Learner.objects.select_for_update().get(pk=discovered.learner_id)
            def lock(model, **where):
                return list(model.objects.select_for_update().filter(**where).order_by('pk'))
            lock(get_user_model(), pk=self.actor_id)
            lock(Tenant, pk=self.learner.tenant_id)
            self._member_ids = [x.pk for x in lock(Membership, tenant_id=self.learner.tenant_id, actor_id=self.actor_id)]
            locked_resources = lock(ScopedResource, pk=anchor)
            if not locked_resources or locked_resources[0].learner_id != self.learner.pk:
                raise AlphaError('progress_not_found', 404)
            lock(Course, pk=locked_resources[0].course_id)
            self.resource = ScopedResource.objects.select_related('course').get(pk=anchor)
            if self.resource_id is not None and self.resource.pk != self.resource_id:
                from .service import AlphaError
                raise AlphaError('progress_not_found', 404)
            enrollments = lock(Enrollment, learner=self.learner, course=self.resource.course)
            self._enrollment_ids = [x.pk for x in enrollments if x.active]
            self._entitlement_ids = [x.pk for x in lock(Entitlement, enrollment_id__in=self._enrollment_ids)]
            relations = lock(GuardianRelationship, learner=self.learner)
            guardians = [x.guardian_id for x in relations]
            lock(get_user_model(), pk__in=guardians)
            guardian_members = lock(Membership, tenant_id=self.learner.tenant_id, actor_id__in=guardians)
            self._guardian_ids = [x.actor_id for x in guardian_members if x.role == 'guardian' and x.active]
            self._consent_ids = [x.pk for x in lock(ConsentRecord, relationship_id__in=[x.pk for x in relations])]
            self._marker_ids = [x.pk for x in lock(SyntheticLearner, learner=self.learner)]
            self.auth_session = Session.objects.select_for_update().filter(pk=self.auth_session_key).first()
            if self.auth_session is None:
                raise AlphaError('authentication_required', 401)
            matches = [x for x in LESSONS.values() if (x.edition_id, x.version) ==
                       (self.resource.edition_id, self.resource.edition_version)]
            if len(matches) != 1:
                raise AlphaError('scope_denied', 403)
            self.lesson = matches[0]
            self.row = OwnedLessonProgress.objects.select_for_update().filter(learner=self.learner,
                lesson_id=self.lesson.lesson_id, lesson_version=self.lesson.version).first()
            if self._requested_progress is not None and (self.row is None or self.row.pk != self.progress_id):
                from .service import AlphaError
                raise AlphaError('progress_not_found', 404)
            if self.row is not None:
                self.progress_id = self.row.pk
            self._authorize()
            self._entered = True
            try:
                yield
                self.learner.refresh_from_db()
                self.auth_session.refresh_from_db()
                self._authorize()
            finally:
                self._entered = False

    def scope(self, session_id, lesson):
        self._owned_check()
        # Facts are locked and authorized at entry; recheck the time fence without
        # repeating the entire permission graph for every replayed command.
        from .service import AlphaError
        now = datetime.now(timezone.utc)
        if self.auth_session.expire_date <= now:
            raise AlphaError('authentication_required', 401)
        if self.row is not None and self.row.expires_at <= now:
            raise AlphaError('expired_session', 410)
        if lesson != self.lesson or (self.row is not None and session_id != self.row.core_session_id):
            raise ValueError('Owned session mismatch')
        from modules.tutoring.state_machine import TutorScope
        return TutorScope(tenant_id='tenant.' + self.learner.tenant_id.hex,
            learner_id='learner.' + self.learner.pk.hex, edition_id=lesson.edition_id,
            edition_version=lesson.version, role='learner', purpose='tutoring', actor_active=True,
            member_active=True, tenant_matches=True, learner_active=True, relationship_valid=True,
            consent_valid=True, enrollment_valid=True, entitlement_valid=True, course_active=True, edition_active=True)

    def current(self):
        self._owned_check()
        self._authorize()
        if self.row is None:
            return None
        from .checkpoint import decode_snapshot
        raw = json.loads(bytes(self.row.payload))
        if raw.get('deadline') != self.row.expires_at.isoformat():
            raise ValueError('Owned deadline mismatch')
        session = decode_snapshot(bytes(self.row.payload), cookie_hash=self._binding(),
                                  now=datetime.now(timezone.utc), monotonic_now=monotonic())
        if session.lesson != self.lesson or session.core is None or session.core.session_id != self.row.core_session_id:
            raise ValueError('Owned snapshot mismatch')
        return session

    def get(self, handle):
        self._owned_check()
        if handle != self.handle:
            raise ValueError('Owned selector mismatch')
        return self.current()

    def put(self, handle, session):
        self._owned_check()
        self._authorize()
        if handle != self.handle or session.lesson != self.lesson or session.core is None:
            raise ValueError('Owned session mismatch')
        from .models import OwnedLessonProgress
        from .checkpoint import encode_snapshot
        if self.row is None:
            remaining = session.expires_at - monotonic()
            if not math.isfinite(remaining) or not 0 < remaining <= 1800 or self.count() >= 20:
                raise ValueError('Owned capacity or expiry')
            self.row = OwnedLessonProgress(id=self.progress_id, learner=self.learner, resource=self.resource,
                lesson_id=self.lesson.lesson_id, lesson_version=self.lesson.version,
                authorization_generation=self.learner.authorization_generation,
                core_session_id=session.core.session_id,
                expires_at=datetime.now(timezone.utc) + timedelta(seconds=remaining))
        if (session.core.session_id != self.row.core_session_id
                or session.core.tenant_id != 'tenant.' + self.learner.tenant_id.hex
                or session.core.learner_id != 'learner.' + self.learner.pk.hex
                or session.core.edition_id != self.lesson.edition_id
                or session.core.edition_version != self.lesson.version):
            raise ValueError('Owned session mismatch')
        payload = encode_snapshot(session, cookie_hash=self._binding(), deadline=self.row.expires_at)
        self.row.payload = payload
        self.row.save()

    def delete(self, handle):
        raise ValueError('Owned attempts cannot be deleted')

    def prune(self, _now):
        self._owned_check()  # Terminal attempts remain authoritative history.

    def count(self):
        self._owned_check()
        from .models import OwnedLessonProgress
        return OwnedLessonProgress.objects.count()
