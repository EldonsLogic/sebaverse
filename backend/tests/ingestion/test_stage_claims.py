"""Portable broker sequencing only; real durable ledger proof is PostgreSQL."""
from unittest.mock import Mock
from uuid import uuid4

import pytest

from .test_dispatch_fence import broker


def test_scanner_claim_precedes_source_read_and_parser_claim_precedes_invocation(broker, monkeypatch):
    read = broker.store.read
    parse = broker.parser.parse.side_effect

    def checked_read(*args, **kwargs):
        assert [claim.stage for claim in broker.claims] == ['scanner']
        broker.scanner.scan.assert_not_called()
        return read(*args, **kwargs)

    def checked_parse(*args, **kwargs):
        assert [claim.stage for claim in broker.claims] == ['scanner', 'parser']
        assert broker.claims[0].owner_id == broker.claims[1].owner_id
        assert broker.claims[0].dispatch_id == broker.claims[1].dispatch_id
        return parse(*args, **kwargs)

    monkeypatch.setattr(broker.store, 'read', checked_read)
    broker.parser.parse.side_effect = checked_parse
    assert broker.run().status == 'needs_review'
    broker.scanner_claim.assert_called_once()
    broker.parser_claim.assert_called_once()


def test_scanner_claim_failure_prevents_all_adapter_and_source_io(broker, monkeypatch):
    broker.scanner_claim.side_effect = RuntimeError('authored claim insert failure')
    read = Mock()
    monkeypatch.setattr(broker.store, 'read', read)
    with pytest.raises(RuntimeError):
        broker.run()
    read.assert_not_called()
    broker.scanner.scan.assert_not_called()
    broker.parser_claim.assert_not_called()
    broker.parser.parse.assert_not_called()


def test_parser_claim_failure_prevents_parser_invocation(broker):
    broker.parser_claim.side_effect = RuntimeError('authored parser claim rejection')
    assert broker.run().status == 'quarantined'
    broker.scanner.scan.assert_called_once()
    broker.parser.parse.assert_not_called()
    assert [claim.stage for claim in broker.claims] == ['scanner']


@pytest.mark.parametrize('failure', ['source', 'scan', 'parser', 'cancel'])
def test_failure_keeps_portable_invocation_claims(broker, monkeypatch, failure):
    if failure == 'source':
        monkeypatch.setattr(broker.store, 'read', Mock(side_effect=OSError('authored read failure')))
    elif failure == 'scan':
        broker.scanner.scan.side_effect = TimeoutError('authored scan failure')
    elif failure == 'parser':
        broker.parser.parse.side_effect = ValueError('authored parser failure')
    else:
        broker.parser.parse.side_effect = KeyboardInterrupt
    if failure == 'cancel':
        with pytest.raises(KeyboardInterrupt):
            broker.run()
    else:
        assert broker.run().status == 'quarantined'
    assert [claim.stage for claim in broker.claims] == (
        ['scanner'] if failure in {'source', 'scan'} else ['scanner', 'parser'])


@pytest.fixture
def helper_ledger(monkeypatch):
    """Check helper binding logic only; this manager proves no DB semantics."""
    from copy import deepcopy
    from types import SimpleNamespace
    from uuid import uuid4
    from modules.ingestion import stage_claims

    rows = []
    def create(**values):
        row = SimpleNamespace(**deepcopy(values))
        rows.append(row)
        return row
    def find(**values):
        return SimpleNamespace(exists=lambda: any(
            all(getattr(row, field) == value for field, value in values.items()) for row in rows))
    manager = Mock()
    manager.create.side_effect = create
    manager.filter.side_effect = find
    monkeypatch.setattr(stage_claims.DispatchStageClaim, 'objects', manager)
    upload = SimpleNamespace(
        id=uuid4(), actor_id=uuid4(), dispatch_id=uuid4(), resource_id=uuid4(), quota_id=1,
        generation=1, authorization_generation=2, source_sha256='a' * 64,
        media_type='application/pdf', declared_bytes=20, stored_bytes=20,
        scope={'learner': str(uuid4()), 'purpose': 'tutoring'},
    )
    owner = uuid4()
    scanner = stage_claims.record_scanner_claim(upload, owner, 'fixture-scanner.v1')
    return SimpleNamespace(module=stage_claims, rows=rows, manager=manager,
                           upload=upload, scanner=scanner, owner=owner)


def test_helper_keeps_server_snapshot_separate_from_mutable_upload_scope(helper_ledger):
    case = helper_ledger
    case.upload.scope['purpose'] = 'other'
    assert case.scanner.scope['purpose'] == 'tutoring'
    with pytest.raises(case.module.ClaimDenied):
        case.module.record_parser_claim(case.upload, case.scanner, 'fixture-parser.v1')
    assert len(case.rows) == 1


@pytest.mark.parametrize('field,value', [
    ('actor_id', uuid4()),
    ('generation', 2), ('authorization_generation', 3), ('quota_id', 2),
    ('source_sha256', 'b' * 64), ('media_type', 'image/png'),
    ('declared_bytes', 21), ('stored_bytes', 21),
    ('scope', {'learner': 'different', 'purpose': 'tutoring'}),
])
def test_helper_denies_changed_current_binding_without_parser_insert(helper_ledger, field, value):
    case = helper_ledger
    setattr(case.upload, field, value)
    with pytest.raises(case.module.ClaimDenied):
        case.module.record_parser_claim(case.upload, case.scanner, 'fixture-parser.v1')
    assert len(case.rows) == 1


@pytest.mark.parametrize('mutation', ['owner', 'asset', 'missing'])
def test_helper_requires_matching_persisted_scanner_ancestry(helper_ledger, mutation):
    from copy import deepcopy
    from uuid import uuid4
    case = helper_ledger
    supplied = deepcopy(case.scanner)
    if mutation == 'owner':
        case.rows[0].owner_id = uuid4()
    elif mutation == 'asset':
        case.rows[0].asset_id = 'fixture-other-scanner.v1'
    else:
        case.rows.clear()
    with pytest.raises(case.module.ClaimDenied):
        case.module.record_parser_claim(case.upload, supplied, 'fixture-parser.v1')
    assert all(row.stage == 'scanner' for row in case.rows)


def test_helper_parser_retains_scanner_owner_and_server_binding(helper_ledger):
    case = helper_ledger
    parser = case.module.record_parser_claim(case.upload, case.scanner, 'fixture-parser.v1')
    assert parser.owner_id == case.owner
    assert parser.dispatch_id == case.upload.dispatch_id
    assert parser.upload_id == case.upload.id
    assert parser.actor_id == case.upload.actor_id
    assert parser.scope == case.upload.scope
    assert parser.stage == 'parser' and parser.asset_id == 'fixture-parser.v1'
