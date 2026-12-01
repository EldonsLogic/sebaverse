"""Per-dispatch HMAC key provisioner with peer and runtime registry binding.

Pure standard-library coordination model for DEV-010 / RISK-F3-004:
- Generates two independent 32-byte OS-random keys (job and scan) per dispatch,
  stored internally in mutable bytearrays so they can be zeroed in place on
  fencing, teardown, deadline denial, or peer/registry revocation.
- Enforces strict role-scoped one-time key delivery:
  - "job" key -> {"broker", "launcher"} only
  - "scan" key -> {"scanner_controller", "broker"} only
- Authenticates peers against pinned endpoint_id and credential_digest using
  constant-time hmac.compare_digest and pins each dispatch to an active
  RegistryBinding, supervisor_epoch, scope_digest, and DispatchDeadline.
- Tracks gate-wide monotonically non-decreasing wall and monotonic clock
  samples under one non-reentrant threading.Lock.

Explicit non-claims:
- Python bytes objects returned in KeyDelivery cannot be forcibly zeroed by
  garbage collection; memory-locked zeroing and confidential authenticated OS
  channels (Unix domain sockets / peer credentials / mTLS) remain runtime
  qualification requirements.
- Not wired into live broker, launcher, scanner controller, or HTTP routes.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
import hmac
import re
import secrets
import threading

from .digital_pdf import _SCANNER_ID, _SHA256, _matches, _same_signing_key
from .dispatch_deadline import (
    DispatchDeadline,
    DispatchDeadlineError,
    _is_utc_datetime,
)

__all__ = (
    "DispatchProvisioner",
    "KeyDelivery",
    "PeerIdentity",
    "ProvisionerError",
    "REASON_CODES",
    "RegistryBinding",
)

_MAX_ID_LEN = 128
_MAX_POLICY_REV_LEN = 64
_KEY_BYTE_LENGTH = 32

_ASCII_TOKEN_128 = re.compile(r"[\x21-\x7e]{1,128}")
_ASCII_TOKEN_64 = re.compile(r"[\x21-\x7e]{1,64}")
_PARSER_ID = _SCANNER_ID

_PEER_ROLES = ("broker", "launcher", "scanner_controller")
_KEY_ROLES = ("job", "scan")

_ROLE_DELIVERY_MATRIX: dict[str, frozenset[str]] = {
    "job": frozenset({"broker", "launcher"}),
    "scan": frozenset({"scanner_controller", "broker"}),
}

REASON_CODES: frozenset[str] = frozenset(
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


class ProvisionerError(ValueError):
    """Provisioner denial with a fixed, content-free reason code."""

    def __init__(self, code: str) -> None:
        if type(code) is not str or code not in REASON_CODES:
            raise ValueError("invalid_reason_code")
        super().__init__(code)
        self.code = code


def _check_epoch_arg(supervisor_epoch: object) -> int:
    if type(supervisor_epoch) is not int or supervisor_epoch < 1:
        raise ProvisionerError("invalid_argument")
    return supervisor_epoch


def _check_ascii_token(value: object, *, max_len: int = _MAX_ID_LEN) -> str:
    pattern = _ASCII_TOKEN_64 if max_len == _MAX_POLICY_REV_LEN else _ASCII_TOKEN_128
    if not _matches(pattern, value):
        raise ProvisionerError("invalid_argument")
    return value


def _check_sha256(value: object) -> str:
    if not _matches(_SHA256, value):
        raise ProvisionerError("invalid_argument")
    return value


def _check_clock_types(now: object, now_monotonic_ns: object) -> None:
    if not _is_utc_datetime(now) or type(now_monotonic_ns) is not int:
        raise ProvisionerError("invalid_argument")


def _zero_buffer(buf: bytearray | None) -> None:
    if buf is not None:
        for i in range(len(buf)):
            buf[i] = 0


@dataclass(frozen=True, slots=True)
class PeerIdentity:
    """Immutable authenticated peer identity pinned at provisioner startup."""

    role: str
    endpoint_id: str
    credential_digest: str = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.role) is not str or self.role not in _PEER_ROLES:
            raise ProvisionerError("invalid_argument")
        _check_ascii_token(self.endpoint_id, max_len=_MAX_ID_LEN)
        _check_sha256(self.credential_digest)


@dataclass(frozen=True, slots=True)
class RegistryBinding:
    """Immutable pinned runtime registry entry for scanner and parser."""

    registry_id: str
    scanner_id: str
    parser_id: str
    policy_revision: str

    def __post_init__(self) -> None:
        _check_ascii_token(self.registry_id, max_len=_MAX_ID_LEN)
        if not _matches(_SCANNER_ID, self.scanner_id):
            raise ProvisionerError("invalid_argument")
        if not _matches(_PARSER_ID, self.parser_id):
            raise ProvisionerError("invalid_argument")
        _check_ascii_token(self.policy_revision, max_len=_MAX_POLICY_REV_LEN)


@dataclass(frozen=True, slots=True)
class KeyDelivery:
    """Immutable one-time key delivery receipt returned to an authorized peer."""

    dispatch_id: str
    key_role: str
    peer_role: str
    supervisor_epoch: int
    registry_id: str
    key_bytes: bytes = field(repr=False)
    remaining_ns: int

    def __post_init__(self) -> None:
        _check_ascii_token(self.dispatch_id, max_len=_MAX_ID_LEN)
        if type(self.key_role) is not str or self.key_role not in _KEY_ROLES:
            raise ProvisionerError("invalid_argument")
        if type(self.peer_role) is not str or self.peer_role not in _PEER_ROLES:
            raise ProvisionerError("invalid_argument")
        if self.peer_role not in _ROLE_DELIVERY_MATRIX[self.key_role]:
            raise ProvisionerError("invalid_argument")
        _check_epoch_arg(self.supervisor_epoch)
        _check_ascii_token(self.registry_id, max_len=_MAX_ID_LEN)
        if type(self.key_bytes) is not bytes or len(self.key_bytes) != _KEY_BYTE_LENGTH:
            raise ProvisionerError("invalid_argument")
        if type(self.remaining_ns) is not int or self.remaining_ns < 1:
            raise ProvisionerError("invalid_argument")


@dataclass(slots=True)
class _DispatchEntry:
    dispatch_id: str
    scope_digest: str
    registry_id: str
    deadline: DispatchDeadline
    job_expires_at: datetime
    scan_expires_at: datetime
    job_key: bytearray | None
    scan_key: bytearray | None
    delivered: set[tuple[str, str]]
    fenced: bool = False
    torn_down: bool = False


class DispatchProvisioner:
    """Single-supervisor per-dispatch HMAC key provisioner and binding store."""

    __slots__ = (
        "_supervisor_epoch",
        "_lock",
        "_peers",
        "_revoked_peers",
        "_registries",
        "_revoked_registries",
        "_last_wall",
        "_last_monotonic_ns",
        "_dispatches",
    )

    def __init__(
        self,
        *,
        supervisor_epoch: int,
        peers: Iterable[PeerIdentity],
        registries: Iterable[RegistryBinding],
    ) -> None:
        checked_epoch = _check_epoch_arg(supervisor_epoch)

        peer_list: list[PeerIdentity] | None = None
        try:
            peer_list = list(peers)
        except TypeError:
            peer_list = None
        if peer_list is None:
            raise ProvisionerError("invalid_argument")

        peer_map: dict[str, PeerIdentity] = {}
        for peer in peer_list:
            if type(peer) is not PeerIdentity or peer.role in peer_map:
                raise ProvisionerError("invalid_argument")
            peer_map[peer.role] = peer
        if len(peer_map) != len(_PEER_ROLES) or set(peer_map.keys()) != set(_PEER_ROLES):
            raise ProvisionerError("invalid_argument")

        registry_list: list[RegistryBinding] | None = None
        try:
            registry_list = list(registries)
        except TypeError:
            registry_list = None
        if registry_list is None or not registry_list:
            raise ProvisionerError("invalid_argument")

        registry_map: dict[str, RegistryBinding] = {}
        for binding in registry_list:
            if (
                type(binding) is not RegistryBinding
                or binding.registry_id in registry_map
            ):
                raise ProvisionerError("invalid_argument")
            registry_map[binding.registry_id] = binding

        self._supervisor_epoch = checked_epoch
        self._lock = threading.Lock()
        self._peers = peer_map
        self._revoked_peers: set[str] = set()
        self._registries = registry_map
        self._revoked_registries: set[str] = set()
        self._last_wall: datetime | None = None
        self._last_monotonic_ns: int | None = None
        self._dispatches: dict[str, _DispatchEntry] = {}

    def _check_clock_non_regression(
        self, now: datetime, now_monotonic_ns: int
    ) -> bool:
        if self._last_wall is not None and now < self._last_wall:
            return False
        if (
            self._last_monotonic_ns is not None
            and now_monotonic_ns < self._last_monotonic_ns
        ):
            return False
        return True

    def _advance_clock(self, now: datetime, now_monotonic_ns: int) -> None:
        self._last_wall = now
        self._last_monotonic_ns = now_monotonic_ns

    @staticmethod
    def _fence_entry(entry: _DispatchEntry) -> None:
        entry.fenced = True
        _zero_buffer(entry.job_key)
        _zero_buffer(entry.scan_key)
        entry.job_key = None
        entry.scan_key = None

    def provision_dispatch(
        self,
        *,
        supervisor_epoch: int,
        dispatch_id: str,
        scope_digest: str,
        registry_id: str,
        deadline: DispatchDeadline,
        job_expires_at: datetime,
        scan_expires_at: datetime,
        now: datetime,
        now_monotonic_ns: int,
    ) -> None:
        _check_epoch_arg(supervisor_epoch)
        _check_ascii_token(dispatch_id, max_len=_MAX_ID_LEN)
        _check_sha256(scope_digest)
        _check_ascii_token(registry_id, max_len=_MAX_ID_LEN)
        if type(deadline) is not DispatchDeadline:
            raise ProvisionerError("invalid_argument")
        if not _is_utc_datetime(job_expires_at) or not _is_utc_datetime(scan_expires_at):
            raise ProvisionerError("invalid_argument")
        _check_clock_types(now, now_monotonic_ns)

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ProvisionerError("epoch_mismatch")
            if registry_id not in self._registries:
                raise ProvisionerError("unknown_registry")
            if registry_id in self._revoked_registries:
                raise ProvisionerError("registry_revoked")
            if dispatch_id in self._dispatches:
                raise ProvisionerError("duplicate_dispatch")
            if not self._check_clock_non_regression(now, now_monotonic_ns):
                raise ProvisionerError("deadline_denied")

            remaining: int | None = None
            try:
                remaining = deadline.remaining_ns(
                    stage="parser",
                    now=now,
                    now_monotonic_ns=now_monotonic_ns,
                    job_expires_at=job_expires_at,
                    scan_expires_at=scan_expires_at,
                )
            except DispatchDeadlineError:
                remaining = None
            if remaining is None:
                raise ProvisionerError("deadline_denied")

            job_key = bytearray(secrets.token_bytes(_KEY_BYTE_LENGTH))
            scan_key = bytearray(secrets.token_bytes(_KEY_BYTE_LENGTH))
            while _same_signing_key(bytes(job_key), bytes(scan_key)):
                _zero_buffer(scan_key)
                scan_key = bytearray(secrets.token_bytes(_KEY_BYTE_LENGTH))

            self._advance_clock(now, now_monotonic_ns)
            self._dispatches[dispatch_id] = _DispatchEntry(
                dispatch_id=dispatch_id,
                scope_digest=scope_digest,
                registry_id=registry_id,
                deadline=deadline,
                job_expires_at=job_expires_at,
                scan_expires_at=scan_expires_at,
                job_key=job_key,
                scan_key=scan_key,
                delivered=set(),
            )

    def fetch_key(
        self,
        *,
        supervisor_epoch: int,
        dispatch_id: str,
        scope_digest: str,
        registry_id: str,
        key_role: str,
        peer: PeerIdentity,
        now: datetime,
        now_monotonic_ns: int,
    ) -> KeyDelivery:
        _check_epoch_arg(supervisor_epoch)
        _check_ascii_token(dispatch_id, max_len=_MAX_ID_LEN)
        _check_sha256(scope_digest)
        _check_ascii_token(registry_id, max_len=_MAX_ID_LEN)
        if type(key_role) is not str or key_role not in _KEY_ROLES:
            raise ProvisionerError("invalid_argument")
        if type(peer) is not PeerIdentity:
            raise ProvisionerError("invalid_argument")
        _check_clock_types(now, now_monotonic_ns)

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ProvisionerError("epoch_mismatch")

            pinned_peer = self._peers.get(peer.role)
            if (
                pinned_peer is None
                or peer.role in self._revoked_peers
                or not hmac.compare_digest(peer.endpoint_id, pinned_peer.endpoint_id)
                or not hmac.compare_digest(
                    peer.credential_digest, pinned_peer.credential_digest
                )
            ):
                raise ProvisionerError("peer_mismatch")

            if peer.role not in _ROLE_DELIVERY_MATRIX[key_role]:
                raise ProvisionerError("role_unauthorized")

            entry = self._dispatches.get(dispatch_id)
            if entry is None:
                raise ProvisionerError("unknown_dispatch")
            if entry.fenced or entry.torn_down:
                raise ProvisionerError("dispatch_fenced")
            if not hmac.compare_digest(scope_digest, entry.scope_digest):
                raise ProvisionerError("invalid_argument")
            if registry_id != entry.registry_id:
                raise ProvisionerError("invalid_argument")
            if entry.registry_id in self._revoked_registries:
                raise ProvisionerError("registry_revoked")

            delivery_key = (key_role, peer.role)
            if delivery_key in entry.delivered:
                raise ProvisionerError("already_delivered")

            if not self._check_clock_non_regression(now, now_monotonic_ns):
                self._fence_entry(entry)
                raise ProvisionerError("deadline_denied")

            remaining: int | None = None
            try:
                if key_role == "job":
                    remaining = entry.deadline.remaining_ns(
                        stage="scanner",
                        now=now,
                        now_monotonic_ns=now_monotonic_ns,
                        job_expires_at=entry.job_expires_at,
                    )
                else:
                    remaining = entry.deadline.remaining_ns(
                        stage="parser",
                        now=now,
                        now_monotonic_ns=now_monotonic_ns,
                        job_expires_at=entry.job_expires_at,
                        scan_expires_at=entry.scan_expires_at,
                    )
            except DispatchDeadlineError:
                remaining = None
            if remaining is None:
                self._fence_entry(entry)
                raise ProvisionerError("deadline_denied")

            key_buf = entry.job_key if key_role == "job" else entry.scan_key
            if key_buf is None:
                self._fence_entry(entry)
                raise ProvisionerError("dispatch_fenced")

            self._advance_clock(now, now_monotonic_ns)
            entry.delivered.add(delivery_key)
            return KeyDelivery(
                dispatch_id=entry.dispatch_id,
                key_role=key_role,
                peer_role=peer.role,
                supervisor_epoch=self._supervisor_epoch,
                registry_id=entry.registry_id,
                key_bytes=bytes(key_buf),
                remaining_ns=remaining,
            )

    def fence_dispatch(self, *, supervisor_epoch: int, dispatch_id: str) -> None:
        _check_epoch_arg(supervisor_epoch)
        _check_ascii_token(dispatch_id, max_len=_MAX_ID_LEN)

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ProvisionerError("epoch_mismatch")
            entry = self._dispatches.get(dispatch_id)
            if entry is None:
                raise ProvisionerError("unknown_dispatch")
            self._fence_entry(entry)

    def teardown_dispatch(self, *, supervisor_epoch: int, dispatch_id: str) -> None:
        _check_epoch_arg(supervisor_epoch)
        _check_ascii_token(dispatch_id, max_len=_MAX_ID_LEN)

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ProvisionerError("epoch_mismatch")
            entry = self._dispatches.get(dispatch_id)
            if entry is None:
                raise ProvisionerError("unknown_dispatch")
            entry.torn_down = True
            self._fence_entry(entry)

    def revoke_registry(
        self, *, supervisor_epoch: int, registry_id: str
    ) -> tuple[str, ...]:
        _check_epoch_arg(supervisor_epoch)
        _check_ascii_token(registry_id, max_len=_MAX_ID_LEN)

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ProvisionerError("epoch_mismatch")
            if registry_id not in self._registries:
                raise ProvisionerError("unknown_registry")
            self._revoked_registries.add(registry_id)
            newly_fenced: list[str] = []
            for entry in self._dispatches.values():
                if entry.registry_id == registry_id and not entry.fenced:
                    self._fence_entry(entry)
                    newly_fenced.append(entry.dispatch_id)
            return tuple(sorted(newly_fenced))

    def revoke_peer(
        self, *, supervisor_epoch: int, role: str
    ) -> tuple[str, ...]:
        _check_epoch_arg(supervisor_epoch)
        if type(role) is not str or role not in _PEER_ROLES:
            raise ProvisionerError("invalid_argument")

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ProvisionerError("epoch_mismatch")
            self._revoked_peers.add(role)
            newly_fenced: list[str] = []
            for entry in self._dispatches.values():
                if not entry.fenced:
                    self._fence_entry(entry)
                    newly_fenced.append(entry.dispatch_id)
            return tuple(sorted(newly_fenced))

    def is_dispatch_fenced(self, dispatch_id: str) -> bool:
        _check_ascii_token(dispatch_id, max_len=_MAX_ID_LEN)
        with self._lock:
            entry = self._dispatches.get(dispatch_id)
            if entry is None:
                raise ProvisionerError("unknown_dispatch")
            return entry.fenced

    def are_keys_erased(self, dispatch_id: str) -> bool:
        _check_ascii_token(dispatch_id, max_len=_MAX_ID_LEN)
        with self._lock:
            entry = self._dispatches.get(dispatch_id)
            if entry is None:
                raise ProvisionerError("unknown_dispatch")
            return entry.job_key is None and entry.scan_key is None

    def is_registry_revoked(self, registry_id: str) -> bool:
        _check_ascii_token(registry_id, max_len=_MAX_ID_LEN)
        with self._lock:
            if registry_id not in self._registries:
                raise ProvisionerError("unknown_registry")
            return registry_id in self._revoked_registries

    def is_peer_revoked(self, role: str) -> bool:
        if type(role) is not str or role not in _PEER_ROLES:
            raise ProvisionerError("invalid_argument")
        with self._lock:
            return role in self._revoked_peers
