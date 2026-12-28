"""Durable single-host operator API evaluation budget for Linux and macOS.

All operators must use the same private directory on a local filesystem. This
ledger cannot account for calls made outside the evaluator or across hosts.
"""
import errno
import fcntl
import json
import os
import re
import stat
import time
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

CAP_MICRO_USD = 30_000_000
MAX_REQUESTS = 60
MAX_RESERVATION_MICRO_USD = 1_000_000
_MAX_BYTES = 65_536
_MAX_RESPONSE_BYTES = 131_072
_HEADER = {"version": 1, "cap_micro_usd": CAP_MICRO_USD, "max_requests": MAX_REQUESTS}
_ENTRY_KEYS = {"id", "reserved", "status", "cost", "usage"}
_ID = re.compile(r"[0-9a-f]{32}")
_SCOPE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
_SCOPE_MAX_ATTEMPTS = 8
_SCOPE_MAX_COST = 250_000
_SCOPE_KEYS = {
    "scope", "max_attempts", "max_cost_micro_usd", "allow_prior_unknown",
    "baseline_entry_ids", "allowed_prior_unknown_ids", "baseline_sha256",
}
_RECEIPT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
_STRING_FIELDS = {"model", "message_id", "price_version"}
_REQUIRED_COUNTS = {"input_tokens", "output_tokens"}
_OPTIONAL_COUNTS = {"cache_read_tokens", "cache_write_tokens"}
_READ_FLAGS = os.O_NOFOLLOW | os.O_NONBLOCK


class EvaluationLedgerError(RuntimeError):
    """Budget or ledger failure. Messages never include receipt values."""


def _require(valid, message="Malformed evaluation ledger"):
    if not valid:
        raise EvaluationLedgerError(message)


def _integer(value, low, high=None):
    return type(value) is int and value >= low and (high is None or value <= high)


def _matches(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _receipt(usage):
    message = "Invalid evaluation usage receipt"
    _require(type(usage) is dict, message)
    keys = usage.keys()
    required = _STRING_FIELDS | _REQUIRED_COUNTS
    strings = _STRING_FIELDS | {"request_id"}
    _require(required <= keys <= strings | _REQUIRED_COUNTS | _OPTIONAL_COUNTS, message)
    _require(all(_matches(usage[key], _RECEIPT_ID) for key in keys & strings), message)
    _require(all(_integer(usage[key], 0, 1_000_000) for key in keys - strings), message)


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _snapshot(entries):
    spent = held = 0
    overage = False
    for entry in entries:
        if entry["status"] == "settled":
            spent += entry["cost"]
            overage |= entry["cost"] > entry["reserved"]
        else:
            held += entry["reserved"]
    remaining = max(0, CAP_MICRO_USD - spent - held)
    return {
        "spent_micro_usd": spent,
        "held_micro_usd": held,
        "remaining_micro_usd": remaining,
        "requests": len(entries),
        "blocked": held > 0 or overage or remaining == 0 or len(entries) >= MAX_REQUESTS,
    }


def _validate(state):
    _require(type(state) is dict and state.keys() == _HEADER.keys() | {"entries"})
    _require(all(type(state[key]) is int and state[key] == value for key, value in _HEADER.items()))
    entries = state["entries"]
    _require(type(entries) is list and len(entries) <= MAX_REQUESTS)
    ids = set()
    receipts = set()
    for entry in entries:
        _require(type(entry) is dict and _ENTRY_KEYS <= entry.keys() <= _ENTRY_KEYS | {
            "scope", "cache_presence_preserved",
        })
        if "cache_presence_preserved" in entry:
            _require(entry["cache_presence_preserved"] is True and entry["status"] == "settled")
        if "scope" in entry:
            _require(_matches(entry["scope"], _SCOPE_ID))
        entry_id, reserved, status, cost, usage = (entry[key] for key in (
            "id", "reserved", "status", "cost", "usage",
        ))
        _require(_matches(entry_id, _ID) and entry_id not in ids)
        ids.add(entry_id)
        _require(_integer(reserved, 1, MAX_RESERVATION_MICRO_USD))
        _require(status in ("held", "unknown", "settled"))
        if status == "settled":
            _require(_integer(cost, 0))
            _receipt(usage)
            _require(usage["message_id"] not in receipts)
            receipts.add(usage["message_id"])
        else:
            _require(cost is None and usage is None)
    totals = _snapshot(entries)
    _require(
        totals["spent_micro_usd"] + totals["held_micro_usd"] <= CAP_MICRO_USD
        or any(entry["cost"] is not None and entry["cost"] > entry["reserved"] for entry in entries)
    )
    return entries


def _check_file(fd):
    info = os.fstat(fd)
    _require(
        stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_uid == os.geteuid() and info.st_nlink == 1,
        "Evaluation budget requires private owner-only files",
    )


def _lock(fd):
    deadline = time.monotonic() + 2
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError as error:
            if error.errno not in (errno.EAGAIN, errno.EACCES):
                raise
            if time.monotonic() >= deadline:
                raise EvaluationLedgerError("Evaluation budget lock timed out") from None
            time.sleep(0.01)


def _open_lock(directory_fd):
    flags = os.O_RDWR | _READ_FLAGS
    try:
        return os.open("ledger.lock", flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory_fd)
    except FileExistsError:
        return os.open("ledger.lock", flags, dir_fd=directory_fd)


def _scope_filename(scope_id):
    _require(_matches(scope_id, _SCOPE_ID), "Invalid evaluation scope ID")
    return f"scope-{scope_id}.json"


def _baseline_digest(entries):
    immutable = [[entry["id"], entry["reserved"], entry.get("scope")] for entry in entries]
    return sha256(json.dumps(immutable, separators=(",", ":")).encode()).hexdigest()


def _read_scope(directory_fd, scope_id, entries, *, missing_ok=False):
    try:
        fd = os.open(_scope_filename(scope_id), os.O_RDONLY | _READ_FLAGS, dir_fd=directory_fd)
    except FileNotFoundError:
        _require(
            missing_ok and all(entry.get("scope") != scope_id for entry in entries),
            "Evaluation scope grant is missing",
        )
        return None
    with os.fdopen(fd, "rb") as handle:
        _check_file(handle.fileno())
        raw = handle.read(_MAX_BYTES + 1)
    message = "Malformed evaluation scope grant"
    _require(len(raw) <= _MAX_BYTES, message)
    try:
        envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
        _require(type(envelope) is dict and envelope.keys() == {"grant", "sha256"}, message)
        grant = envelope["grant"]
        _require(envelope["sha256"] == sha256(_grant_bytes(grant)).hexdigest(), message)
    except (ValueError, RecursionError):
        raise EvaluationLedgerError(message) from None
    _require(type(grant) is dict and grant.keys() == _SCOPE_KEYS, message)
    _require(
        grant["scope"] == scope_id
        and _integer(grant["max_attempts"], 1, _SCOPE_MAX_ATTEMPTS)
        and _integer(grant["max_cost_micro_usd"], 1, _SCOPE_MAX_COST)
        and type(grant["allow_prior_unknown"]) is bool,
        message,
    )
    baseline_ids = grant["baseline_entry_ids"]
    allowed = grant["allowed_prior_unknown_ids"]
    _require(type(baseline_ids) is list and type(allowed) is list, message)
    baseline = entries[:len(baseline_ids)]
    _require(baseline_ids == [entry["id"] for entry in baseline], message)
    _require(grant["baseline_sha256"] == _baseline_digest(baseline), message)
    _require(all(entry.get("scope") != scope_id for entry in baseline), message)
    legacy = {entry["id"] for entry in baseline if "scope" not in entry}
    _require(
        all(_matches(entry_id, _ID) for entry_id in allowed)
        and len(set(allowed)) == len(allowed)
        and set(allowed) <= legacy
        and (grant["allow_prior_unknown"] or not allowed),
        message,
    )
    return grant


def _grant_bytes(grant):
    return json.dumps(grant, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()


def _write_private(directory_fd, filename, data):
    fd = os.open(
        filename, os.O_WRONLY | os.O_NOFOLLOW | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory_fd,
    )
    with os.fdopen(fd, "wb") as handle:
        os.fchmod(handle.fileno(), 0o600)
        _check_file(handle.fileno())
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.fsync(directory_fd)


def _scope_totals(grant, entries):
    scoped = [entry for entry in entries if entry.get("scope") == grant["scope"]]
    scope = _snapshot(scoped)
    global_totals = _snapshot(entries)
    remaining = max(0, grant["max_cost_micro_usd"] - scope["spent_micro_usd"] - scope["held_micro_usd"])
    allowed = set(grant["allowed_prior_unknown_ids"])
    unresolved = any(
        entry["status"] == "held" or (entry["status"] == "unknown" and entry["id"] not in allowed)
        for entry in entries
    )
    overage = any(entry["status"] == "settled" and entry["cost"] > entry["reserved"] for entry in entries)
    return {
        "attempts": len(scoped), "spent_micro_usd": scope["spent_micro_usd"],
        "held_micro_usd": scope["held_micro_usd"], "remaining_micro_usd": remaining,
        "blocked": (
            unresolved or overage or remaining == 0 or len(scoped) >= grant["max_attempts"]
            or global_totals["remaining_micro_usd"] == 0 or len(entries) >= MAX_REQUESTS
        ),
    }


class EvaluationLedger:
    """Reserve before dispatch and reconcile from validated provider receipts."""

    def __init__(self, directory: Path):
        self._directory = Path(directory).absolute()

    @contextmanager
    def _transaction(self):
        try:
            try:
                self._directory.mkdir(mode=0o700)
            except FileExistsError:
                pass
            directory_fd = os.open(self._directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                info = os.fstat(directory_fd)
                _require(
                    stat.S_IMODE(info.st_mode) == 0o700 and info.st_uid == os.geteuid(),
                    "Evaluation budget requires a private owner-only directory",
                )
                lock_fd = _open_lock(directory_fd)
                try:
                    _check_file(lock_fd)
                    _lock(lock_fd)
                    marker = os.read(lock_fd, 2)
                    _require(marker in (b"", b"1"))
                    entries = self._read(directory_fd, marker)
                    yield directory_fd, lock_fd, marker, entries
                finally:
                    os.close(lock_fd)
            finally:
                os.close(directory_fd)
        except OSError as error:
            raise EvaluationLedgerError(
                f"Evaluation budget storage unavailable (errno {error.errno})",
            ) from None

    @staticmethod
    def _read(directory_fd, marker):
        try:
            fd = os.open("ledger.json", os.O_RDONLY | _READ_FLAGS, dir_fd=directory_fd)
        except FileNotFoundError:
            _require(not marker, "Initialized evaluation ledger is missing")
            return []
        with os.fdopen(fd, "rb") as handle:
            _check_file(handle.fileno())
            _require(marker == b"1", "Evaluation ledger lock is uninitialized")
            data = handle.read(_MAX_BYTES + 1)
        _require(len(data) <= _MAX_BYTES)
        try:
            state = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)
            return _validate(state)
        except (ValueError, RecursionError):
            raise EvaluationLedgerError("Malformed evaluation ledger") from None

    def _write(self, directory_fd, lock_fd, marker, entries):
        try:
            data = json.dumps({**_HEADER, "entries": entries}, separators=(",", ":"), allow_nan=False)
        except ValueError:
            raise EvaluationLedgerError("Invalid evaluation ledger values") from None
        _require(len(data) <= _MAX_BYTES)
        if not marker:
            # Persist the initialization marker before issuing the first hold.
            # If a crash leaves the file absent, subsequent requests fail closed.
            _require(os.write(lock_fd, b"1") == 1)
            os.fsync(lock_fd)
            os.fsync(directory_fd)
            parent_fd = os.open(self._directory.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(parent_fd)
            finally:
                os.close(parent_fd)
        temporary = f".ledger-{uuid4().hex}.tmp"
        fd = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600, dir_fd=directory_fd,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, "ledger.json", src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
            os.fsync(directory_fd)
        finally:
            try:
                os.unlink(temporary, dir_fd=directory_fd)
            except FileNotFoundError:
                pass

    def reserve(
        self, amount_micro_usd, *, diagnostic_retry=False, final_verification=False,
        operator_diagnostic=False,
    ):
        _require(
            _integer(amount_micro_usd, 1, MAX_RESERVATION_MICRO_USD),
            "Invalid evaluation reservation amount",
        )
        _require(type(diagnostic_retry) is bool, "Invalid diagnostic retry selection")
        _require(type(final_verification) is bool, "Invalid final verification selection")
        _require(type(operator_diagnostic) is bool, "Invalid operator diagnostic selection")
        selections = (diagnostic_retry, final_verification, operator_diagnostic)
        _require(sum(selections) <= 1, "Conflicting evaluation selections")
        explicit = any(selections)
        with self._transaction() as (directory_fd, lock_fd, marker, entries):
            state = _snapshot(entries)
            if explicit:
                alternatives = (
                    "Diagnostic retry unavailable",
                    "Final verification unavailable",
                    "Operator diagnostic unavailable",
                )
                selection = selections.index(True)
                # The prior attempts must all be uncertain and their holds stay intact.
                # The exact count makes each allowance single-use.
                _require(
                    amount_micro_usd == 10_000 and len(entries) == selection + 1
                    and all(entry["status"] == "unknown" and entry["reserved"] == 10_000
                            and "scope" not in entry
                            for entry in entries),
                    alternatives[selection],
                )
            _require(
                (explicit or not state["blocked"])
                and len(entries) < MAX_REQUESTS
                and amount_micro_usd <= state["remaining_micro_usd"],
                "Evaluation budget exhausted",
            )
            reservation_id = uuid4().hex
            entries.append({
                "id": reservation_id, "reserved": amount_micro_usd, "status": "held",
                "cost": None, "usage": None,
            })
            self._write(directory_fd, lock_fd, marker, entries)
            return reservation_id

    def open_scope(
        self, scope_id, *, max_attempts=_SCOPE_MAX_ATTEMPTS,
        max_cost_micro_usd=_SCOPE_MAX_COST, allow_prior_unknown=False,
    ):
        """Pin a campaign's limits and preexisting legacy unknown holds."""
        filename = _scope_filename(scope_id)
        _require(
            _integer(max_attempts, 1, _SCOPE_MAX_ATTEMPTS)
            and _integer(max_cost_micro_usd, 1, _SCOPE_MAX_COST)
            and type(allow_prior_unknown) is bool,
            "Invalid evaluation scope limits",
        )
        config = {
            "scope": scope_id, "max_attempts": max_attempts, "max_cost_micro_usd": max_cost_micro_usd,
            "allow_prior_unknown": allow_prior_unknown,
        }
        with self._transaction() as (directory_fd, lock_fd, marker, entries):
            existing = _read_scope(directory_fd, scope_id, entries, missing_ok=True)
            if existing is not None:
                _require(all(existing[key] == value for key, value in config.items()),
                         "Conflicting evaluation scope limits")
                return
            unknown = [entry for entry in entries if entry["status"] == "unknown"]
            _require(
                all(entry["status"] != "held" for entry in entries)
                and (not unknown or (allow_prior_unknown and all("scope" not in entry for entry in unknown))),
                "Evaluation scope blocked by unresolved reservations",
            )
            grant = {
                **config,
                "baseline_entry_ids": [entry["id"] for entry in entries],
                "allowed_prior_unknown_ids": [entry["id"] for entry in unknown],
                "baseline_sha256": _baseline_digest(entries),
            }
            if not marker:
                self._write(directory_fd, lock_fd, marker, entries)
            envelope = {"grant": grant, "sha256": sha256(_grant_bytes(grant)).hexdigest()}
            _write_private(directory_fd, filename, _grant_bytes(envelope))

    def reserve_scoped(self, amount_micro_usd, scope_id, *, expected_index=None):
        """Reserve one paid attempt against both the scope and global limits."""
        _require(_integer(amount_micro_usd, 1, MAX_RESERVATION_MICRO_USD),
                 "Invalid evaluation reservation amount")
        _require(expected_index is None or _integer(expected_index, 0, _SCOPE_MAX_ATTEMPTS - 1),
                 "Invalid evaluation attempt index")
        with self._transaction() as (directory_fd, lock_fd, marker, entries):
            grant = _read_scope(directory_fd, scope_id, entries)
            totals = _scope_totals(grant, entries)
            _require(expected_index is None or expected_index == totals["attempts"],
                     "Evaluation attempt index changed")
            _require(
                not totals["blocked"] and amount_micro_usd <= totals["remaining_micro_usd"]
                and amount_micro_usd <= _snapshot(entries)["remaining_micro_usd"],
                "Evaluation scope exhausted or blocked",
            )
            reservation_id = uuid4().hex
            entries.append({
                "id": reservation_id, "reserved": amount_micro_usd, "status": "held",
                "cost": None, "usage": None, "scope": scope_id,
            })
            self._write(directory_fd, lock_fd, marker, entries)
            return reservation_id

    def scope_snapshot(self, scope_id):
        with self._transaction() as (directory_fd, _, _, entries):
            return _scope_totals(_read_scope(directory_fd, scope_id, entries), entries)

    def scope_entries(self, scope_id):
        with self._transaction() as (directory_fd, _, _, entries):
            _read_scope(directory_fd, scope_id, entries)
            # Every transaction decodes a fresh copy, including nested receipt fields.
            return [entry for entry in entries if entry.get("scope") == scope_id]

    @staticmethod
    def _entry(entries, reservation_id):
        _require(_matches(reservation_id, _ID), "Invalid evaluation reservation ID")
        for entry in entries:
            if entry["id"] == reservation_id:
                return entry
        raise EvaluationLedgerError("Unknown evaluation reservation")

    def mark_unknown(self, reservation_id):
        with self._transaction() as (directory_fd, lock_fd, marker, entries):
            entry = self._entry(entries, reservation_id)
            _require(entry["status"] != "settled", "Evaluation reservation already settled")
            if entry["status"] == "held":
                entry["status"] = "unknown"
                self._write(directory_fd, lock_fd, marker, entries)

    def settle(self, reservation_id, cost_micro_usd, usage, *, cache_presence_preserved=False):
        # Older entries and the frozen smoke adapter may represent missing counts as zeros.
        _require(type(cache_presence_preserved) is bool, "Invalid cache provenance")
        _require(_integer(cost_micro_usd, 0), "Invalid evaluation settlement cost")
        _require(type(usage) is dict, "Invalid evaluation usage receipt")
        usage = usage.copy()
        _receipt(usage)
        with self._transaction() as (directory_fd, lock_fd, marker, entries):
            entry = self._entry(entries, reservation_id)
            if entry["status"] == "settled":
                _require(
                    (entry["cost"], entry["usage"], entry.get("cache_presence_preserved", False))
                    == (cost_micro_usd, usage, cache_presence_preserved),
                    "Conflicting evaluation settlement",
                )
                return
            _require(
                all(other["usage"] is None or other["usage"]["message_id"] != usage["message_id"]
                    for other in entries),
                "Duplicate evaluation receipt",
            )
            entry.update(status="settled", cost=cost_micro_usd, usage=usage)
            if cache_presence_preserved:
                entry["cache_presence_preserved"] = True
            self._write(directory_fd, lock_fd, marker, entries)

    def snapshot(self):
        with self._transaction() as (_, _, _, entries):
            return _snapshot(entries)

    def usage_report(self):
        """Aggregate one validated snapshot without changing ledger entries."""
        def counters():
            return {
                "settled_requests": 0, "cost_micro_usd": 0,
                "input_tokens": 0, "output_tokens": 0,
                **{key: {"tokens": 0, "receipts_recorded": 0, "receipts_missing": 0, "receipts_unverified": 0}
                   for key in ("cache_read_tokens", "cache_write_tokens")},
            }

        def add(target, entry):
            usage = entry["usage"]
            target["settled_requests"] += 1
            target["cost_micro_usd"] += entry["cost"]
            for key in ("input_tokens", "output_tokens"):
                target[key] += usage[key]
            for key in ("cache_read_tokens", "cache_write_tokens"):
                if usage.get(key) == 0 and "cache_presence_preserved" not in entry:
                    target[key]["receipts_unverified"] += 1
                elif key in usage:
                    target[key]["tokens"] += usage[key]
                    target[key]["receipts_recorded"] += 1
                else:
                    target[key]["receipts_missing"] += 1

        with self._transaction() as (_, _, marker, entries):
            states = {
                "settled": {"requests": 0, "cost_micro_usd": 0},
                "held": {"requests": 0, "reserved_micro_usd": 0},
                "unknown": {"requests": 0, "reserved_micro_usd": 0},
            }
            groups = {}
            totals = counters()
            scoped = 0
            above_reservation = False
            for entry in entries:
                state = states[entry["status"]]
                state["requests"] += 1
                scoped += int("scope" in entry)
                if entry["status"] != "settled":
                    state["reserved_micro_usd"] += entry["reserved"]
                    continue
                state["cost_micro_usd"] += entry["cost"]
                above_reservation |= entry["cost"] > entry["reserved"]
                key = (entry["usage"]["model"], entry["usage"]["price_version"])
                add(groups.setdefault(key, counters()), entry)
                add(totals, entry)
            budget = _snapshot(entries)
            reasons = [reason for reason, applies in (
                ("outstanding_reservations", budget["held_micro_usd"] > 0),
                ("settlement_above_reservation", above_reservation),
                ("allowance_exhausted", budget["remaining_micro_usd"] == 0),
                ("request_limit_reached", len(entries) >= MAX_REQUESTS),
            ) if applies]
            return {
                "version": 1, "accounting_scope": "single_host_operator_evaluation",
                "initialized": marker == b"1", "currency": "USD", "amount_unit": "micro_usd",
                "limits": {"cap_micro_usd": CAP_MICRO_USD, "max_requests": MAX_REQUESTS,
                           "max_reservation_micro_usd": MAX_RESERVATION_MICRO_USD},
                "budget": budget, "default_guard_reasons": reasons,
                "remaining_request_slots": MAX_REQUESTS - len(entries),
                "states": states,
                "scope_counts": {"scoped": scoped, "unscoped": len(entries) - scoped},
                "unmeasured_usage_entries": states["held"]["requests"] + states["unknown"]["requests"],
                "provider_attribution": "not_recorded_in_ledger",
                "recorded_usage": {
                    "totals": totals,
                    "by_model_price_version": [
                        {"model": model, "price_version": price, **value}
                        for (model, price), value in sorted(groups.items())
                    ],
                },
            }

    def save_private_response(self, reservation_id, data: bytes):
        """Persist pre-sanitized response bytes once, before settling the hold."""
        _require(
            type(data) is bytes and 0 < len(data) <= _MAX_RESPONSE_BYTES,
            "Invalid evaluation response size",
        )
        with self._transaction() as (directory_fd, _, _, entries):
            entry = self._entry(entries, reservation_id)
            _require(entry["status"] != "settled", "Evaluation reservation already settled")
            _write_private(directory_fd, f".response-{reservation_id}.json", data)

    def load_latest_response(self):
        """Load only the response associated with the most recent reservation."""
        with self._transaction() as (directory_fd, _, _, entries):
            _require(entries, "No evaluation reservation")
            reservation_id = entries[-1]["id"]
            return reservation_id, self._read_response(directory_fd, reservation_id)

    def load_private_response(self, reservation_id):
        with self._transaction() as (directory_fd, _, _, entries):
            self._entry(entries, reservation_id)
            return self._read_response(directory_fd, reservation_id)

    @staticmethod
    def _read_response(directory_fd, reservation_id):
        fd = os.open(f".response-{reservation_id}.json", os.O_RDONLY | _READ_FLAGS, dir_fd=directory_fd)
        with os.fdopen(fd, "rb") as handle:
            _check_file(handle.fileno())
            data = handle.read(_MAX_RESPONSE_BYTES + 1)
        _require(0 < len(data) <= _MAX_RESPONSE_BYTES, "Invalid evaluation response size")
        return data
