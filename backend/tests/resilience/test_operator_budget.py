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


@pytest.mark.parametrize("retry_outcome", ["settled", "unknown"])
def test_diagnostic_retry_keeps_original_unknown_hold(tmp_path, retry_outcome):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    original = ledger.reserve(10_000)
    ledger.mark_unknown(original)
    path = directory / "ledger.json"
    original_entry = json.loads(path.read_bytes())["entries"][0]

    retry = EvaluationLedger(directory).reserve(10_000, diagnostic_retry=True)

    assert retry != original
    assert json.loads(path.read_bytes())["entries"][0] == original_entry
    assert ledger.snapshot() == {
        "spent_micro_usd": 0, "held_micro_usd": 20_000, "remaining_micro_usd": 29_980_000,
        "requests": 2, "blocked": True,
    }
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(10_000, diagnostic_retry=True)
    if retry_outcome == "settled":
        ledger.settle(retry, 100, _receipt("msg_retry"))
        assert ledger.snapshot()["held_micro_usd"] == 10_000
    else:
        ledger.mark_unknown(retry)
        assert ledger.snapshot()["held_micro_usd"] == 20_000

    reopened = EvaluationLedger(directory)
    with pytest.raises(EvaluationLedgerError):
        reopened.reserve(10_000, diagnostic_retry=True)
    with pytest.raises(EvaluationLedgerError):
        reopened.reserve(10_000)
    assert reopened.snapshot()["requests"] == 2


@pytest.mark.parametrize("prior_state", ["empty", "held", "settled"])
def test_diagnostic_retry_requires_one_unknown_request(tmp_path, prior_state):
    ledger = EvaluationLedger(tmp_path / "operator")
    if prior_state != "empty":
        reservation_id = ledger.reserve(10_000)
        if prior_state == "settled":
            ledger.settle(reservation_id, 100, _receipt())
    before = ledger.snapshot()
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(10_000, diagnostic_retry=True)
    assert ledger.snapshot() == before


@pytest.mark.parametrize(("amount", "retry_flag"), [
    (10_000, False), (10_000, 1), (10_000, "true"), (10_000, None),
    (9_999, True), (10_001, True),
])
def test_diagnostic_retry_requires_exact_flag_and_amount(tmp_path, amount, retry_flag):
    ledger = EvaluationLedger(tmp_path / "operator")
    ledger.mark_unknown(ledger.reserve(10_000))
    before = ledger.snapshot()
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(amount, diagnostic_retry=retry_flag)
    assert ledger.snapshot() == before


def test_concurrent_diagnostic_retries_have_one_winner(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.mark_unknown(ledger.reserve(10_000))

    def try_retry(_):
        try:
            return EvaluationLedger(directory).reserve(10_000, diagnostic_retry=True)
        except EvaluationLedgerError as error:
            assert str(error) == "Diagnostic retry unavailable"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_retry, range(2)))

    assert sum(result is not None for result in results) == 1
    assert ledger.snapshot()["requests"] == 2
    assert ledger.snapshot()["held_micro_usd"] == 20_000


def test_retry_refuses_non_smoke_initial_hold(tmp_path):
    ledger = EvaluationLedger(tmp_path / 'non-smoke')
    initial = ledger.reserve(100)
    ledger.mark_unknown(initial)
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(10_000, diagnostic_retry=True)
    assert ledger.snapshot()['held_micro_usd'] == 100
    assert ledger.snapshot()['requests'] == 1


def _two_attempts(ledger):
    first = ledger.reserve(10_000)
    ledger.mark_unknown(first)
    return first, ledger.reserve(10_000, diagnostic_retry=True)


def test_final_verification_keeps_both_unknown_holds(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    _, second = _two_attempts(ledger)
    ledger.mark_unknown(second)
    path = directory / "ledger.json"
    before = json.loads(path.read_bytes())["entries"]

    latest = EvaluationLedger(directory).reserve(10_000, final_verification=True)

    assert json.loads(path.read_bytes())["entries"][:2] == before
    assert latest not in {entry["id"] for entry in before}
    assert ledger.snapshot() == {
        "spent_micro_usd": 0, "held_micro_usd": 30_000, "remaining_micro_usd": 29_970_000,
        "requests": 3, "blocked": True,
    }
    ledger.mark_unknown(latest)
    with pytest.raises(EvaluationLedgerError, match="Final verification unavailable"):
        ledger.reserve(10_000, final_verification=True)


@pytest.mark.parametrize("state", ["empty", "sole_unknown", "second_held", "second_settled"])
def test_final_verification_requires_two_unknown_holds(tmp_path, state):
    ledger = EvaluationLedger(tmp_path / "operator")
    if state == "sole_unknown":
        ledger.mark_unknown(ledger.reserve(10_000))
    elif state != "empty":
        _, second = _two_attempts(ledger)
        if state == "second_settled":
            ledger.settle(second, 100, _receipt("msg_retry"))
    before = ledger.snapshot()
    with pytest.raises(EvaluationLedgerError, match="Final verification unavailable"):
        ledger.reserve(10_000, final_verification=True)
    assert ledger.snapshot() == before


@pytest.mark.parametrize(("amount", "diagnostic_retry", "final_verification"), [
    (10_000, False, False), (10_000, False, 1), (10_000, False, "true"),
    (10_000, False, None), (10_000, True, True), (9_999, False, True),
    (10_001, False, True),
])
def test_final_verification_requires_exact_selection(tmp_path, amount, diagnostic_retry, final_verification):
    ledger = EvaluationLedger(tmp_path / "operator")
    _, second = _two_attempts(ledger)
    ledger.mark_unknown(second)
    before = ledger.snapshot()
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(amount, diagnostic_retry=diagnostic_retry, final_verification=final_verification)
    assert ledger.snapshot() == before


def test_concurrent_final_verifications_have_one_winner(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    _, second = _two_attempts(ledger)
    ledger.mark_unknown(second)

    def try_final(_):
        try:
            return EvaluationLedger(directory).reserve(10_000, final_verification=True)
        except EvaluationLedgerError as error:
            assert str(error) == "Final verification unavailable"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_final, range(2)))

    assert sum(result is not None for result in results) == 1
    assert ledger.snapshot()["requests"] == 3


def test_private_response_is_durable_owner_only_and_never_overwritten(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    reservation = ledger.reserve(10_000)
    ledger.mark_unknown(reservation)
    data = b'{"id":"msg_test"}' + b" " * (131_072 - len(b'{"id":"msg_test"}'))
    ledger.save_private_response(reservation, data)
    response_path = directory / f".response-{reservation}.json"
    assert response_path.stat().st_mode & 0o777 == 0o600

    with pytest.raises(EvaluationLedgerError):
        ledger.save_private_response(reservation, b"{}")

    reopened = EvaluationLedger(directory)
    assert reopened.load_latest_response() == (reservation, data)
    reopened.settle(reservation, 100, _receipt("msg_test"))
    assert reopened.load_latest_response() == (reservation, data)
    ledger.reserve(10_000)
    with pytest.raises(EvaluationLedgerError):
        reopened.load_latest_response()


@pytest.mark.parametrize("data", [b"", b" " * 131_073, "{}"])
def test_invalid_private_response_size_or_type_is_rejected(tmp_path, data):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    reservation = ledger.reserve(10_000)
    with pytest.raises(EvaluationLedgerError, match="Invalid evaluation response size"):
        ledger.save_private_response(reservation, data)
    assert not (directory / f".response-{reservation}.json").exists()


def test_private_response_requires_known_unsettled_reservation(tmp_path):
    ledger = EvaluationLedger(tmp_path / "operator")
    reservation = ledger.reserve(10_000)
    with pytest.raises(EvaluationLedgerError, match="Unknown evaluation reservation"):
        ledger.save_private_response("a" * 32, b"{}")
    ledger.settle(reservation, 100, _receipt())
    with pytest.raises(EvaluationLedgerError, match="already settled"):
        ledger.save_private_response(reservation, b"{}")


@pytest.mark.parametrize("violation", ["symlink", "mode", "hardlink", "oversize", "empty"])
def test_private_response_load_rejects_unsafe_file(tmp_path, violation):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    reservation = ledger.reserve(10_000)
    ledger.save_private_response(reservation, b"{}")
    path = directory / f".response-{reservation}.json"
    alternate = tmp_path / "alternate"
    if violation == "symlink":
        path.rename(alternate)
        path.symlink_to(alternate)
    elif violation == "mode":
        path.chmod(0o644)
    elif violation == "hardlink":
        os.link(path, alternate)
    elif violation == "oversize":
        path.write_bytes(b" " * 131_073)
    else:
        path.write_bytes(b"")
    with pytest.raises(EvaluationLedgerError):
        ledger.load_latest_response()


def _three_attempts(ledger):
    first, second = _two_attempts(ledger)
    ledger.mark_unknown(second)
    third = ledger.reserve(10_000, final_verification=True)
    return first, second, third


def test_operator_diagnostic_keeps_all_prior_holds_and_is_single_use(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    _, _, third = _three_attempts(ledger)
    ledger.mark_unknown(third)
    path = directory / "ledger.json"
    before = json.loads(path.read_bytes())["entries"]
    reopened = EvaluationLedger(directory)

    with pytest.raises(EvaluationLedgerError, match="exhausted"):
        reopened.reserve(10_000)
    fourth = reopened.reserve(10_000, operator_diagnostic=True)

    assert json.loads(path.read_bytes())["entries"][:3] == before
    assert fourth not in {entry["id"] for entry in before}
    assert reopened.snapshot() == {
        "spent_micro_usd": 0, "held_micro_usd": 40_000, "remaining_micro_usd": 29_960_000,
        "requests": 4, "blocked": True,
    }
    reopened.mark_unknown(fourth)
    with pytest.raises(EvaluationLedgerError, match="Operator diagnostic unavailable"):
        reopened.reserve(10_000, operator_diagnostic=True)


@pytest.mark.parametrize("state", ["empty", "two_unknown", "third_held", "third_settled", "wrong_hold"])
def test_operator_diagnostic_requires_three_unknown_smoke_holds(tmp_path, state):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    if state == "two_unknown":
        _, second = _two_attempts(ledger)
        ledger.mark_unknown(second)
    elif state != "empty":
        _, _, third = _three_attempts(ledger)
        if state == "third_settled":
            ledger.settle(third, 100, _receipt("msg_third"))
        elif state == "wrong_hold":
            ledger.mark_unknown(third)
            path = directory / "ledger.json"
            saved = json.loads(path.read_bytes())
            saved["entries"][1]["reserved"] = 9_999
            path.write_text(json.dumps(saved))
    before = ledger.snapshot()
    with pytest.raises(EvaluationLedgerError, match="Operator diagnostic unavailable"):
        ledger.reserve(10_000, operator_diagnostic=True)
    assert ledger.snapshot() == before


@pytest.mark.parametrize(("amount", "options"), [
    (9_999, {"operator_diagnostic": True}),
    (10_001, {"operator_diagnostic": True}),
    (10_000, {"operator_diagnostic": 1}),
    (10_000, {"operator_diagnostic": "true"}),
    (10_000, {"operator_diagnostic": None}),
    (10_000, {"operator_diagnostic": True, "diagnostic_retry": True}),
    (10_000, {"operator_diagnostic": True, "final_verification": True}),
])
def test_operator_diagnostic_requires_exact_selection(tmp_path, amount, options):
    ledger = EvaluationLedger(tmp_path / "operator")
    _, _, third = _three_attempts(ledger)
    ledger.mark_unknown(third)
    before = ledger.snapshot()
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(amount, **options)
    assert ledger.snapshot() == before


def test_concurrent_operator_diagnostics_have_one_winner(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    _, _, third = _three_attempts(ledger)
    ledger.mark_unknown(third)

    def attempt(_):
        try:
            return EvaluationLedger(directory).reserve(10_000, operator_diagnostic=True)
        except EvaluationLedgerError as error:
            assert str(error) == "Operator diagnostic unavailable"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))

    assert sum(result is not None for result in results) == 1
    assert ledger.snapshot()["requests"] == 4


def test_scope_preserves_legacy_unknown_holds_and_survives_restart(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    original = ledger.reserve(10_000)
    ledger.mark_unknown(original)
    path = directory / "ledger.json"
    initial = json.loads(path.read_bytes())["entries"][0]
    ledger.open_scope("pack-v1", allow_prior_unknown=True)
    assert (directory / "scope-pack-v1.json").stat().st_mode & 0o777 == 0o600

    reopened = EvaluationLedger(directory)
    reopened.open_scope("pack-v1", allow_prior_unknown=True)
    attempt = reopened.reserve_scoped(8_000, "pack-v1", expected_index=0)
    reopened.save_private_response(attempt, b'{"id":"msg_scope"}')
    reopened.settle(attempt, 120, _receipt("msg_scope"))
    assert reopened.scope_snapshot("pack-v1") == {
        "attempts": 1, "spent_micro_usd": 120, "held_micro_usd": 0,
        "remaining_micro_usd": 249_880, "blocked": False,
    }
    assert json.loads(path.read_bytes())["entries"][0] == initial
    entries = reopened.scope_entries("pack-v1")
    assert [entry["id"] for entry in entries] == [attempt]
    entries[0]["usage"]["model"] = "changed"
    assert reopened.scope_entries("pack-v1")[0]["usage"]["model"] == _receipt()["model"]
    assert reopened.load_private_response(attempt) == b'{"id":"msg_scope"}'
    with pytest.raises(EvaluationLedgerError, match="attempt index changed"):
        reopened.reserve_scoped(8_000, "pack-v1", expected_index=0)
    with pytest.raises(EvaluationLedgerError, match="Conflicting"):
        reopened.open_scope("pack-v1", max_attempts=7, allow_prior_unknown=True)


@pytest.mark.parametrize(("limit", "cost", "attempts"), [(250_000, 10_000, 8), (100, 100, 1)])
def test_scope_attempt_and_cost_limits(tmp_path, limit, cost, attempts):
    ledger = EvaluationLedger(tmp_path / "operator")
    ledger.open_scope("pack", max_cost_micro_usd=limit)
    for index in range(attempts):
        attempt = ledger.reserve_scoped(cost, "pack", expected_index=index)
        ledger.settle(attempt, cost, _receipt(f"msg_scope_{index}"))
    assert ledger.scope_snapshot("pack")["blocked"]
    with pytest.raises(EvaluationLedgerError, match="exhausted or blocked"):
        ledger.reserve_scoped(1, "pack")


def test_scope_new_uncertainty_blocks_resumes_and_new_scopes(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.open_scope("pack")
    attempt = ledger.reserve_scoped(10_000, "pack")
    with pytest.raises(EvaluationLedgerError, match="unresolved"):
        ledger.open_scope("other", allow_prior_unknown=True)
    ledger.mark_unknown(attempt)
    reopened = EvaluationLedger(directory)
    reopened.open_scope("pack")
    assert reopened.scope_snapshot("pack")["blocked"]
    with pytest.raises(EvaluationLedgerError, match="exhausted or blocked"):
        reopened.reserve_scoped(10_000, "pack")
    with pytest.raises(EvaluationLedgerError, match="unresolved"):
        reopened.open_scope("other", allow_prior_unknown=True)
    with pytest.raises(EvaluationLedgerError, match="Diagnostic retry unavailable"):
        reopened.reserve(10_000, diagnostic_retry=True)


def test_scope_does_not_ignore_global_overage(tmp_path):
    ledger = EvaluationLedger(tmp_path / "operator")
    earlier = ledger.reserve(100)
    ledger.mark_unknown(earlier)
    with pytest.raises(EvaluationLedgerError, match="unresolved"):
        ledger.open_scope("pack")
    ledger.open_scope("pack", allow_prior_unknown=True)
    ledger.settle(earlier, 101, _receipt("msg_overage"))
    assert ledger.scope_snapshot("pack")["blocked"]
    with pytest.raises(EvaluationLedgerError, match="exhausted or blocked"):
        ledger.reserve_scoped(10_000, "pack")


def test_scope_grant_only_allows_legacy_unknowns_pinned_when_opened(tmp_path):
    ledger = EvaluationLedger(tmp_path / "operator")
    ledger.open_scope("pack", allow_prior_unknown=True)
    ledger.mark_unknown(ledger.reserve(10_000))
    assert ledger.scope_snapshot("pack")["blocked"]
    with pytest.raises(EvaluationLedgerError, match="exhausted or blocked"):
        ledger.reserve_scoped(10_000, "pack")


@pytest.mark.parametrize("problem", ["missing", "corrupt", "baseline", "symlink", "permissions"])
def test_scope_grant_fail_closed(tmp_path, problem):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.mark_unknown(ledger.reserve(10_000))
    ledger.open_scope("pack", allow_prior_unknown=True)
    ledger.reserve_scoped(10_000, "pack")
    grant = directory / "scope-pack.json"
    if problem == "missing":
        grant.unlink()
    elif problem == "corrupt":
        grant.write_bytes(grant.read_bytes().replace(b'"max_attempts":8', b'"max_attempts":7'))
    elif problem == "baseline":
        state_path = directory / "ledger.json"
        state = json.loads(state_path.read_bytes())
        state["entries"][0]["reserved"] -= 1
        state_path.write_text(json.dumps(state))
    elif problem == "symlink":
        alternate = tmp_path / "grant"
        grant.rename(alternate)
        grant.symlink_to(alternate)
    else:
        grant.chmod(0o644)
    with pytest.raises(EvaluationLedgerError):
        ledger.open_scope("pack", allow_prior_unknown=True)
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve_scoped(10_000, "pack")
    assert ledger.snapshot()["requests"] == 2


def test_scope_expected_index_stops_concurrent_case_replay(tmp_path):
    directory = tmp_path / "operator"
    ledger = EvaluationLedger(directory)
    ledger.open_scope("pack")

    def run(_):
        reopened = EvaluationLedger(directory)
        try:
            attempt = reopened.reserve_scoped(10_000, "pack", expected_index=0)
        except EvaluationLedgerError as error:
            assert str(error) == "Evaluation attempt index changed"
            return None
        reopened.settle(attempt, 100, _receipt("msg_unique"))
        return attempt

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, range(2)))
    assert sum(result is not None for result in results) == 1
    assert ledger.scope_snapshot("pack")["attempts"] == 1
    for index in (True, -1, 8, "1"):
        with pytest.raises(EvaluationLedgerError, match="Invalid evaluation attempt index"):
            ledger.reserve_scoped(10_000, "pack", expected_index=index)
