"""Derive live scope from persisted records; never accept role/paid/consent claims."""
from dataclasses import dataclass
from datetime import datetime, timezone as dt_timezone
from typing import Any

from django.utils import timezone
from modules.identity.models import Membership, GuardianRelationship
from modules.identity.consent_policy import qualifying_consents
from .models import ScopedResource, Enrollment, Entitlement, TeacherAssignment
from .policy import Scope, allowed


@dataclass(frozen=True)
class AuthorityWitnesses:
    resource: ScopedResource
    consent_id: Any
    consent_expires_at: datetime
    entitlement_id: Any
    entitlement_expires_at: datetime
    checked_at: datetime

    @property
    def authority_cutoff(self) -> datetime:
        return min(self.consent_expires_at, self.entitlement_expires_at)


def authorized_witnesses(
    actor,
    resource_id,
    *,
    now=None,
    pinned_consent_id=None,
    pinned_entitlement_id=None,
) -> AuthorityWitnesses | None:
    if not actor.is_authenticated or not actor.is_active:
        return None
    resource = ScopedResource.objects.select_related('learner__tenant', 'learner__actor', 'course__tenant').filter(pk=resource_id).first()
    if resource is None:
        return None
    learner, course = resource.learner, resource.course
    now = timezone.now() if now is None else now
    now_utc = now.astimezone(dt_timezone.utc)
    member = Membership.objects.filter(actor_id=actor.pk, tenant_id=learner.tenant_id, active=True, actor__is_active=True).first()
    role = member.role if member else ''
    relationship = False
    if role == 'learner':
        relationship = learner.actor_id == actor.pk
    elif role == 'guardian':
        relationship = GuardianRelationship.objects.filter(guardian_id=actor.pk, learner=learner,
            verified_at__lte=now, revoked_at__isnull=True).exclude(verification_ref='').exists()
    elif role == 'teacher':
        relationship = TeacherAssignment.objects.filter(actor_id=actor.pk, learner=learner, course=course, active=True).exists()
    consents = qualifying_consents(learner, resource.purpose, now)
    # A guardian may not borrow another guardian's consent to their own reporting.
    if role == 'guardian':
        consents = consents.filter(relationship__guardian_id=actor.pk)
    if pinned_consent_id is not None:
        consents = consents.filter(pk=pinned_consent_id)
    consent = consents.order_by('-expires_at', 'pk').first()
    consent_valid = consent is not None
    enrollment = Enrollment.objects.filter(learner=learner, course=course, active=True).first()
    entitlement = None
    if enrollment is not None:
        entitlements = Entitlement.objects.filter(enrollment=enrollment,
            purpose=resource.purpose, starts_at__lte=now, expires_at__gt=now,
            revoked_at__isnull=True, remaining_units__gt=0)
        if pinned_entitlement_id is not None:
            entitlements = entitlements.filter(pk=pinned_entitlement_id)
        entitlement = entitlements.order_by('-expires_at', 'pk').first()
    entitlement_valid = entitlement is not None
    facts = Scope(actor_active=actor.is_active, member_active=member is not None, role=role,
        tenant_matches=(learner.tenant_id == course.tenant_id and learner.tenant.active and course.tenant.active),
        learner_active=learner.active and learner.actor.is_active, relationship_valid=relationship,
        consent_valid=consent_valid, enrollment_valid=enrollment is not None,
        entitlement_valid=entitlement_valid, course_active=course.active, edition_active=course.edition_active,
        resource_active=resource.active, version_matches=(resource.edition_id == course.edition_id and
            resource.edition_version == course.edition_version), purpose=resource.purpose, kind=resource.kind)
    if not allowed(facts) or consent is None or entitlement is None:
        return None
    return AuthorityWitnesses(
        resource=resource,
        consent_id=consent.pk,
        consent_expires_at=consent.expires_at.astimezone(dt_timezone.utc),
        entitlement_id=entitlement.pk,
        entitlement_expires_at=entitlement.expires_at.astimezone(dt_timezone.utc),
        checked_at=now_utc,
    )


def authorized_resource(actor, resource_id):
    witnesses = authorized_witnesses(actor, resource_id)
    return witnesses.resource if witnesses is not None else None
