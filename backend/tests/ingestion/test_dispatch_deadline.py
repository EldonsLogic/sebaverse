"""Exercise issuance-fixed timing with authored clock and envelope fixtures."""

from datetime import datetime, timedelta, timezone

import pytest

from workers.parser.dispatch_deadline import DispatchDeadline, DispatchDeadlineError


ISSUED_AT = datetime(2026, 11, 29, 9, 30, tzinfo=timezone.utc)
ISSUED_MONOTONIC_NS = 5_000_000_000
SECOND_NS = 1_000_000_000


def wall(seconds):
    return ISSUED_AT + timedelta(seconds=seconds)


def monotonic(seconds):
    return ISSUED_MONOTONIC_NS + seconds * SECOND_NS


def issue(*, cutoff=wall(300), at=ISSUED_AT, tick=ISSUED_MONOTONIC_NS):
    return DispatchDeadline.issue(issued_at=at, issued_monotonic_ns=tick, authority_cutoff=cutoff)


def remaining(deadline, *, at=ISSUED_AT, tick=ISSUED_MONOTONIC_NS, stage="staging", **expiries):
    return deadline.remaining_ns(stage=stage, now=at, now_monotonic_ns=tick, **expiries)


def reject(code, operation, *args, **kwargs):
    with pytest.raises(DispatchDeadlineError) as caught:
        operation(*args, **kwargs)
    assert caught.value.code == str(caught.value) == code


@pytest.mark.parametrize(("cutoff", "expected"), [(300, 120), (120, 120), (45, 45)])
def test_fixed_deadline_caps_issuance_at_earliest_authority(cutoff, expected):
    deadline = issue(cutoff=wall(cutoff))
    assert deadline.expires_at == wall(expected)
    assert remaining(deadline) == expected * SECOND_NS


@pytest.mark.parametrize("cutoff", [wall(0), wall(-1)])
def test_issuance_requires_a_future_authority_cutoff(cutoff):
    reject("invalid_authority_cutoff", issue, cutoff=cutoff)


def test_early_authority_cutoff_is_safe_near_datetime_limit():
    cutoff = datetime.max.replace(tzinfo=timezone.utc)
    at = cutoff - timedelta(microseconds=1)
    deadline = issue(cutoff=cutoff, at=at)
    assert deadline.expires_at == cutoff
    assert remaining(deadline, at=at) == 1_000


def test_direct_construction_cannot_supply_an_unvalidated_deadline():
    reject("invalid_clock", DispatchDeadline,
           issued_at=ISSUED_AT, issued_monotonic_ns=True, authority_cutoff=wall(300))
    with pytest.raises(TypeError):
        DispatchDeadline(issued_at=ISSUED_AT, issued_monotonic_ns=ISSUED_MONOTONIC_NS,
                         authority_cutoff=wall(300), expires_at=wall(300))


@pytest.mark.parametrize(("stage", "expiries", "effective_cutoff"), [
    pytest.param("staging", {}, 45, id="dispatch-cutoff"),
    pytest.param("scanner", {"job_expires_at": wall(35)}, 35, id="job-cutoff"),
    pytest.param("parser", {"job_expires_at": wall(35), "scan_expires_at": wall(20)}, 20, id="scan-cutoff"),
    pytest.param("acceptance", {"job_expires_at": wall(20), "scan_expires_at": wall(35)}, 20, id="earlier-job-cutoff"),
])
def test_stages_use_earliest_expiry_and_deny_wall_clock_equality(stage, expiries, effective_cutoff):
    deadline = issue(cutoff=wall(45))
    just_before = wall(effective_cutoff) - timedelta(microseconds=1)
    assert remaining(deadline, stage=stage, at=just_before, **expiries) == 1_000
    reject("expired", remaining, deadline, stage=stage, at=wall(effective_cutoff), **expiries)


@pytest.mark.parametrize(("cutoff", "stage", "expiries", "effective_cutoff"), [
    pytest.param(300, "staging", {}, 120, id="dispatch-budget"),
    pytest.param(45, "staging", {}, 45, id="authority-budget"),
    pytest.param(45, "parser", {"job_expires_at": wall(35), "scan_expires_at": wall(20)}, 20, id="scan-budget"),
])
def test_monotonic_remaining_denies_equality_even_if_wall_time_stands_still(
    cutoff, stage, expiries, effective_cutoff,
):
    deadline = issue(cutoff=wall(cutoff))
    limit_tick = monotonic(effective_cutoff)
    assert remaining(deadline, tick=limit_tick - 1, stage=stage, **expiries) == 1
    reject("expired", remaining, deadline, tick=limit_tick, stage=stage, **expiries)


def test_repeated_verification_cannot_extend_original_dispatch():
    deadline = issue()
    expiry = {"job_expires_at": wall(120)}
    assert remaining(deadline, stage="scanner", at=wall(90), tick=monotonic(90), **expiry) == 30 * SECOND_NS
    # The delayed job's expiry would fit a new 120-second window starting at verification.
    reject("invalid_envelope_expiry", remaining, deadline, stage="scanner",
           at=wall(90), tick=monotonic(90), job_expires_at=wall(125))
    assert remaining(deadline, stage="scanner", at=wall(119), tick=monotonic(119), **expiry) == SECOND_NS
    reject("expired", remaining, deadline, stage="scanner", at=wall(120), tick=monotonic(120), **expiry)
    assert deadline.expires_at == wall(120)


@pytest.mark.parametrize("clock", [
    pytest.param({"at": wall(-1)}, id="wall-before-issuance"),
    pytest.param({"tick": ISSUED_MONOTONIC_NS - 1}, id="monotonic-before-issuance"),
])
def test_clocks_older_than_issuance_fail_closed(clock):
    reject("clock_rollback", remaining, issue(), **clock)


def test_wall_clock_rollback_after_issuance_cannot_restore_elapsed_budget():
    deadline = issue(cutoff=wall(20))
    assert remaining(deadline, at=wall(16), tick=monotonic(16)) == 4 * SECOND_NS
    assert remaining(deadline, at=wall(10), tick=monotonic(19)) == SECOND_NS
    reject("expired", remaining, deadline, at=wall(11), tick=monotonic(20))


@pytest.mark.parametrize("clock", [
    pytest.param(True, id="bool"),
    pytest.param(-1, id="negative"),
    pytest.param(5_000_000_000.0, id="float"),
    pytest.param(float("nan"), id="nan"),
    pytest.param(float("inf"), id="infinite"),
    pytest.param(float("-inf"), id="negative-infinite"),
    pytest.param(2**63, id="out-of-range"),
    pytest.param("synthetic-clock-input", id="string"),
])
def test_malformed_monotonic_clocks_fail_closed_with_bounded_codes(clock):
    reject("invalid_clock", issue, tick=clock)
    reject("invalid_clock", remaining, issue(), tick=clock)


@pytest.mark.parametrize("clock", [
    pytest.param(ISSUED_AT.replace(tzinfo=None), id="naive-datetime"),
    pytest.param(ISSUED_AT.astimezone(timezone(timedelta(hours=2))), id="non-utc"),
    pytest.param(ISSUED_AT.replace(fold=1), id="fold"),
    pytest.param(True, id="bool"),
    pytest.param("synthetic-clock-input", id="string"),
])
def test_malformed_wall_times_fail_closed_with_bounded_codes(clock):
    reject("invalid_clock", issue, at=clock)
    reject("invalid_clock", remaining, issue(), at=clock)
    reject("invalid_authority_cutoff", issue, cutoff=clock)
    reject("invalid_envelope_expiry", remaining, issue(), stage="scanner", job_expires_at=clock)
    reject("invalid_envelope_expiry", remaining, issue(),
           stage="parser", job_expires_at=wall(20), scan_expires_at=clock)


@pytest.mark.parametrize(("stage", "expiries"), [
    pytest.param("staging", {"job_expires_at": wall(20)}, id="staging-with-job"),
    pytest.param("scanner", {}, id="scanner-without-job"),
    pytest.param("scanner", {"job_expires_at": wall(20), "scan_expires_at": wall(20)}, id="scanner-with-scan"),
    pytest.param("parser", {"job_expires_at": wall(20)}, id="parser-without-scan"),
    pytest.param("acceptance", {"scan_expires_at": wall(20)}, id="acceptance-without-job"),
    pytest.param("parser", {"job_expires_at": wall(20), "scan_expires_at": wall(46)}, id="scan-exceeds-dispatch"),
    pytest.param("scanner", {"job_expires_at": wall(0)}, id="job-expires-at-issuance"),
])
def test_inapplicable_or_out_of_range_envelope_expiry_denies(stage, expiries):
    reject("invalid_envelope_expiry", remaining, issue(cutoff=wall(45)), stage=stage, **expiries)


def test_unknown_stage_denies_with_bounded_code():
    reject("invalid_stage", remaining, issue(), stage="synthetic-stage-input")
