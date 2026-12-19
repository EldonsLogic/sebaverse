import importlib.util
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import warnings

import pytest


@pytest.fixture
def command(monkeypatch):
    path = Path(__file__).resolve().parents[3] / 'tools/provider_connection_smoke.py'
    spec = importlib.util.spec_from_file_location('operator_smoke_command_tests', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Command tests fake dispatch and credentials; exercise them inside the
    # historical reviewed tariff window, independent of the machine's date.
    reviewed_price = module.price_review_current
    monkeypatch.setattr(module, 'price_review_current',
                        lambda: reviewed_price(datetime(2026, 12, 17, 12, tzinfo=timezone.utc)))
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    return module


def test_command_default_cannot_prompt_or_dispatch(command, monkeypatch, capsys):
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: pytest.fail('Key prompt in dry run'))
    assert command.main([]) == 0
    assert 'dry_run' in capsys.readouterr().out


def test_hidden_key_is_environment_only_and_removed(command, monkeypatch, capsys):
    fake = 'synthetic-operator-credential-only'
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.sys, 'stderr', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: fake)
    calls = []
    def run(**kwargs):
        assert command.os.environ['ANTHROPIC_API_KEY'] == fake
        calls.append(kwargs)
        return {'status': 'passed'}
    monkeypatch.setattr(command, 'run_smoke', run)
    assert command.main(['--live']) == 0
    assert calls == [{'live': True}]
    assert 'ANTHROPIC_API_KEY' not in command.os.environ
    assert fake not in capsys.readouterr().out


def test_key_prompt_never_falls_back_to_echo(command, monkeypatch, capsys):
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.sys, 'stderr', SimpleNamespace(isatty=lambda: True))
    reached = []
    def prompt(*args):
        warnings.warn('synthetic fallback warning', command.getpass.GetPassWarning)
        reached.append(True)
        return 'never-return-this-key'
    monkeypatch.setattr(command.getpass, 'getpass', prompt)
    monkeypatch.setattr(command, 'run_smoke', lambda **k: pytest.fail('Prompt failure dispatched'))
    assert command.main(['--live']) == 1
    assert reached == []
    assert 'ANTHROPIC_API_KEY' not in command.os.environ
    assert 'local_operator_error' in capsys.readouterr().out


def test_noninteractive_live_without_key_refuses(command, monkeypatch, capsys):
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(command, 'run_smoke', lambda **k: pytest.fail('Noninteractive dispatch'))
    assert command.main(['--live']) == 1
    assert 'interactive_key_required' in capsys.readouterr().out


def test_bad_cli_options_do_not_echo_potential_secret(command, capsys):
    with pytest.raises(SystemExit) as caught:
        command.main(['--key', 'synthetic-never-echo-marker'])
    assert caught.value.code == 2
    assert 'synthetic-never-echo-marker' not in capsys.readouterr().err


@pytest.mark.parametrize('flag', ['--l', '--li', '--liv'])
def test_billed_activation_flag_cannot_be_abbreviated(command, flag):
    with pytest.raises(SystemExit) as caught:
        command.main([flag])
    assert caught.value.code == 2


def test_default_budget_path_is_shared_across_checkouts(tmp_path, monkeypatch):
    from modules.providers import api_smoke
    from types import SimpleNamespace
    monkeypatch.setattr(api_smoke.pwd, 'getpwuid', lambda uid: SimpleNamespace(pw_dir=str(tmp_path)))
    monkeypatch.setattr(api_smoke.sys, 'platform', 'darwin')
    locations = []
    monkeypatch.setattr(api_smoke, 'EvaluationLedger', lambda path: locations.append(path) or path)
    first = api_smoke._default_ledger()
    monkeypatch.setattr(api_smoke, '__file__', '/some/other/checkout/backend/modules/providers/api_smoke.py')
    assert api_smoke._default_ledger() == first
    assert first == tmp_path / 'Library/Application Support/Sebaverse/provider-evaluation'


def test_expired_tariff_never_prompts_for_a_key(command, monkeypatch, capsys):
    monkeypatch.setattr(command, 'price_review_current', lambda: False)
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: pytest.fail('Expired price prompted'))
    monkeypatch.setattr(command, 'run_smoke', lambda **k: pytest.fail('Expired price dispatched'))
    assert command.main(['--live']) == 1
    assert 'price_review_required' in capsys.readouterr().out


def test_access_check_uses_hidden_key_without_ledger_or_inference(command, monkeypatch, capsys):
    fake = 'synthetic-access-check-key'
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.sys, 'stderr', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: fake)
    monkeypatch.setattr(command, '_default_ledger', lambda: pytest.fail('Ledger opened'))
    monkeypatch.setattr(command, 'run_smoke', lambda **k: pytest.fail('Inference invoked'))
    def check(**kwargs):
        assert kwargs == {'enabled': True}
        assert command.os.environ['ANTHROPIC_API_KEY'] == fake
        return {'status': 'passed', 'http_status': 200}
    monkeypatch.setattr(command, 'check_access', check)
    assert command.main(['--check-access']) == 0
    assert 'ANTHROPIC_API_KEY' not in command.os.environ
    assert fake not in capsys.readouterr().out


def test_access_check_cannot_combine_with_inference(command):
    with pytest.raises(SystemExit) as stopped:
        command.main(['--check-access', '--live'])
    assert stopped.value.code == 2


@pytest.mark.parametrize('args', [['--retry-unknown-once'], ['--check-access', '--retry-unknown-once'], ['--status', '--retry-unknown-once']])
def test_diagnostic_retry_requires_live(command, args):
    with pytest.raises(SystemExit) as stopped:
        command.main(args)
    assert stopped.value.code == 2


def test_diagnostic_retry_is_forwarded_only_when_explicit(command, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'synthetic-command-test-key')
    calls = []
    def run(**kwargs):
        calls.append(kwargs)
        return {'status': 'passed'}
    monkeypatch.setattr(command, 'run_smoke', run)
    assert command.main(['--live', '--retry-unknown-once']) == 0
    assert calls == [{'live': True, 'retry_unknown': True}]


@pytest.mark.parametrize('args', [['--verify-schema-once'], ['--check-access', '--verify-schema-once'], ['--live', '--retry-unknown-once', '--verify-schema-once']])
def test_final_verification_requires_exclusive_live_selection(command, args):
    with pytest.raises(SystemExit) as stopped:
        command.main(args)
    assert stopped.value.code == 2


def test_final_verification_forwarded_only_when_explicit(command, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'synthetic-final-cli-credential')
    calls = []
    def run(**kwargs):
        calls.append(kwargs)
        return {'status': 'passed'}
    monkeypatch.setattr(command, 'run_smoke', run)
    assert command.main(['--live', '--verify-schema-once']) == 0
    assert calls == [{'live': True, 'final_verification': True}]


def test_replay_never_prompts_reads_key_or_dispatches(command, monkeypatch):
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: pytest.fail('Key prompted'))
    monkeypatch.setattr(command, 'run_smoke', lambda **k: pytest.fail('API dispatched'))
    monkeypatch.setattr(command, 'check_access', lambda **k: pytest.fail('Access dispatched'))
    monkeypatch.setattr(command, 'replay_latest', lambda: {'status': 'replay_validated', 'ledger_changed': False})
    assert command.main(['--replay-last']) == 0


def test_operator_diagnostic_forwards_one_explicit_live_call(command, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'synthetic-operator-recovery-key')
    calls = []
    def run(**kwargs):
        calls.append(kwargs)
        return {'status': 'passed'}
    monkeypatch.setattr(command, 'run_smoke', run)
    assert command.main(['--diagnose-live']) == 0
    assert calls == [{'live': True, 'operator_diagnostic': True}]


@pytest.mark.parametrize('args', [['--diagnose-live', '--live'], ['--diagnose-live', '--verify-schema-once'], ['--diagnose-live', '--retry-unknown-once']])
def test_operator_diagnostic_cannot_mix_with_other_modes(command, args):
    with pytest.raises(SystemExit) as stopped:
        command.main(args)
    assert stopped.value.code == 2


def test_actual_tariff_boundary_remains_closed_without_a_renewal():
    from modules.providers.api_smoke import PRICE_UNTIL, price_review_current
    assert not price_review_current(PRICE_UNTIL)
    assert not price_review_current(datetime(2026, 12, 19, tzinfo=timezone.utc))
