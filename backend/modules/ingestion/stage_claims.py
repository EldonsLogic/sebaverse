"""Durable broker attempt accounting under the caller's lifecycle locks."""

from copy import deepcopy

from .contracts import canonical
from .models import DispatchStageClaim


class ClaimDenied(ValueError):
    pass


def _claim_binding(upload):
    return {
        'dispatch_id': upload.dispatch_id,
        'upload_id': upload.id,
        'actor_id': upload.actor_id,
        'resource_id': upload.resource_id,
        'quota_id': upload.quota_id,
        'generation': upload.generation,
        'authorization_generation': upload.authorization_generation,
        'source_sha256': upload.source_sha256,
        'media_type': upload.media_type,
        'declared_bytes': upload.declared_bytes,
        'stored_bytes': upload.stored_bytes,
        'scope': deepcopy(upload.scope),
    }


def record_scanner_claim(upload, owner_id, asset_id):
    return DispatchStageClaim.objects.create(
        stage=DispatchStageClaim.Stage.SCANNER, owner_id=owner_id, asset_id=asset_id,
        **_claim_binding(upload),
    )


def record_parser_claim(upload, scanner_claim, asset_id):
    binding = _claim_binding(upload)
    if (scanner_claim.stage != DispatchStageClaim.Stage.SCANNER
            or any(getattr(scanner_claim, field) != value for field, value in binding.items() if field != 'scope')
            or canonical(scanner_claim.scope) != canonical(binding['scope'])
            or not DispatchStageClaim.objects.filter(
                stage=DispatchStageClaim.Stage.SCANNER, owner_id=scanner_claim.owner_id,
                asset_id=scanner_claim.asset_id, **binding,
            ).exists()):
        raise ClaimDenied('Scanner attempt does not match the current dispatch')
    return DispatchStageClaim.objects.create(
        stage=DispatchStageClaim.Stage.PARSER, owner_id=scanner_claim.owner_id, asset_id=asset_id,
        **binding,
    )
