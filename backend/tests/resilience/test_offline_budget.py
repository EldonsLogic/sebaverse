from concurrent.futures import ThreadPoolExecutor
import pytest
from modules.providers.offline_budget import OfflineBudget

D = 'a' * 64


def test_unknown_billing_stays_held_and_cannot_double_settle():
    ledger = OfflineBudget(100, 3)
    ledger.reserve('claude', D, 80)
    ledger.settle('claude', outcome='unknown')
    assert ledger.snapshot().held_micro_usd == 80
    with pytest.raises(ValueError):
        ledger.reserve('gemini', D, 21)
    with pytest.raises(ValueError):
        ledger.settle('claude', outcome='not_dispatched')


def test_account_usage_even_when_response_is_rejected_and_halt_overage():
    ledger = OfflineBudget(100, 3)
    ledger.reserve('one', D, 30)
    ledger.settle('one', outcome='usage', actual_micro_usd=40)
    assert ledger.snapshot().settled_micro_usd == 40
    assert ledger.snapshot().halted
    with pytest.raises(ValueError):
        ledger.reserve('two', D, 1)


def test_proven_no_dispatch_releases_money_but_not_attempt_limit():
    ledger = OfflineBudget(20, 1)
    ledger.reserve('one', D, 20)
    ledger.settle('one', outcome='not_dispatched')
    assert ledger.snapshot().held_micro_usd == 0
    with pytest.raises(ValueError):
        ledger.reserve('two', D, 1)


@pytest.mark.parametrize('digest', [D, 'b' * 64])
def test_duplicate_commands_never_authorize_another_dispatch(digest):
    ledger = OfflineBudget(100, 3)
    ledger.reserve('one', D, 20)
    with pytest.raises(ValueError):
        ledger.reserve('one', digest, 20)
    assert ledger.snapshot().attempts == 1


def test_cross_provider_race_uses_shared_cap():
    ledger = OfflineBudget(100, 20)
    def attempt(i):
        try:
            ledger.reserve(f'provider-{i}', D, 60)
            return True
        except ValueError:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(20))) == 1
    assert ledger.snapshot().held_micro_usd == 60


@pytest.mark.parametrize('bad', [True, -1, 0.5, float('nan'), float('inf'), '4'])
def test_invalid_money_is_refused(bad):
    with pytest.raises(ValueError):
        OfflineBudget(bad, 2)


def test_bad_settlement_does_not_lose_reservation():
    ledger = OfflineBudget(100, 2)
    ledger.reserve('one', D, 60)
    with pytest.raises(ValueError):
        ledger.settle('one', outcome='usage', actual_micro_usd=True)
    assert ledger.snapshot().held_micro_usd == 60
    ledger.settle('one', outcome='usage', actual_micro_usd=20)
    assert ledger.snapshot().settled_micro_usd == 20
    assert ledger.snapshot().held_micro_usd == 0
