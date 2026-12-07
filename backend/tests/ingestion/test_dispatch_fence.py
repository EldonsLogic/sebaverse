"""Exercise broker dispatch with authored adapters and no database connection."""

import hashlib
import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from modules.ingestion import service
from modules.ingestion.storage import PrivateObjects
from tests.ingestion.legacy_runner import legacy_process
from tests.ingestion.scan_result_fixture import (
    DEFINITIONS, SCAN_ARGS, grant_result_key, image_row_fields, signed_result)


@pytest.fixture
def broker(tmp_path, monkeypatch):
    data = b"%PDF-authored dispatch fixture"
    actor = SimpleNamespace(pk=uuid4(), is_authenticated=True, is_active=True)
    resource = SimpleNamespace(
        learner_id=uuid4(), course_id=uuid4(), edition_id="fixture.edition",
        edition_version=1, purpose="tutoring", kind="file",
        learner=SimpleNamespace(authorization_generation=1),
    )
    row = SimpleNamespace(
        id=uuid4(), actor=actor, actor_id=actor.pk, resource_id=uuid4(), quota_id=1,
        scope=service.scope(resource), authorization_generation=1,
        source_sha256=hashlib.sha256(data).hexdigest(), media_type="application/pdf",
        status="quarantined", generation=1, dispatch_id=None, attempts=0,
        declared_bytes=len(data), writer_active=False, writer_binding=None, stored_bytes=len(data), manifest_bytes=0, held_bytes=0,
        manifest_reserved_bytes=0, manifest_binding=None, manifest_writer_active=False, purge_confirmed=False,
    )
    quota = SimpleNamespace(limit_bytes=10000, used_bytes=len(data), reserved_bytes=0, save=Mock())

    def read_upload():
        upload = SimpleNamespace(**vars(row))

        def save(*, update_fields=None):
            fields = (key for key in vars(upload) if key != "save") if update_fields is None else update_fields
            vars(row).update({key: getattr(upload, key) for key in fields})

        upload.save = save
        return upload

    authorization = Mock(return_value=resource)
    monkeypatch.setattr(service.transaction, "atomic", nullcontext)
    monkeypatch.setattr(service.transaction, "get_autocommit", lambda: True)
    monkeypatch.setattr(service, "locked", lambda upload_id: (quota, read_upload()))
    monkeypatch.setattr(service, "authorized_resource", authorization)

    # Portable sequencing fixture only. Durable uniqueness, rollback and replay
    # are exercised with the real helpers/ORM in postgres_probe.py.
    claims = []
    scanner_claim = Mock(side_effect=lambda upload, owner, asset: claims.append(
        SimpleNamespace(dispatch_id=upload.dispatch_id, actor_id=upload.actor_id, owner_id=owner, asset_id=asset, stored_bytes=upload.stored_bytes, stage="scanner")) or claims[-1])
    parser_claim = Mock(side_effect=lambda upload, scanner, asset: claims.append(
        SimpleNamespace(dispatch_id=upload.dispatch_id, actor_id=upload.actor_id, owner_id=scanner.owner_id, asset_id=asset, stage="parser")) or claims[-1])
    monkeypatch.setattr(service, "record_scanner_claim", scanner_claim)
    monkeypatch.setattr(service, "record_parser_claim", parser_claim)

    store = PrivateObjects(tmp_path / "private")
    store.put(str(row.id), [data], len(data))
    scanner = Mock(asset_id="fixture-scanner.v1")
    scanner_id = scanner.asset_id
    bindings = []

    def sign(binding, **overrides):
        # Stands in for a controller-signed result for exactly the dispatch facts the broker handed over.
        return signed_result(binding, scanner_id, **overrides)

    def scan(_source, binding):
        bindings.append(dict(binding))
        return sign(binding)

    scanner.scan.side_effect = scan
    grant_result_key(monkeypatch, service, scanner_id)
    parser = Mock(asset_id="fixture-parser.v1")

    def result_for(source, expected):
        return {**expected, "page_count": 1, "quality": "needs_review",
                "blocks": [{"page": 1, "anchor": "p1.b1", "text": source.decode()}]}

    parser.parse.side_effect = result_for
    assets = service.RuntimeAssets(tuple(
        {"kind": kind, "id": adapter.asset_id, "reviewed": True,
         "scope": "authored_fixture_only", "source_hashes": [row.source_sha256],
         "definitions_sha256": DEFINITIONS, "scan_args_sha256": SCAN_ARGS, **image_row_fields()}
        for kind, adapter in [("scanner", scanner), ("parser", parser)]
    ))
    monkeypatch.setattr(service, "RUNTIME_ASSETS", assets)
    return SimpleNamespace(
        actor=actor, row=row, resource=resource, quota=quota, authorization=authorization,
        scanner=scanner, parser=parser, store=store, result_for=result_for, sign=sign, bindings=bindings,
        claims=claims, scanner_claim=scanner_claim, parser_claim=parser_claim,
        run=lambda: legacy_process(row.id, store, scanner, parser),
        manifest=store.path(str(row.id), "manifest"),
    )


def test_clean_scan_after_withdrawal_never_dispatches_parser(broker):
    def withdraw_during_scan(_source, binding):
        service.withdraw(broker.actor, broker.row.id, broker.store)
        return broker.sign(binding)

    broker.scanner.scan.side_effect = withdraw_during_scan
    assert broker.run().status == "deleted"
    broker.parser.parse.assert_not_called()
    assert broker.quota.used_bytes == 0
    assert not broker.manifest.exists()


@pytest.mark.parametrize("access_change", ["revoked", "withdrawn_then_regranted"])
def test_clean_scan_cannot_dispatch_after_authorization_changes(broker, access_change):
    def change_access_during_scan(_source, binding):
        if access_change == "revoked":
            broker.authorization.return_value = None
        else:
            # Live grants can be valid again while the original dispatch is stale.
            broker.resource.learner.authorization_generation += 1
        return broker.sign(binding)

    broker.scanner.scan.side_effect = change_access_during_scan
    assert broker.run().status == "withdrawn"
    assert broker.row.generation == 2
    broker.parser.parse.assert_not_called()
    assert not broker.manifest.exists()


@pytest.mark.parametrize("superseded_during", ["scan", "parse"])
def test_old_dispatch_leaves_newer_processing_owner_untouched(broker, superseded_during):
    replacement_dispatch = uuid4()

    def supersede():
        broker.row.dispatch_id = replacement_dispatch
        broker.row.generation += 1

    def supersede_during_scan(_source, binding):
        supersede()
        return broker.sign(binding)

    def supersede_during_parse(source, expected):
        supersede()
        return broker.result_for(source, expected)

    if superseded_during == "scan":
        broker.scanner.scan.side_effect = supersede_during_scan
    else:
        broker.parser.parse.side_effect = supersede_during_parse
    current = broker.run()
    assert current.status == "processing"
    assert current.dispatch_id == replacement_dispatch
    assert current.generation == 2
    if superseded_during == "scan":
        broker.parser.parse.assert_not_called()
    assert not broker.manifest.exists()


def test_parser_cannot_redefine_its_expected_provenance(broker):
    def forge_dispatch(source, expected):
        expected["dispatch_id"] = str(uuid4())
        return broker.result_for(source, expected)

    broker.parser.parse.side_effect = forge_dispatch
    current = broker.run()
    assert current.status == "quarantined"
    assert current.failure_code == "scan_or_parse_failed"
    assert broker.quota.used_bytes == broker.row.stored_bytes
    assert not broker.manifest.exists()


def test_unchanged_authorized_dispatch_stores_scoped_result_for_review(broker):
    current = broker.run()
    broker.scanner.scan.assert_called_once()
    broker.parser.parse.assert_called_once()
    assert current.status == "needs_review"
    assert not broker.manifest.exists()
    output = json.loads(broker.store.read_bound_manifest(current.manifest_binding))
    assert output["dispatch_id"] == str(current.dispatch_id)
    assert output["generation"] == current.generation
    assert output["quality"] == "needs_review"
    assert broker.quota.used_bytes == broker.row.stored_bytes + current.manifest_bytes


def test_recorded_asset_ids_match_reviewed_dispatch_after_callback_mutation(broker):
    scanner_id, parser_id = broker.scanner.asset_id, broker.parser.asset_id

    def scan(source, binding):
        broker.scanner.asset_id = "unreviewed-scanner"
        return broker.sign(binding)

    def parse(source, expected):
        broker.parser.asset_id = "unreviewed-parser"
        return broker.result_for(source, expected)

    broker.scanner.scan.side_effect = scan
    broker.parser.parse.side_effect = parse
    current = broker.run()
    assert current.status == "needs_review"
    assert (current.scan_id, current.parser_id) == (scanner_id, parser_id)
    assert not broker.manifest.exists()
    assert json.loads(broker.store.read_bound_manifest(current.manifest_binding))["parser_id"] == parser_id


@pytest.mark.parametrize("parser_failed", [False, True])
def test_parser_already_running_when_access_is_revoked_cannot_advance(broker, parser_failed):
    def revoke_during_parse(source, expected):
        broker.authorization.return_value = None
        if parser_failed:
            raise ValueError("fixture parser failure")
        return broker.result_for(source, expected)

    broker.parser.parse.side_effect = revoke_during_parse
    current = broker.run()
    broker.parser.parse.assert_called_once()
    assert current.status == "withdrawn"
    assert current.generation == 2
    assert not broker.manifest.exists()


def test_process_refuses_outer_transaction_before_dispatch(broker, monkeypatch):
    monkeypatch.setattr(service.transaction, "get_autocommit", lambda: False)
    with pytest.raises(service.Conflict):
        broker.run()
    assert broker.row.status == "quarantined" and broker.row.attempts == 0
    broker.scanner.scan.assert_not_called()
    broker.parser.parse.assert_not_called()
    assert not list(broker.store.root.glob(str(broker.row.id) + ".*manifest"))


def test_output_reservation_precedes_outside_transaction_write(broker, monkeypatch):
    from contextlib import contextmanager
    active = 0
    wrote = []
    original_writer = broker.store.manifest_writer

    @contextmanager
    def atomic():
        nonlocal active
        active += 1
        try:
            yield
        finally:
            active -= 1

    @contextmanager
    def writer(object_id):
        with original_writer(object_id) as guard:
            class Proxy:
                binding = guard.binding

                def put(self, data):
                    assert active == 0
                    assert broker.row.manifest_binding is not None
                    assert broker.row.manifest_writer_active is True
                    assert broker.row.manifest_reserved_bytes == len(data)
                    assert broker.quota.reserved_bytes == len(data)
                    wrote.append(len(data))
                    return guard.put(data)
            yield Proxy()

    monkeypatch.setattr(service.transaction, "atomic", atomic)
    monkeypatch.setattr(broker.store, "manifest_writer", writer)
    current = broker.run()
    assert wrote == [current.manifest_bytes]
    assert current.status == "needs_review"
    assert current.manifest_reserved_bytes == broker.quota.reserved_bytes == 0
    assert current.manifest_writer_active is False


def test_failed_manifest_keeps_obligation_until_closed_durable_withdrawal(broker, monkeypatch):
    from contextlib import contextmanager
    original_writer = broker.store.manifest_writer

    @contextmanager
    def writer(object_id):
        with original_writer(object_id) as guard:
            class Proxy:
                binding = guard.binding

                def put(self, _data):
                    raise OSError("authored failure: no output was created")
            yield Proxy()

    monkeypatch.setattr(broker.store, "manifest_writer", writer)
    failed = broker.run()
    assert failed.status == "failed"
    assert failed.manifest_reserved_bytes > 0 and failed.manifest_writer_active is True
    assert failed.manifest_binding is not None
    assert broker.quota.used_bytes == failed.stored_bytes
    assert broker.quota.reserved_bytes == failed.manifest_reserved_bytes
    with pytest.raises(service.Conflict):
        broker.run()
    broker.parser.parse.assert_called_once()
    assert service.withdraw(broker.actor, broker.row.id, broker.store).status == "deleted"
    assert broker.quota.used_bytes == broker.quota.reserved_bytes == 0
    assert broker.row.manifest_binding is None and broker.row.purge_confirmed
    service.withdraw(broker.actor, broker.row.id, broker.store)
    assert broker.quota.used_bytes == broker.quota.reserved_bytes == 0


# --- DEV-010 P3: only a controller-signed result envelope bound to this dispatch clears the scan ---------------

from tests.ingestion import scan_result_fixture as scan_results  # noqa: E402


def _assert_scan_failure_state(broker, *, attempts=1):
    """The existing scan-failure state: no parser claim or call, no manifest obligation, quota unchanged."""
    broker.parser.parse.assert_not_called()
    broker.parser_claim.assert_not_called()
    row = broker.row
    assert (row.status, row.failure_code, row.attempts) == ("quarantined", "scan_or_parse_failed", attempts)
    assert row.manifest_binding is None and row.manifest_reserved_bytes == 0 and not row.manifest_writer_active
    assert broker.quota.reserved_bytes == 0 and broker.quota.used_bytes == row.stored_bytes
    assert [claim.stage for claim in broker.claims] == ["scanner"] * attempts
    assert not broker.manifest.exists()


@pytest.mark.parametrize("case", scan_results.BAD_CASES)
def test_scan_result_must_be_controller_signed_for_this_dispatch(broker, case):
    def scan(_source, binding):
        return scan_results.bad_results(binding, broker.scanner.asset_id)[case]

    broker.scanner.scan.side_effect = scan
    broker.run()
    _assert_scan_failure_state(broker)


def test_scanner_receives_a_copy_of_exactly_the_dispatch_facts(broker):
    def scan(_source, binding):
        good = broker.sign(binding)
        binding["dispatch_id"] = "99999999-9999-4999-8999-999999999999"
        binding["byte_count"] += 1
        return good

    broker.scanner.scan.side_effect = scan
    assert broker.run().status == "needs_review"
    call = broker.scanner.scan.call_args
    assert set(call.args[1]) == {"dispatch_id", "source_sha256", "byte_count"}
    assert broker.row.dispatch_id is not None and str(broker.row.dispatch_id) != call.args[1]["dispatch_id"]


@pytest.mark.parametrize("missing", ["key", "registry_row", "both"])
def test_valid_envelope_is_refused_without_server_key_or_registry_row(broker, monkeypatch, missing):
    if missing in ("key", "both"):
        monkeypatch.setattr(service, "SCAN_RESULT_KEYS", scan_results.MappingProxyType({}))
    if missing in ("registry_row", "both"):
        # Parser row only: scanner permits() fails -> scanner_unavailable before dispatch, so drop digests instead.
        rows = tuple({**row, "definitions_sha256": None} if row["kind"] == "scanner" else row
                     for row in service.RUNTIME_ASSETS.records)
        monkeypatch.setattr(service, "RUNTIME_ASSETS", service.RuntimeAssets(rows))
    broker.run()
    _assert_scan_failure_state(broker)


def test_key_for_another_scanner_does_not_verify(broker, monkeypatch):
    # Same key material, filed for another scanner: the broker's scanner id selects no entry.
    monkeypatch.setattr(service, "SCAN_RESULT_KEYS", scan_results.keyring(scan_results.result_entry("other-scanner.v1")))
    broker.run()
    _assert_scan_failure_state(broker)


@pytest.mark.parametrize("state", ["unconfigured_environment", "other_environment", "revoked", "expired"])
def test_valid_envelope_is_refused_under_unusable_key_state(broker, monkeypatch, state):
    # AUTH-048 S1: each keyring refusal leaves the upload quarantined like any other scan failure.
    entry = next(iter(service.SCAN_RESULT_KEYS.values()))
    if state == "unconfigured_environment":
        monkeypatch.setattr(service, "SCAN_RESULT_KEY_ENVIRONMENT", None)
    elif state == "other_environment":
        monkeypatch.setattr(service, "SCAN_RESULT_KEY_ENVIRONMENT", "production")
    else:
        changed = scan_results.result_entry(
            entry.scanner_id, material=entry.material,
            status="revoked" if state == "revoked" else "active", not_after=1 if state == "expired" else entry.not_after)
        monkeypatch.setattr(service, "SCAN_RESULT_KEYS", scan_results.keyring(changed))
    broker.run()
    _assert_scan_failure_state(broker)


def test_envelope_from_previous_dispatch_is_refused_and_fresh_one_accepted(broker):
    kept = []

    def first(_source, binding):
        kept.append(broker.sign(binding))
        raise TimeoutError("authored scan failure after signing")

    broker.scanner.scan.side_effect = first
    broker.run()
    _assert_scan_failure_state(broker, attempts=1)

    # Same envelope replayed into the next dispatch of the same upload, source and scanner.
    broker.scanner.scan.side_effect = lambda _source, _binding: kept[0]
    broker.run()
    _assert_scan_failure_state(broker, attempts=2)
    assert kept[0]["payload"]["dispatch_id"] != str(broker.row.dispatch_id)

    # Positive control: a fresh envelope for the current dispatch clears.
    broker.scanner.scan.side_effect = lambda _source, binding: broker.sign(binding)
    assert broker.run().status == "needs_review"
    broker.parser.parse.assert_called_once()


def test_controller_attestation_end_to_end_through_broker(broker, monkeypatch, tmp_path):
    """Positive path: ScannerController.attest_scan_run output is the only thing the broker needs to clear."""
    from datetime import datetime, timedelta, timezone
    import time as _time

    from tests.ingestion import test_scanner_controller as ctl
    from workers.parser.scan_result_mapper import measure_definitions
    from workers.parser.scan_verdict import clamscan_args_digest
    from workers.parser.scanner_controller import ScanGrant, ScannerController

    scanner_id = ctl.SCANNER_ID_A
    broker.scanner.asset_id = scanner_id
    rows = tuple({**row, "id": scanner_id, "definitions_sha256": ctl.RULES_DIGEST_A,
                  "scan_args_sha256": clamscan_args_digest(ctl.ARGV), **ctl.IMAGE_ROW_FIELDS}
                 if row["kind"] == "scanner" else row
                 for row in service.RUNTIME_ASSETS.records)
    monkeypatch.setattr(service, "RUNTIME_ASSETS", service.RuntimeAssets(rows))
    scan_results.grant_result_key(monkeypatch, service, scanner_id, ctl.RESULT_KEY_A)
    controller = ScannerController(supervisor_epoch=ctl.EPOCH_1, definitions_expected=ctl.PIN,
                                   image_pin=ctl.IMAGE_PIN)
    issued = datetime.fromtimestamp(int(_time.time()), timezone.utc)
    issued_ns = _time.monotonic_ns()
    created = (issued - timedelta(seconds=5)).isoformat()
    snap = measure_definitions(ctl.SIGS, scan_path="/sigs", created_at=created)
    results = []

    def scan(source, binding):
        grant = ScanGrant(
            supervisor_epoch=ctl.EPOCH_1, expected=ctl._make_expected(source, dispatch_id=binding["dispatch_id"]),
            source_identity=ctl._make_source_identity(source), registry=ctl._make_registry(),
            expected_rules_digest=ctl.RULES_DIGEST_A,
            deadline=ctl._make_deadline(issued_at=issued, issued_monotonic_ns=issued_ns),
            job_expires_at=issued + timedelta(seconds=50), scan_expires_at=issued + timedelta(seconds=45),
        )
        signed = controller.attest_scan_run(
            supervisor_epoch=ctl.EPOCH_1, grant=grant, scan_key=ctl.SCAN_KEY_A, result_key=ctl.RESULT_KEY_A,
            source_reader=lambda: source,
            scan_run_runner=lambda inv: ctl._record(source, inv, definitions_before=snap, definitions_after=snap),
            now_before=issued + timedelta(seconds=1), now_before_monotonic_ns=issued_ns + ctl.SECOND_NS,
            now_after=issued + timedelta(seconds=2), now_after_monotonic_ns=issued_ns + 2 * ctl.SECOND_NS,
        )
        results.append(signed)
        return signed.as_result_envelope_dict()

    broker.scanner.scan.side_effect = scan
    current = broker.run()
    assert current.status == "needs_review" and current.scan_id == scanner_id
    payload = results[0].result_envelope["payload"]
    assert payload["dispatch_id"] == str(current.dispatch_id)
    assert payload["invocation_id"] == results[0].invocation_id
    broker.parser.parse.assert_called_once()
