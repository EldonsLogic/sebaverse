import fcntl
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from modules.providers.operator_budget import EvaluationLedger, EvaluationLedgerError


def _receipt(message_id="msg_first"):
    return {
        "model": "claude-example-20261201", "message_id": message_id,
        "price_version": "claude-2026-12-11", "input_tokens": 100,
        "output_tokens": 50, "cache_read_tokens": 0, "cache_write_tokens": 0,
    }


def test_reopen_unknown_and_reconcile(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    assert ledger.snapshot() == {
        "spent_micro_usd": 0, "held_micro_usd": 0, "remaining_micro_usd": 30_000_000,
        "requests": 0, "blocked": False,
    }
    reservation_id = ledger.reserve(10_000)
    assert re.fullmatch(r"[0-9a-f]{32}", reservation_id)
    ledger = EvaluationLedger(directory)
    assert ledger.snapshot()["held_micro_usd"] == 10_000
    assert ledger.snapshot()["blocked"]
    with pytest.raises(EvaluationLedgerError, match="exhausted"):
        ledger.reserve(1)
    ledger.mark_unknown(reservation_id)
    ledger.mark_unknown(reservation_id)
    ledger = EvaluationLedger(directory)
    assert ledger.snapshot()["held_micro_usd"] == 10_000
    assert ledger.snapshot()["blocked"]
    with pytest.raises(EvaluationLedgerError, match="exhausted"):
        ledger.reserve(1)
    ledger.settle(reservation_id, 100, _receipt())
    ledger.settle(reservation_id, 100, _receipt())
    with pytest.raises(EvaluationLedgerError, match="Conflicting"):
        ledger.settle(reservation_id, 101, _receipt())
    with pytest.raises(EvaluationLedgerError):
        ledger.mark_unknown(reservation_id)
    assert EvaluationLedger(directory).snapshot() == {
        "spent_micro_usd": 100, "held_micro_usd": 0, "remaining_micro_usd": 29_999_900,
        "requests": 1, "blocked": False,
    }
    assert (directory / "ledger.json").stat().st_mode & 0o777 == 0o600


def test_duplicate_receipt_preserves_other_hold(tmp_path):
    ledger = EvaluationLedger(tmp_path / "operator")
    first = ledger.reserve(10_000)
    ledger.settle(first, 100, _receipt() | {"request_id": "req_first"})
    second = ledger.reserve(10_000)
    with pytest.raises(EvaluationLedgerError, match="Duplicate"):
        ledger.settle(second, 100, _receipt() | {"request_id": "req_second"})
    assert ledger.snapshot()["held_micro_usd"] == 10_000


@pytest.mark.parametrize("amount", [0, -1, 1_000_001, True, 1.0, "1000"])
def test_invalid_reservations(tmp_path, amount):
    ledger = EvaluationLedger(tmp_path / "operator")
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(amount)
    assert ledger.snapshot()["requests"] == 0


@pytest.mark.parametrize("changes", [
    {"price_version": None}, {"prompt": "unexpected-field"},
    {"message_id": None},
    {"request_id": "invalid request id"}, {"output_tokens": True},
    {"cache_read_tokens": 1_000_001}, {"input_tokens": -1},
])
def test_invalid_receipt_preserves_hold(tmp_path, changes):
    ledger = EvaluationLedger(tmp_path / "operator")
    reservation_id = ledger.reserve(10_000)
    with pytest.raises(EvaluationLedgerError):
        ledger.settle(reservation_id, 100, _receipt() | changes)
    assert ledger.snapshot()["held_micro_usd"] == 10_000


def test_missing_price_version_preserves_hold(tmp_path):
    ledger = EvaluationLedger(tmp_path / "operator")
    reservation_id = ledger.reserve(10_000)
    usage = _receipt()
    del usage["price_version"]
    with pytest.raises(EvaluationLedgerError):
        ledger.settle(reservation_id, 100, usage)
    assert ledger.snapshot()["held_micro_usd"] == 10_000


@pytest.mark.parametrize("cost", [10_001, 31_000_000])
def test_overage_is_recorded_and_blocks_further_reservations(tmp_path, cost):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    reservation_id = ledger.reserve(10_000)
    ledger.settle(reservation_id, cost, _receipt())
    ledger = EvaluationLedger(directory)
    state = ledger.snapshot()
    assert state["blocked"]
    assert state["spent_micro_usd"] == cost
    assert state["remaining_micro_usd"] == max(30_000_000 - cost, 0)
    with pytest.raises(EvaluationLedgerError, match="exhausted"):
        ledger.reserve(1)


@pytest.mark.parametrize(("amount", "allowed"), [(1_000_000, 30), (10_000, 60)])
def test_settled_requests_still_count_toward_both_caps(tmp_path, amount, allowed):
    ledger = EvaluationLedger(tmp_path / "operator")
    for index in range(allowed):
        reservation_id = ledger.reserve(amount)
        ledger.settle(reservation_id, amount, _receipt(f"msg_{index}"))
    state = ledger.snapshot()
    assert state["spent_micro_usd"] == amount * allowed
    assert state["requests"] == allowed
    assert state["blocked"]
    with pytest.raises(EvaluationLedgerError, match="exhausted"):
        ledger.reserve(1)


def test_concurrent_instances_allow_only_one_outstanding_hold(tmp_path):
    directory = tmp_path / "operator"

    def try_reserve(_):
        try:
            return EvaluationLedger(directory).reserve(10_000)
        except EvaluationLedgerError as error:
            assert "exhausted" in str(error)
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        reservation_ids = {value for value in pool.map(try_reserve, range(70)) if value}
    assert len(reservation_ids) == 1
    ledger = EvaluationLedger(directory)
    assert ledger.snapshot()["held_micro_usd"] == 10_000
    assert ledger.snapshot()["requests"] == 1
    assert ledger.snapshot()["blocked"]


@pytest.mark.parametrize("corruption", ["duplicate", "version", "oversize", "cost", "invalid_json"])
def test_malformed_state_fails_closed(tmp_path, corruption):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.reserve(10_000)
    path = directory / "ledger.json"
    state = json.loads(path.read_bytes())
    if corruption == "duplicate":
        raw = path.read_bytes().replace(b'"version":1', b'"version":1,"version":1')
    elif corruption == "version":
        raw = json.dumps(state | {"version": True}).encode()
    elif corruption == "oversize":
        raw = path.read_bytes() + b" " * 65_536
    elif corruption == "cost":
        state["entries"][0]["cost"] = 0
        raw = json.dumps(state).encode()
    else:
        raw = b"{"
    path.write_bytes(raw)
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(10_000)
    assert path.read_bytes() == raw


@pytest.mark.parametrize("name", ["ledger.json", "ledger.lock"])
def test_missing_after_initialization_fails_closed(tmp_path, name):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.reserve(10_000)
    (directory / name).unlink()
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(10_000)


@pytest.mark.parametrize(("name", "violation"), [
    (None, "mode"), (None, "symlink"),
    ("ledger.json", "mode"), ("ledger.json", "symlink"), ("ledger.json", "hardlink"),
    ("ledger.lock", "mode"), ("ledger.lock", "symlink"), ("ledger.lock", "hardlink"),
])
def test_storage_rejects_unsafe_paths(tmp_path, name, violation):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.reserve(10_000)
    path = directory if name is None else directory / name
    alternate = tmp_path / "moved"
    if violation == "mode":
        path.chmod(0o755 if name is None else 0o644)
    elif violation == "symlink":
        path.rename(alternate)
        path.symlink_to(alternate, target_is_directory=name is None)
    else:
        os.link(path, alternate)
    with pytest.raises(EvaluationLedgerError):
        ledger.snapshot()


def test_lock_wait_is_bounded(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.reserve(10_000)
    with (directory / "ledger.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        started = time.monotonic()
        with pytest.raises(EvaluationLedgerError, match="timed out"):
            ledger.reserve(10_000)
        assert time.monotonic() - started < 3
    assert ledger.snapshot()["requests"] == 1
