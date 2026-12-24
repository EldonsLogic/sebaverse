import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import warnings

import pytest


@pytest.fixture
def command(monkeypatch):
    path = Path(__file__).resolve().parents[3] / 'tools/eval_grounded_tutor_live.py'
    spec = importlib.util.spec_from_file_location('grounded_live_command_tests', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    return module


def test_default_never_reads_key_or_starts_live(command, monkeypatch, capsys):
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: pytest.fail('Prompted'))
    monkeypatch.setattr(command, 'preflight_evaluation', lambda: pytest.fail('Live preflight'))
    assert command.main([]) == 0
    assert json.loads(capsys.readouterr().out)['not_run'] == 8


def test_live_hidden_key_removed_and_sanitized(command, monkeypatch, capsys):
    key = 'synthetic-hidden-evaluation-key'
    monkeypatch.setattr(command, 'preflight_evaluation', lambda: {'status': 'ready'})
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.sys, 'stderr', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: key)
    def run(**kwargs):
        assert kwargs == {'live': True}
        assert command.os.environ['ANTHROPIC_API_KEY'] == key
        return {'status': 'completed', 'mechanical_failed': 0}
    monkeypatch.setattr(command, 'run_evaluation', run)
    assert command.main(['--live']) == 0
    assert 'ANTHROPIC_API_KEY' not in command.os.environ
    assert key not in capsys.readouterr().out


def test_failed_preflight_never_prompts_or_dispatches(command, monkeypatch, capsys):
    monkeypatch.setattr(command, 'preflight_evaluation', lambda: {'status': 'failed', 'reason': 'expired'})
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: pytest.fail('Prompted'))
    monkeypatch.setattr(command, 'run_evaluation', lambda **k: pytest.fail('Dispatched'))
    assert command.main(['--live']) == 1
    assert 'expired' in capsys.readouterr().out


def test_noninteractive_live_refuses(command, monkeypatch):
    monkeypatch.setattr(command, 'preflight_evaluation', lambda: {'status': 'ready'})
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(command, 'run_evaluation', lambda **k: pytest.fail('Dispatched'))
    assert command.main(['--live']) == 1


def test_echo_warning_refuses_without_key_or_dispatch(command, monkeypatch):
    monkeypatch.setattr(command, 'preflight_evaluation', lambda: {'status': 'ready'})
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command.sys, 'stderr', SimpleNamespace(isatty=lambda: True))
    def warn(*args):
        warnings.warn('No echo protection', command.getpass.GetPassWarning)
        pytest.fail('Warning did not abort')
    monkeypatch.setattr(command.getpass, 'getpass', warn)
    assert command.main(['--live']) == 1
    assert 'ANTHROPIC_API_KEY' not in command.os.environ


def test_replay_never_prompts_or_sends(command, monkeypatch):
    monkeypatch.setattr(command.getpass, 'getpass', lambda *a: pytest.fail('Prompted'))
    monkeypatch.setattr(command, 'run_evaluation', lambda **k: pytest.fail('Dispatched'))
    monkeypatch.setattr(command, 'replay_evaluation', lambda: {'status': 'replay_completed'})
    assert command.main(['--replay']) == 0


@pytest.mark.parametrize('args', [['--live', '--replay'], ['--li'], ['--key', 'synthetic-secret-arg']])
def test_bad_or_abbreviated_options_never_echo_values(command, args, capsys):
    with pytest.raises(SystemExit) as result:
        command.main(args)
    assert result.value.code == 2
    assert 'synthetic-secret-arg' not in capsys.readouterr().err
