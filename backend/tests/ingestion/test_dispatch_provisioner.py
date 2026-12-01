"""Adversarial unit tests for the per-dispatch key provisioner and peer/registry binding."""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import threading

import pytest

from workers.parser.digital_pdf import PARSER_ID, _same_signing_key
from workers.parser.dispatch_deadline import DispatchDeadline
from workers.parser.dispatch_provisioner import (
    REASON_CODES,
    DispatchProvisioner,
    KeyDelivery,
    PeerIdentity,
    ProvisionerError,
    RegistryBinding,
)


ISSUED_AT = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
ISSUED_MONOTONIC_NS = 5_000_000_000
SECOND_NS = 1_000_000_000

EPOCH_1 = 1
EPOCH_2 = 2

DISPATCH_A = "dispatch-alpha-001"
DISPATCH_B = "dispatch-beta-002"
DISPATCH_C = "dispatch-gamma-003"
DISPATCH_D = "dispatch-delta-004"

SCOPE_A = "a" * 64
SCOPE_B = "b" * 64
SCOPE_C = "c" * 64

REG_ID_A = "registry-alpha-v1"
REG_ID_B = "registry-beta-v1"
REG_ID_UNKNOWN = "registry-unknown-v9"

SCANNER_ID_A = "authored-provisioner-scanner.v1"
SCANNER_ID_B = "authored-provisioner-scanner.v2"
POLICY_REV_A = "policy-2026-12-01-r1"
POLICY_REV_B = "policy-2026-12-01-r2"

BROKER_ENDPOINT = "uds://sebaverse/broker-primary-01"
LAUNCHER_ENDPOINT = "uds://sebaverse/launcher-primary-01"
SCANNER_ENDPOINT = "uds://sebaverse/scanner-controller-01"

BROKER_CRED = "1" * 64
LAUNCHER_CRED = "2" * 64
SCANNER_CRED = "3" * 64
WRONG_CRED = "9" * 64
WRONG_ENDPOINT = "uds://sebaverse/impostor-endpoint-99"

EXPECTED_REASON_CODES = frozenset(
    {
        "invalid_argument",
        "epoch_mismatch",
        "peer_mismatch",
        "unknown_registry",
        "registry_revoked",
        "duplicate_dispatch",
        "unknown_dispatch",
        "dispatch_fenced",
        "role_unauthorized",
        "already_delivered",
        "deadline_denied",
    }
)


class EvilStr(str):
    """Subclass of str to verify exact-type enforcement."""


class EvilInt(int):
    """Subclass of int to verify exact-type enforcement."""


class EvilBytes(bytes):
    """Subclass of bytes to verify exact-type enforcement."""


class EvilDatetime(datetime):
    """Subclass of datetime to verify exact-type enforcement."""


class EvilDeadline(DispatchDeadline):
    """Subclass of DispatchDeadline to verify exact-type enforcement."""


class EvilPeerIdentity(PeerIdentity):
    """Subclass of PeerIdentity to verify exact-type enforcement."""


class EvilRegistryBinding(RegistryBinding):
    """Subclass of RegistryBinding to verify exact-type enforcement."""


def wall(seconds: int) -> datetime:
    return ISSUED_AT + timedelta(seconds=seconds)


def monotonic(seconds: int) -> int:
    return ISSUED_MONOTONIC_NS + seconds * SECOND_NS


def issue_deadline(
    *,
    cutoff: datetime | None = None,
    at: datetime = ISSUED_AT,
    tick: int = ISSUED_MONOTONIC_NS,
) -> DispatchDeadline:
    return DispatchDeadline.issue(
        issued_at=at,
        issued_monotonic_ns=tick,
        authority_cutoff=wall(120) if cutoff is None else cutoff,
    )


def make_peers() -> tuple[PeerIdentity, PeerIdentity, PeerIdentity]:
    broker = PeerIdentity(
        role="broker",
        endpoint_id=BROKER_ENDPOINT,
        credential_digest=BROKER_CRED,
    )
    launcher = PeerIdentity(
        role="launcher",
        endpoint_id=LAUNCHER_ENDPOINT,
        credential_digest=LAUNCHER_CRED,
    )
    scanner = PeerIdentity(
        role="scanner_controller",
        endpoint_id=SCANNER_ENDPOINT,
        credential_digest=SCANNER_CRED,
    )
    return broker, launcher, scanner


def make_registries() -> tuple[RegistryBinding, RegistryBinding]:
    reg_a = RegistryBinding(
        registry_id=REG_ID_A,
        scanner_id=SCANNER_ID_A,
        parser_id=PARSER_ID,
        policy_revision=POLICY_REV_A,
    )
    reg_b = RegistryBinding(
        registry_id=REG_ID_B,
        scanner_id=SCANNER_ID_B,
        parser_id=PARSER_ID,
        policy_revision=POLICY_REV_B,
    )
    return reg_a, reg_b


def make_provisioner(
    *,
    epoch: int = EPOCH_1,
    single_registry: bool = False,
) -> tuple[
    DispatchProvisioner,
    tuple[PeerIdentity, PeerIdentity, PeerIdentity],
    tuple[RegistryBinding, ...],
]:
    peers = make_peers()
    reg_a, reg_b = make_registries()
    registries: tuple[RegistryBinding, ...] = (reg_a,) if single_registry else (reg_a, reg_b)
    provisioner = DispatchProvisioner(
        supervisor_epoch=epoch,
        peers=iter(peers),
        registries=iter(registries),
    )
    return provisioner, peers, registries


def provision_default(
    provisioner: DispatchProvisioner,
    *,
    epoch: int = EPOCH_1,
    dispatch_id: str = DISPATCH_A,
    scope_digest: str = SCOPE_A,
    registry_id: str = REG_ID_A,
    deadline: DispatchDeadline | None = None,
    job_expires_at: datetime | None = None,
    scan_expires_at: datetime | None = None,
    now: datetime | None = None,
    now_monotonic_ns: int | None = None,
) -> DispatchDeadline:
    dl = issue_deadline() if deadline is None else deadline
    provisioner.provision_dispatch(
        supervisor_epoch=epoch,
        dispatch_id=dispatch_id,
        scope_digest=scope_digest,
        registry_id=registry_id,
        deadline=dl,
        job_expires_at=wall(60) if job_expires_at is None else job_expires_at,
        scan_expires_at=wall(90) if scan_expires_at is None else scan_expires_at,
        now=wall(1) if now is None else now,
        now_monotonic_ns=monotonic(1) if now_monotonic_ns is None else now_monotonic_ns,
    )
    return dl


def assert_provisioner_error(
    exc_info: pytest.ExceptionInfo[ProvisionerError],
    expected_codes: str | set[str] | frozenset[str],
    *,
    secrets: tuple[str, ...] = (),
) -> ProvisionerError:
    err = exc_info.value
    assert isinstance(err, ProvisionerError)
    assert isinstance(err, ValueError)
    assert err.code in REASON_CODES
    if isinstance(expected_codes, str):
        assert err.code == expected_codes
    else:
        assert err.code in expected_codes
    assert err.__cause__ is None
    assert err.__context__ is None
    rendered = f"{err!s} {err!r}"
    default_secrets = (
        BROKER_CRED,
        LAUNCHER_CRED,
        SCANNER_CRED,
        WRONG_CRED,
        BROKER_ENDPOINT,
        LAUNCHER_ENDPOINT,
        SCANNER_ENDPOINT,
        WRONG_ENDPOINT,
        SCOPE_A,
        SCOPE_B,
        SCOPE_C,
    )
    for secret in (*default_secrets, *secrets):
        assert secret not in rendered
    return err


# ---------------------------------------------------------------------------
# Happy path & key independence
# ---------------------------------------------------------------------------


def test_reason_codes_match_contract() -> None:
    assert frozenset(REASON_CODES) == EXPECTED_REASON_CODES


def test_happy_path_provision_fetch_and_teardown() -> None:
    provisioner, (broker, launcher, scanner), _ = make_provisioner()
    provision_default(provisioner)

    assert provisioner.is_dispatch_fenced(DISPATCH_A) is False
    assert provisioner.are_keys_erased(DISPATCH_A) is False
    assert provisioner.is_registry_revoked(REG_ID_A) is False
    assert provisioner.is_peer_revoked("broker") is False
    assert provisioner.is_peer_revoked("launcher") is False
    assert provisioner.is_peer_revoked("scanner_controller") is False

    broker_job = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=broker,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )
    launcher_job = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=launcher,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
    )
    scanner_scan = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="scan",
        peer=scanner,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
    )
    broker_scan = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="scan",
        peer=broker,
        now=wall(5),
        now_monotonic_ns=monotonic(5),
    )

    for delivery, expected_key_role, expected_peer_role in (
        (broker_job, "job", "broker"),
        (launcher_job, "job", "launcher"),
        (scanner_scan, "scan", "scanner_controller"),
        (broker_scan, "scan", "broker"),
    ):
        assert type(delivery) is KeyDelivery
        assert delivery.dispatch_id == DISPATCH_A
        assert delivery.key_role == expected_key_role
        assert delivery.peer_role == expected_peer_role
        assert delivery.supervisor_epoch == EPOCH_1
        assert delivery.registry_id == REG_ID_A
        assert type(delivery.key_bytes) is bytes
        assert len(delivery.key_bytes) == 32
        assert type(delivery.remaining_ns) is int
        assert delivery.remaining_ns > 0

    assert broker_job.key_bytes == launcher_job.key_bytes
    assert scanner_scan.key_bytes == broker_scan.key_bytes
    assert broker_job.key_bytes != scanner_scan.key_bytes
    assert _same_signing_key(broker_job.key_bytes, scanner_scan.key_bytes) is False

    provisioner.teardown_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_A)
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is True
    assert provisioner.are_keys_erased(DISPATCH_A) is True

    # Teardown is idempotent.
    provisioner.teardown_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_A)
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is True
    assert provisioner.are_keys_erased(DISPATCH_A) is True


def test_independent_keys_across_dispatches() -> None:
    provisioner, (broker, launcher, scanner), _ = make_provisioner()
    provision_default(provisioner, dispatch_id=DISPATCH_A, scope_digest=SCOPE_A, now=wall(1), now_monotonic_ns=monotonic(1))
    provision_default(provisioner, dispatch_id=DISPATCH_B, scope_digest=SCOPE_B, now=wall(2), now_monotonic_ns=monotonic(2))

    job_a = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=launcher,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
    ).key_bytes
    scan_a = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="scan",
        peer=scanner,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
    ).key_bytes
    job_b = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_B,
        scope_digest=SCOPE_B,
        registry_id=REG_ID_A,
        key_role="job",
        peer=broker,
        now=wall(5),
        now_monotonic_ns=monotonic(5),
    ).key_bytes
    scan_b = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_B,
        scope_digest=SCOPE_B,
        registry_id=REG_ID_A,
        key_role="scan",
        peer=broker,
        now=wall(6),
        now_monotonic_ns=monotonic(6),
    ).key_bytes

    keys = [job_a, scan_a, job_b, scan_b]
    assert len(set(keys)) == 4
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            assert _same_signing_key(keys[i], keys[j]) is False


# ---------------------------------------------------------------------------
# Strict role-delivery matrix
# ---------------------------------------------------------------------------


def test_role_delivery_matrix_denies_crossover_without_fencing() -> None:
    provisioner, (broker, launcher, scanner), _ = make_provisioner()
    provision_default(provisioner)

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=scanner,
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )
    assert_provisioner_error(exc_info, "role_unauthorized")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="scan",
            peer=launcher,
            now=wall(3),
            now_monotonic_ns=monotonic(3),
        )
    assert_provisioner_error(exc_info, "role_unauthorized")

    # Denied role-crossover attempts must not fence the dispatch or consume valid slots.
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is False
    assert provisioner.are_keys_erased(DISPATCH_A) is False
    delivery_job = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=launcher,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
    )
    delivery_scan = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="scan",
        peer=scanner,
        now=wall(5),
        now_monotonic_ns=monotonic(5),
    )
    assert len(delivery_job.key_bytes) == 32
    assert len(delivery_scan.key_bytes) == 32
    assert delivery_job.key_bytes != delivery_scan.key_bytes
    assert broker.role == "broker"


# ---------------------------------------------------------------------------
# One-time delivery per (dispatch_id, key_role, peer_role)
# ---------------------------------------------------------------------------


def test_one_time_delivery_enforced_for_every_authorized_slot() -> None:
    provisioner, (broker, launcher, scanner), _ = make_provisioner()
    provision_default(provisioner)

    authorized_calls = (
        ("job", broker),
        ("job", launcher),
        ("scan", scanner),
        ("scan", broker),
    )
    tick = 2
    delivered_keys: list[bytes] = []
    for key_role, peer in authorized_calls:
        delivery = provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role=key_role,
            peer=peer,
            now=wall(tick),
            now_monotonic_ns=monotonic(tick),
        )
        delivered_keys.append(delivery.key_bytes)
        tick += 1

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.fetch_key(
                supervisor_epoch=EPOCH_1,
                dispatch_id=DISPATCH_A,
                scope_digest=SCOPE_A,
                registry_id=REG_ID_A,
                key_role=key_role,
                peer=peer,
                now=wall(tick),
                now_monotonic_ns=monotonic(tick),
            )
        assert_provisioner_error(
            exc_info,
            "already_delivered",
            secrets=(delivery.key_bytes.hex(),),
        )
        tick += 1

    assert delivered_keys[0] == delivered_keys[1]
    assert delivered_keys[2] == delivered_keys[3]
    assert delivered_keys[0] != delivered_keys[2]


# ---------------------------------------------------------------------------
# Peer authentication & revocation
# ---------------------------------------------------------------------------


def test_peer_authentication_rejects_wrong_endpoint_and_credential() -> None:
    provisioner, _, _ = make_provisioner()
    provision_default(provisioner)

    bad_endpoint_broker = PeerIdentity(
        role="broker",
        endpoint_id=WRONG_ENDPOINT,
        credential_digest=BROKER_CRED,
    )
    bad_cred_launcher = PeerIdentity(
        role="launcher",
        endpoint_id=LAUNCHER_ENDPOINT,
        credential_digest=WRONG_CRED,
    )
    bad_both_scanner = PeerIdentity(
        role="scanner_controller",
        endpoint_id=WRONG_ENDPOINT,
        credential_digest=WRONG_CRED,
    )

    for key_role, bad_peer, offset in (
        ("job", bad_endpoint_broker, 2),
        ("job", bad_cred_launcher, 3),
        ("scan", bad_both_scanner, 4),
    ):
        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.fetch_key(
                supervisor_epoch=EPOCH_1,
                dispatch_id=DISPATCH_A,
                scope_digest=SCOPE_A,
                registry_id=REG_ID_A,
                key_role=key_role,
                peer=bad_peer,
                now=wall(offset),
                now_monotonic_ns=monotonic(offset),
            )
        assert_provisioner_error(exc_info, "peer_mismatch")


def test_revoke_peer_fences_all_open_dispatches_and_blocks_future_fetches() -> None:
    provisioner, (broker, launcher, scanner), _ = make_provisioner()
    # Provision across two different registries and pre-fence one dispatch.
    provision_default(provisioner, dispatch_id=DISPATCH_C, registry_id=REG_ID_B, now=wall(1), now_monotonic_ns=monotonic(1))
    provision_default(provisioner, dispatch_id=DISPATCH_A, registry_id=REG_ID_A, now=wall(2), now_monotonic_ns=monotonic(2))
    provision_default(provisioner, dispatch_id=DISPATCH_B, registry_id=REG_ID_A, now=wall(3), now_monotonic_ns=monotonic(3))
    provisioner.fence_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_B)

    fenced = provisioner.revoke_peer(supervisor_epoch=EPOCH_1, role="launcher")
    assert fenced == (DISPATCH_A, DISPATCH_C)
    assert provisioner.is_peer_revoked("launcher") is True
    assert provisioner.is_peer_revoked("broker") is False
    assert provisioner.is_peer_revoked("scanner_controller") is False

    for dispatch_id in (DISPATCH_A, DISPATCH_B, DISPATCH_C):
        assert provisioner.is_dispatch_fenced(dispatch_id) is True
        assert provisioner.are_keys_erased(dispatch_id) is True

    # Re-revoking the same peer is idempotent and returns empty tuple.
    assert provisioner.revoke_peer(supervisor_epoch=EPOCH_1, role="launcher") == ()

    # Subsequent fetch by revoked peer fails closed even on a newly provisioned dispatch.
    provision_default(provisioner, dispatch_id=DISPATCH_D, registry_id=REG_ID_B, now=wall(4), now_monotonic_ns=monotonic(4))
    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_D,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_B,
            key_role="job",
            peer=launcher,
            now=wall(5),
            now_monotonic_ns=monotonic(5),
        )
    assert_provisioner_error(exc_info, "peer_mismatch")

    # Non-revoked peers can still operate on the new dispatch.
    broker_job = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_D,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_B,
        key_role="job",
        peer=broker,
        now=wall(6),
        now_monotonic_ns=monotonic(6),
    )
    scanner_scan = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_D,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_B,
        key_role="scan",
        peer=scanner,
        now=wall(7),
        now_monotonic_ns=monotonic(7),
    )
    assert len(broker_job.key_bytes) == 32
    assert len(scanner_scan.key_bytes) == 32

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.revoke_peer(supervisor_epoch=EPOCH_1, role="unknown_peer")
    assert_provisioner_error(exc_info, "invalid_argument")


# ---------------------------------------------------------------------------
# Registry binding & revocation
# ---------------------------------------------------------------------------


def test_unknown_registry_denied_on_provision_and_revoke() -> None:
    provisioner, _, _ = make_provisioner()

    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, registry_id=REG_ID_UNKNOWN)
    assert_provisioner_error(exc_info, "unknown_registry")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.revoke_registry(supervisor_epoch=EPOCH_1, registry_id=REG_ID_UNKNOWN)
    assert_provisioner_error(exc_info, "unknown_registry")


def test_revoke_registry_fences_only_bound_dispatches_and_blocks_reuse() -> None:
    provisioner, (broker, launcher, _), _ = make_provisioner()
    provision_default(provisioner, dispatch_id=DISPATCH_C, registry_id=REG_ID_A, now=wall(1), now_monotonic_ns=monotonic(1))
    provision_default(provisioner, dispatch_id=DISPATCH_A, registry_id=REG_ID_A, now=wall(2), now_monotonic_ns=monotonic(2))
    provision_default(provisioner, dispatch_id=DISPATCH_B, registry_id=REG_ID_B, now=wall(3), now_monotonic_ns=monotonic(3))
    provision_default(provisioner, dispatch_id=DISPATCH_D, registry_id=REG_ID_A, now=wall(4), now_monotonic_ns=monotonic(4))
    provisioner.teardown_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_D)

    fenced = provisioner.revoke_registry(supervisor_epoch=EPOCH_1, registry_id=REG_ID_A)
    assert fenced == (DISPATCH_A, DISPATCH_C)
    assert provisioner.is_registry_revoked(REG_ID_A) is True
    assert provisioner.is_registry_revoked(REG_ID_B) is False

    # Bound dispatches are fenced and keys erased.
    for dispatch_id in (DISPATCH_A, DISPATCH_C, DISPATCH_D):
        assert provisioner.is_dispatch_fenced(dispatch_id) is True
        assert provisioner.are_keys_erased(dispatch_id) is True

    # Dispatches bound to other registries remain open and usable.
    assert provisioner.is_dispatch_fenced(DISPATCH_B) is False
    assert provisioner.are_keys_erased(DISPATCH_B) is False
    delivery_b = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_B,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_B,
        key_role="job",
        peer=launcher,
        now=wall(5),
        now_monotonic_ns=monotonic(5),
    )
    assert len(delivery_b.key_bytes) == 32

    # Re-revoking REG_ID_A is idempotent.
    assert provisioner.revoke_registry(supervisor_epoch=EPOCH_1, registry_id=REG_ID_A) == ()

    # Provisioning against revoked registry fails closed with registry_revoked.
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(
            provisioner,
            dispatch_id="dispatch-after-revoke-005",
            registry_id=REG_ID_A,
            now=wall(6),
            now_monotonic_ns=monotonic(6),
        )
    assert_provisioner_error(exc_info, "registry_revoked")

    # Fetching against a dispatch whose registry was revoked fails closed.
    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=broker,
            now=wall(7),
            now_monotonic_ns=monotonic(7),
        )
    assert_provisioner_error(exc_info, {"dispatch_fenced", "registry_revoked"})


# ---------------------------------------------------------------------------
# Dispatch fencing, teardown, and duplicate/unknown dispatch handling
# ---------------------------------------------------------------------------


def test_fence_and_teardown_are_irreversible_and_block_reprovisioning() -> None:
    provisioner, (broker, launcher, _), _ = make_provisioner()
    provision_default(provisioner, dispatch_id=DISPATCH_A, now=wall(1), now_monotonic_ns=monotonic(1))
    provision_default(provisioner, dispatch_id=DISPATCH_B, now=wall(2), now_monotonic_ns=monotonic(2))

    # Duplicate provision while open -> duplicate_dispatch.
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=DISPATCH_A, now=wall(3), now_monotonic_ns=monotonic(3))
    assert_provisioner_error(exc_info, "duplicate_dispatch")

    # Fence DISPATCH_A.
    provisioner.fence_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_A)
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is True
    assert provisioner.are_keys_erased(DISPATCH_A) is True
    # Idempotent fence.
    provisioner.fence_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_A)

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=broker,
            now=wall(4),
            now_monotonic_ns=monotonic(4),
        )
    assert_provisioner_error(exc_info, "dispatch_fenced")

    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=DISPATCH_A, now=wall(5), now_monotonic_ns=monotonic(5))
    assert_provisioner_error(exc_info, "duplicate_dispatch")

    # Teardown DISPATCH_B.
    provisioner.teardown_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_B)
    assert provisioner.is_dispatch_fenced(DISPATCH_B) is True
    assert provisioner.are_keys_erased(DISPATCH_B) is True

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_B,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=launcher,
            now=wall(6),
            now_monotonic_ns=monotonic(6),
        )
    assert_provisioner_error(exc_info, "dispatch_fenced")

    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=DISPATCH_B, now=wall(7), now_monotonic_ns=monotonic(7))
    assert_provisioner_error(exc_info, "duplicate_dispatch")


def test_unknown_dispatch_denied() -> None:
    provisioner, (broker, _, _), _ = make_provisioner()

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=broker,
            now=wall(1),
            now_monotonic_ns=monotonic(1),
        )
    assert_provisioner_error(exc_info, "unknown_dispatch")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fence_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_A)
    assert_provisioner_error(exc_info, "unknown_dispatch")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.teardown_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_A)
    assert_provisioner_error(exc_info, "unknown_dispatch")


# ---------------------------------------------------------------------------
# Scope & registry binding mismatch on fetch_key
# ---------------------------------------------------------------------------


def test_fetch_key_rejects_mismatched_scope_or_registry_binding() -> None:
    provisioner, (broker, _, _), _ = make_provisioner()
    provision_default(provisioner, dispatch_id=DISPATCH_A, scope_digest=SCOPE_A, registry_id=REG_ID_A)

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_B,
            registry_id=REG_ID_A,
            key_role="job",
            peer=broker,
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_B,
            key_role="job",
            peer=broker,
            now=wall(3),
            now_monotonic_ns=monotonic(3),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    # Binding mismatch must not have consumed the broker's one-time slot.
    delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=broker,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
    )
    assert len(delivery.key_bytes) == 32


# ---------------------------------------------------------------------------
# Epoch & deadline enforcement
# ---------------------------------------------------------------------------


def test_epoch_mismatch_denied_across_all_mutating_methods() -> None:
    provisioner, (broker, _, _), _ = make_provisioner(epoch=EPOCH_2)
    provision_default(provisioner, epoch=EPOCH_2, dispatch_id=DISPATCH_A)

    for bad_epoch in (EPOCH_1, EPOCH_2 + 1):
        with pytest.raises(ProvisionerError) as exc_info:
            provision_default(provisioner, epoch=bad_epoch, dispatch_id=DISPATCH_B, now=wall(2), now_monotonic_ns=monotonic(2))
        assert_provisioner_error(exc_info, "epoch_mismatch")

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.fetch_key(
                supervisor_epoch=bad_epoch,
                dispatch_id=DISPATCH_A,
                scope_digest=SCOPE_A,
                registry_id=REG_ID_A,
                key_role="job",
                peer=broker,
                now=wall(2),
                now_monotonic_ns=monotonic(2),
            )
        assert_provisioner_error(exc_info, "epoch_mismatch")

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.fence_dispatch(supervisor_epoch=bad_epoch, dispatch_id=DISPATCH_A)
        assert_provisioner_error(exc_info, "epoch_mismatch")

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.teardown_dispatch(supervisor_epoch=bad_epoch, dispatch_id=DISPATCH_A)
        assert_provisioner_error(exc_info, "epoch_mismatch")

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.revoke_registry(supervisor_epoch=bad_epoch, registry_id=REG_ID_A)
        assert_provisioner_error(exc_info, "epoch_mismatch")

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.revoke_peer(supervisor_epoch=bad_epoch, role="broker")
        assert_provisioner_error(exc_info, "epoch_mismatch")

    # State remains intact after rejected epoch-mismatch calls.
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is False
    assert provisioner.is_registry_revoked(REG_ID_A) is False
    assert provisioner.is_peer_revoked("broker") is False


def test_strict_expiry_at_job_fetch_edge_fences_and_erases_keys() -> None:
    provisioner, (broker, launcher, _), _ = make_provisioner()
    provision_default(
        provisioner,
        dispatch_id=DISPATCH_A,
        job_expires_at=wall(30),
        scan_expires_at=wall(60),
        now=wall(1),
        now_monotonic_ns=monotonic(1),
    )

    # Exact equality (now == job_expires_at) must fail strict '<' check.
    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=broker,
            now=wall(30),
            now_monotonic_ns=monotonic(30),
        )
    assert_provisioner_error(exc_info, "deadline_denied")
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is True
    assert provisioner.are_keys_erased(DISPATCH_A) is True

    # Subsequent fetch is denied as fenced.
    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=launcher,
            now=wall(31),
            now_monotonic_ns=monotonic(31),
        )
    assert_provisioner_error(exc_info, "dispatch_fenced")


def test_strict_expiry_at_scan_fetch_edge_fences_and_erases_keys() -> None:
    provisioner, (broker, _, scanner), _ = make_provisioner()
    # scan_expires_at < job_expires_at: scanner stage ("job" key) succeeds at wall(30),
    # while parser stage ("scan" key) fails strict '<' at wall(30).
    provision_default(
        provisioner,
        dispatch_id=DISPATCH_A,
        job_expires_at=wall(60),
        scan_expires_at=wall(30),
        now=wall(1),
        now_monotonic_ns=monotonic(1),
    )

    job_delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=broker,
        now=wall(30),
        now_monotonic_ns=monotonic(30),
    )
    assert len(job_delivery.key_bytes) == 32
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is False

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="scan",
            peer=scanner,
            now=wall(30),
            now_monotonic_ns=monotonic(30),
        )
    assert_provisioner_error(exc_info, "deadline_denied")
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is True
    assert provisioner.are_keys_erased(DISPATCH_A) is True


def test_monotonic_budget_exhaustion_denied_and_fences() -> None:
    provisioner, (broker, _, _), _ = make_provisioner()
    provision_default(
        provisioner,
        dispatch_id=DISPATCH_A,
        job_expires_at=wall(30),
        scan_expires_at=wall(60),
        now=wall(1),
        now_monotonic_ns=monotonic(1),
    )

    # Wall clock is only at +5s, but monotonic elapsed time reached full 30s budget.
    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=broker,
            now=wall(5),
            now_monotonic_ns=monotonic(30),
        )
    assert_provisioner_error(exc_info, "deadline_denied")
    assert provisioner.is_dispatch_fenced(DISPATCH_A) is True
    assert provisioner.are_keys_erased(DISPATCH_A) is True


def test_provision_rejects_expired_deadline_and_invalid_envelope_expiries() -> None:
    provisioner, _, _ = make_provisioner()

    # Already expired at provision time.
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(
            provisioner,
            dispatch_id=DISPATCH_A,
            job_expires_at=wall(20),
            scan_expires_at=wall(40),
            now=wall(20),
            now_monotonic_ns=monotonic(20),
        )
    assert_provisioner_error(exc_info, "deadline_denied")

    # Envelope expiry exceeds deadline.expires_at.
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(
            provisioner,
            dispatch_id=DISPATCH_B,
            deadline=issue_deadline(cutoff=wall(60)),
            job_expires_at=wall(61),
            scan_expires_at=wall(50),
            now=wall(1),
            now_monotonic_ns=monotonic(1),
        )
    assert_provisioner_error(exc_info, "deadline_denied")


def test_gate_wide_wall_and_monotonic_rollback_denied_without_mutating_clock() -> None:
    provisioner, _, _ = make_provisioner()
    provision_default(
        provisioner,
        dispatch_id=DISPATCH_A,
        now=wall(10),
        now_monotonic_ns=monotonic(10),
    )

    # Wall-clock rollback (wall(9) < wall(10)) while monotonic advances to 20s:
    # must fail AND must NOT advance stored monotonic watermark to 20s.
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(
            provisioner,
            dispatch_id=DISPATCH_B,
            now=wall(9),
            now_monotonic_ns=monotonic(20),
        )
    assert_provisioner_error(exc_info, "deadline_denied")

    # Because rollback did not mutate clock state, (wall(10), monotonic(15)) must still succeed.
    provision_default(
        provisioner,
        dispatch_id=DISPATCH_B,
        now=wall(10),
        now_monotonic_ns=monotonic(15),
    )

    # Monotonic-clock rollback (monotonic(14) < monotonic(15)) while wall advances to 25s:
    # must fail AND must NOT advance stored wall watermark to 25s.
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(
            provisioner,
            dispatch_id=DISPATCH_C,
            now=wall(25),
            now_monotonic_ns=monotonic(14),
        )
    assert_provisioner_error(exc_info, "deadline_denied")

    # Because rollback did not mutate clock state, (wall(11), monotonic(15)) must succeed.
    provision_default(
        provisioner,
        dispatch_id=DISPATCH_C,
        now=wall(11),
        now_monotonic_ns=monotonic(15),
    )


def test_non_exact_deadline_and_non_utc_datetimes_rejected() -> None:
    provisioner, (broker, _, _), _ = make_provisioner()

    evil_deadline = EvilDeadline.issue(
        issued_at=ISSUED_AT,
        issued_monotonic_ns=ISSUED_MONOTONIC_NS,
        authority_cutoff=wall(120),
    )
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=DISPATCH_A, deadline=evil_deadline)
    assert_provisioner_error(exc_info, {"invalid_argument", "deadline_denied"})

    naive_dt = ISSUED_AT.replace(tzinfo=None)
    non_utc_dt = ISSUED_AT.astimezone(timezone(timedelta(hours=2)))
    folded_dt = ISSUED_AT.replace(fold=1)
    evil_dt = EvilDatetime(2026, 12, 1, 10, 0, 1, tzinfo=timezone.utc)

    for bad_dt in (naive_dt, non_utc_dt, folded_dt, evil_dt):
        with pytest.raises(ProvisionerError) as exc_info:
            provision_default(provisioner, dispatch_id=DISPATCH_A, now=bad_dt)
        assert_provisioner_error(exc_info, {"invalid_argument", "deadline_denied"})

        with pytest.raises(ProvisionerError) as exc_info:
            provision_default(provisioner, dispatch_id=DISPATCH_A, job_expires_at=bad_dt)
        assert_provisioner_error(exc_info, {"invalid_argument", "deadline_denied"})

        with pytest.raises(ProvisionerError) as exc_info:
            provision_default(provisioner, dispatch_id=DISPATCH_A, scan_expires_at=bad_dt)
        assert_provisioner_error(exc_info, {"invalid_argument", "deadline_denied"})

    # Also verify non-UTC `now` on fetch_key.
    provision_default(provisioner, dispatch_id=DISPATCH_A)
    for bad_dt in (naive_dt, non_utc_dt, folded_dt, evil_dt):
        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.fetch_key(
                supervisor_epoch=EPOCH_1,
                dispatch_id=DISPATCH_A,
                scope_digest=SCOPE_A,
                registry_id=REG_ID_A,
                key_role="job",
                peer=broker,
                now=bad_dt,
                now_monotonic_ns=monotonic(2),
            )
        assert_provisioner_error(exc_info, {"invalid_argument", "deadline_denied"})


# ---------------------------------------------------------------------------
# Concurrency serialization
# ---------------------------------------------------------------------------


def test_concurrent_same_slot_fetch_allows_at_most_one_delivery() -> None:
    for round_idx in range(20):
        provisioner, (broker, _, _), _ = make_provisioner()
        dispatch_id = f"dispatch-race-slot-{round_idx:02d}"
        provision_default(provisioner, dispatch_id=dispatch_id)

        barrier = threading.Barrier(2)
        deliveries: list[KeyDelivery] = []
        errors: list[ProvisionerError] = []
        unexpected: list[BaseException] = []
        result_lock = threading.Lock()

        def worker() -> None:
            try:
                barrier.wait(timeout=5)
                delivery = provisioner.fetch_key(
                    supervisor_epoch=EPOCH_1,
                    dispatch_id=dispatch_id,
                    scope_digest=SCOPE_A,
                    registry_id=REG_ID_A,
                    key_role="job",
                    peer=broker,
                    now=wall(2),
                    now_monotonic_ns=monotonic(2),
                )
                with result_lock:
                    deliveries.append(delivery)
            except ProvisionerError as exc:
                with result_lock:
                    errors.append(exc)
            except BaseException as exc:  # pragma: no cover - defensive
                with result_lock:
                    unexpected.append(exc)

        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join(timeout=5)
        t2.join(timeout=5)
        assert not t1.is_alive() and not t2.is_alive()
        assert unexpected == []
        assert len(deliveries) == 1
        assert len(deliveries[0].key_bytes) == 32
        assert len(errors) == 1
        assert errors[0].code == "already_delivered"
        assert errors[0].__cause__ is None
        assert errors[0].__context__ is None


def test_concurrent_fetch_vs_revoke_registry_always_erases_keys() -> None:
    for round_idx in range(20):
        provisioner, (_, launcher, _), _ = make_provisioner()
        dispatch_id = f"dispatch-race-revoke-{round_idx:02d}"
        provision_default(provisioner, dispatch_id=dispatch_id, registry_id=REG_ID_A)

        barrier = threading.Barrier(2)
        fetch_outcomes: list[KeyDelivery | ProvisionerError] = []
        revoke_outcomes: list[tuple[str, ...]] = []
        unexpected: list[BaseException] = []

        def fetcher() -> None:
            try:
                barrier.wait(timeout=5)
                delivery = provisioner.fetch_key(
                    supervisor_epoch=EPOCH_1,
                    dispatch_id=dispatch_id,
                    scope_digest=SCOPE_A,
                    registry_id=REG_ID_A,
                    key_role="job",
                    peer=launcher,
                    now=wall(2),
                    now_monotonic_ns=monotonic(2),
                )
                fetch_outcomes.append(delivery)
            except ProvisionerError as exc:
                fetch_outcomes.append(exc)
            except BaseException as exc:  # pragma: no cover - defensive
                unexpected.append(exc)

        def revoker() -> None:
            try:
                barrier.wait(timeout=5)
                fenced = provisioner.revoke_registry(
                    supervisor_epoch=EPOCH_1,
                    registry_id=REG_ID_A,
                )
                revoke_outcomes.append(fenced)
            except BaseException as exc:  # pragma: no cover - defensive
                unexpected.append(exc)

        t_fetch = threading.Thread(target=fetcher)
        t_revoke = threading.Thread(target=revoker)
        t_fetch.start()
        t_revoke.start()
        t_fetch.join(timeout=5)
        t_revoke.join(timeout=5)
        assert not t_fetch.is_alive() and not t_revoke.is_alive()
        assert unexpected == []
        assert revoke_outcomes == [(dispatch_id,)]
        assert len(fetch_outcomes) == 1
        outcome = fetch_outcomes[0]
        if isinstance(outcome, ProvisionerError):
            assert outcome.code in {"dispatch_fenced", "registry_revoked"}
            assert outcome.__cause__ is None
            assert outcome.__context__ is None
        else:
            assert type(outcome) is KeyDelivery
            assert len(outcome.key_bytes) == 32

        assert provisioner.is_registry_revoked(REG_ID_A) is True
        assert provisioner.is_dispatch_fenced(dispatch_id) is True
        assert provisioner.are_keys_erased(dispatch_id) is True


def test_concurrent_fetch_vs_fence_dispatch_always_erases_keys() -> None:
    for round_idx in range(20):
        provisioner, (_, _, scanner), _ = make_provisioner()
        dispatch_id = f"dispatch-race-fence-{round_idx:02d}"
        provision_default(provisioner, dispatch_id=dispatch_id, registry_id=REG_ID_A)

        barrier = threading.Barrier(2)
        fetch_outcomes: list[KeyDelivery | ProvisionerError] = []
        unexpected: list[BaseException] = []

        def fetcher() -> None:
            try:
                barrier.wait(timeout=5)
                delivery = provisioner.fetch_key(
                    supervisor_epoch=EPOCH_1,
                    dispatch_id=dispatch_id,
                    scope_digest=SCOPE_A,
                    registry_id=REG_ID_A,
                    key_role="scan",
                    peer=scanner,
                    now=wall(2),
                    now_monotonic_ns=monotonic(2),
                )
                fetch_outcomes.append(delivery)
            except ProvisionerError as exc:
                fetch_outcomes.append(exc)
            except BaseException as exc:  # pragma: no cover - defensive
                unexpected.append(exc)

        def fencer() -> None:
            try:
                barrier.wait(timeout=5)
                provisioner.fence_dispatch(
                    supervisor_epoch=EPOCH_1,
                    dispatch_id=dispatch_id,
                )
            except BaseException as exc:  # pragma: no cover - defensive
                unexpected.append(exc)

        t_fetch = threading.Thread(target=fetcher)
        t_fence = threading.Thread(target=fencer)
        t_fetch.start()
        t_fence.start()
        t_fetch.join(timeout=5)
        t_fence.join(timeout=5)
        assert not t_fetch.is_alive() and not t_fence.is_alive()
        assert unexpected == []
        assert len(fetch_outcomes) == 1
        outcome = fetch_outcomes[0]
        if isinstance(outcome, ProvisionerError):
            assert outcome.code == "dispatch_fenced"
            assert outcome.__cause__ is None
            assert outcome.__context__ is None
        else:
            assert type(outcome) is KeyDelivery
            assert len(outcome.key_bytes) == 32

        assert provisioner.is_dispatch_fenced(dispatch_id) is True
        assert provisioner.are_keys_erased(dispatch_id) is True


# ---------------------------------------------------------------------------
# Exact-type, constructor validation, frozen types, and exception privacy
# ---------------------------------------------------------------------------


def test_constructor_validation_rejects_bad_epochs_peers_and_registries() -> None:
    broker, launcher, scanner = make_peers()
    reg_a, reg_b = make_registries()

    # Invalid supervisor_epoch values: <= 0, bool, EvilInt, str.
    for bad_epoch in (0, -1, True, False, EvilInt(1), "1"):
        with pytest.raises(ProvisionerError) as exc_info:
            DispatchProvisioner(
                supervisor_epoch=bad_epoch,  # type: ignore[arg-type]
                peers=(broker, launcher, scanner),
                registries=(reg_a,),
            )
        assert_provisioner_error(exc_info, "invalid_argument")

    # Missing peer role.
    with pytest.raises(ProvisionerError) as exc_info:
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(broker, launcher),
            registries=(reg_a,),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    # Duplicate peer role.
    dup_broker = PeerIdentity(
        role="broker",
        endpoint_id="uds://sebaverse/broker-secondary-02",
        credential_digest="4" * 64,
    )
    with pytest.raises(ProvisionerError) as exc_info:
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(broker, dup_broker, launcher, scanner),
            registries=(reg_a,),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    # Non-PeerIdentity or subclassed PeerIdentity.
    with pytest.raises(ProvisionerError) as exc_info:
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=("broker", launcher, scanner),  # type: ignore[arg-type]
            registries=(reg_a,),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        evil_broker = EvilPeerIdentity(
            role="broker",
            endpoint_id=BROKER_ENDPOINT,
            credential_digest=BROKER_CRED,
        )
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(evil_broker, launcher, scanner),
            registries=(reg_a,),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    # Empty registries.
    with pytest.raises(ProvisionerError) as exc_info:
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(broker, launcher, scanner),
            registries=(),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    # Duplicate registry_id.
    dup_reg_a = RegistryBinding(
        registry_id=REG_ID_A,
        scanner_id=SCANNER_ID_B,
        parser_id=PARSER_ID,
        policy_revision=POLICY_REV_B,
    )
    with pytest.raises(ProvisionerError) as exc_info:
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(broker, launcher, scanner),
            registries=(reg_a, dup_reg_a),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    # Non-RegistryBinding or subclassed RegistryBinding.
    with pytest.raises(ProvisionerError) as exc_info:
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(broker, launcher, scanner),
            registries=(REG_ID_A,),  # type: ignore[arg-type]
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        evil_reg = EvilRegistryBinding(
            registry_id=REG_ID_B,
            scanner_id=SCANNER_ID_B,
            parser_id=PARSER_ID,
            policy_revision=POLICY_REV_B,
        )
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(broker, launcher, scanner),
            registries=(evil_reg,),
        )
    assert_provisioner_error(exc_info, "invalid_argument")


def test_exact_type_and_format_enforcement_on_methods_and_value_types() -> None:
    provisioner, (broker, launcher, scanner), (reg_a, _) = make_provisioner()
    provision_default(provisioner, dispatch_id=DISPATCH_A)

    # bool and EvilInt rejected for supervisor_epoch and now_monotonic_ns.
    for bad_int in (True, False, EvilInt(1)):
        with pytest.raises(ProvisionerError) as exc_info:
            provision_default(provisioner, epoch=bad_int, dispatch_id=DISPATCH_B)  # type: ignore[arg-type]
        assert_provisioner_error(exc_info, "invalid_argument")

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.fence_dispatch(supervisor_epoch=bad_int, dispatch_id=DISPATCH_A)  # type: ignore[arg-type]
        assert_provisioner_error(exc_info, "invalid_argument")

        with pytest.raises(ProvisionerError) as exc_info:
            provisioner.fetch_key(
                supervisor_epoch=EPOCH_1,
                dispatch_id=DISPATCH_A,
                scope_digest=SCOPE_A,
                registry_id=REG_ID_A,
                key_role="job",
                peer=broker,
                now=wall(2),
                now_monotonic_ns=bad_int,  # type: ignore[arg-type]
            )
        assert_provisioner_error(exc_info, {"invalid_argument", "deadline_denied"})

    # EvilStr rejected across string parameters.
    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=EvilStr(DISPATCH_B))
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=DISPATCH_B, scope_digest=EvilStr(SCOPE_A))
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=DISPATCH_B, registry_id=EvilStr(REG_ID_A))
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role=EvilStr("job"),
            peer=broker,
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="invalid_role",
            peer=broker,
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        evil_peer = EvilPeerIdentity(
            role="broker",
            endpoint_id=BROKER_ENDPOINT,
            credential_digest=BROKER_CRED,
        )
        provisioner.fetch_key(
            supervisor_epoch=EPOCH_1,
            dispatch_id=DISPATCH_A,
            scope_digest=SCOPE_A,
            registry_id=REG_ID_A,
            key_role="job",
            peer=evil_peer,
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=EvilBytes(b"dispatch-bytes"))  # type: ignore[arg-type]
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provision_default(provisioner, dispatch_id=DISPATCH_B, scope_digest=EvilBytes(b"a" * 64))  # type: ignore[arg-type]
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.revoke_peer(supervisor_epoch=EPOCH_1, role=EvilStr("broker"))
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        provisioner.revoke_registry(supervisor_epoch=EPOCH_1, registry_id=EvilStr(REG_ID_A))
    assert_provisioner_error(exc_info, "invalid_argument")

    # Malformed dispatch_id (empty, whitespace, >128 chars) and malformed scope_digest.
    for bad_dispatch_id in ("", "has space", "a" * 129, "non-ascii-\u00e9"):
        with pytest.raises(ProvisionerError) as exc_info:
            provision_default(provisioner, dispatch_id=bad_dispatch_id)
        assert_provisioner_error(exc_info, "invalid_argument")

    for bad_digest in ("", "A" * 64, "a" * 63, "g" * 64):
        with pytest.raises(ProvisionerError) as exc_info:
            provision_default(provisioner, dispatch_id=DISPATCH_B, scope_digest=bad_digest)
        assert_provisioner_error(exc_info, "invalid_argument")

    # Subclassed str in PeerIdentity / RegistryBinding rejected.
    with pytest.raises(ProvisionerError) as exc_info:
        bad_peer = PeerIdentity(
            role="broker",
            endpoint_id=EvilStr(BROKER_ENDPOINT),
            credential_digest=BROKER_CRED,
        )
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(bad_peer, launcher, scanner),
            registries=(reg_a,),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    with pytest.raises(ProvisionerError) as exc_info:
        bad_reg = RegistryBinding(
            registry_id=EvilStr(REG_ID_A),
            scanner_id=SCANNER_ID_A,
            parser_id=PARSER_ID,
            policy_revision=POLICY_REV_A,
        )
        DispatchProvisioner(
            supervisor_epoch=EPOCH_1,
            peers=(broker, launcher, scanner),
            registries=(bad_reg,),
        )
    assert_provisioner_error(exc_info, "invalid_argument")

    # Subclassed bytes in KeyDelivery rejected if constructed directly (or exact bytes verified on delivery).
    delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=broker,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )
    assert type(delivery.key_bytes) is bytes
    assert not isinstance(delivery.key_bytes, EvilBytes)


def test_value_types_are_frozen_and_slotted() -> None:
    provisioner, (broker, _, _), (reg_a, _) = make_provisioner()
    provision_default(provisioner, dispatch_id=DISPATCH_A)
    delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_A,
        scope_digest=SCOPE_A,
        registry_id=REG_ID_A,
        key_role="job",
        peer=broker,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )

    for obj, attr, new_val in (
        (broker, "role", "launcher"),
        (reg_a, "registry_id", "mutated"),
        (delivery, "key_bytes", b"\x00" * 32),
    ):
        assert not hasattr(obj, "__dict__")
        with pytest.raises((FrozenInstanceError, AttributeError)):
            setattr(obj, attr, new_val)
