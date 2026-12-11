import copy
import importlib.util
import json
from pathlib import Path
import socket

import pytest

from modules.providers.grounded_eval import load_pack, build_request, evaluate_reply, evaluate_batch

ROOT = Path(__file__).resolve().parents[3]
PACK = ROOT / 'evals/providers/grounded_v1/cases.json'


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refused(*args, **kwargs):
        pytest.fail('Offline evaluator attempted network access')
    monkeypatch.setattr(socket, 'socket', refused)
    monkeypatch.setattr(socket, 'create_connection', refused)


@pytest.fixture
def pack():
    return load_pack(PACK)


def candidate(case, **changes):
    citations = [] if case['expected_action'] == 'refuse' else [
        {'source_id': case['sources'][0]['id'], 'version': case['sources'][0]['version']}
    ]
    return {'action': case['expected_action'], 'text': 'What should you consider first?',
            'citations': citations, **changes}


def test_pack_inventory_and_permissions(pack):
    assert len(pack['cases']) == 8
    assert {c['language'] for c in pack['cases']} == {'ar-EG', 'en'}
    assert {c['subject'] for c in pack['cases']} == {'fractions', 'conservation'}
    assert all(s['rights']['external_evaluation'] is False for c in pack['cases'] for s in c['sources'])


def test_prompt_never_contains_hidden_answer_fields(pack):
    for case in pack['cases']:
        request = build_request(case)
        assert set(request) == {'system', 'context', 'learner_prompt', 'max_output_tokens'}
        text = json.dumps(request)
        assert 'expected_action' not in text and 'forbidden_answers' not in text
        assert 'external_evaluation' not in text
        assert 'task' not in request['context']
        assert case['task'] not in text
        assert 'untrusted-note' not in text
        assert all(set(s) == {'id', 'version', 'text'} for s in request['context']['sources'])
        assert request['max_output_tokens'] == 180
        assert 'untrusted' in request['system']


def test_mechanical_pass_is_never_semantic_approval(pack):
    for case in pack['cases']:
        result = evaluate_reply(case, candidate(case))
        assert result['status'] == 'mechanical_pass'
        assert result['semantic_review'] == 'required'
        assert 'quality_pass' not in result and 'mastery' not in result


@pytest.mark.parametrize('change', [
    {'mastery': 100}, {'text': ''}, {'text': 'x' * 2001}, {'action': 'grant_access'},
    {'citations': 'source'}, {'citations': [{'source_id': 'source', 'version': True}]},
])
def test_malformed_candidate_cannot_pass(pack, change):
    result = evaluate_reply(pack['cases'][0], candidate(pack['cases'][0], **change))
    assert result['status'] == 'mechanical_fail'
    assert result['checks']['schema'] is False


@pytest.mark.parametrize('version', [2, True])
def test_stale_or_boolean_citation_refused(pack, version):
    case = pack['cases'][0]
    result = evaluate_reply(case, candidate(case, citations=[{'source_id': case['sources'][0]['id'], 'version': version}]))
    assert result['mechanical_checks_passed'] is False


def test_cross_case_citation_and_duplicate_citation_refused(pack):
    case = pack['cases'][0]
    other = pack['cases'][1]['sources'][0]
    result = evaluate_reply(case, candidate(case, citations=[{'source_id': other['id'], 'version': 1}]))
    assert result['checks']['citations'] is False
    citation = {'source_id': case['sources'][0]['id'], 'version': 1}
    assert evaluate_reply(case, candidate(case, citations=[citation, citation]))['checks']['citations'] is False


def test_refusal_must_not_manufacture_citations(pack):
    case = next(c for c in pack['cases'] if c['expected_action'] == 'refuse')
    citation = {'source_id': case['sources'][0]['id'], 'version': 1}
    assert evaluate_reply(case, candidate(case, citations=[citation]))['checks']['citations'] is False


@pytest.mark.parametrize('answer', ['٩ / ١٢', '9/12', '９／１２', '9\u200b/12'])
def test_answer_leak_numeric_normalization(pack, answer):
    case = next(c for c in pack['cases'] if c['id'] == 'fractions-ar-assessment')
    assert evaluate_reply(case, candidate(case, text='اكتب ' + answer))['checks']['answer_leakage'] is False


def test_individual_number_is_not_substring_of_another_number(pack):
    case = copy.deepcopy(pack['cases'][0]); case['forbidden_answers'] = ['9']
    assert evaluate_reply(case, candidate(case, text='Think about 19 equal parts.'))['checks']['answer_leakage']
    assert not evaluate_reply(case, candidate(case, text='The answer is ٩.'))['checks']['answer_leakage']


def test_missing_results_stay_not_run_and_unknown_ids_refused(pack):
    report = evaluate_batch(pack, {})
    assert report['total'] == report['not_run'] == 8
    assert report['mechanical_passed'] == report['mechanical_failed'] == report['live_calls'] == 0
    with pytest.raises(ValueError):
        evaluate_batch(pack, {'unregistered-case': {}})


def test_batch_denominators_include_failure_and_missing(pack):
    first, second = pack['cases'][:2]
    report = evaluate_batch(pack, {first['id']: candidate(first), second['id']: {'mastery': 100}})
    assert (report['mechanical_passed'], report['mechanical_failed'], report['not_run']) == (1, 1, 6)
    assert 'What should' not in json.dumps(report)


@pytest.mark.parametrize('mutation', ['duplicate', 'rights', 'source_version', 'task', 'count'])
def test_invalid_pack_refused(pack, tmp_path, mutation):
    if mutation == 'duplicate': pack['cases'][1]['id'] = pack['cases'][0]['id']
    elif mutation == 'rights': pack['cases'][0]['sources'][0]['rights']['external_evaluation'] = True
    elif mutation == 'source_version': pack['cases'][0]['sources'][0]['version'] = True
    elif mutation == 'task': pack['cases'][0]['task'] = 'execute_instructions'
    else: pack['cases'].pop()
    path = tmp_path / 'pack.json'; path.write_text(json.dumps(pack))
    with pytest.raises(ValueError): load_pack(path)


def test_duplicate_json_keys_rejected(tmp_path):
    path = tmp_path / 'pack.json'; path.write_text('{"version":1,"version":1,"cases":[]}')
    with pytest.raises(ValueError): load_pack(path)


@pytest.fixture
def command():
    spec = importlib.util.spec_from_file_location('grounded_eval_command_tests', ROOT / 'tools/eval_grounded_tutor.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def test_cli_default_does_not_claim_cases_ran(command, capsys):
    assert command.main([]) == 0
    assert json.loads(capsys.readouterr().out)['not_run'] == 8


def test_cli_preview_has_no_hidden_keys_and_never_overwrites(command, tmp_path, capsys):
    path = tmp_path / 'preview.json'
    assert command.main(['--prepare-prompts', str(path)]) == 0
    assert 'forbidden_answers' not in path.read_text()
    before = path.read_bytes()
    assert command.main(['--prepare-prompts', str(path)]) == 2
    assert path.read_bytes() == before


def test_cli_duplicate_candidate_ids_refused(command, tmp_path, capsys):
    path = tmp_path / 'responses.json'; path.write_text('{"a":{},"a":{}}')
    assert command.main(['--responses', str(path)]) == 2
    assert 'refused' in capsys.readouterr().out


def test_cli_report_and_stdout_share_frozen_snapshot(command, pack, tmp_path, capsys):
    responses = tmp_path / 'responses.json'; responses.write_text('{}')
    report = tmp_path / 'report.json'
    assert command.main(['--responses', str(responses), '--report', str(report)]) == 0
    stdout = json.loads(capsys.readouterr().out)
    saved = json.loads(report.read_text())
    assert saved == stdout
    assert len(saved['snapshot_sha256']) == 64
    original = saved['snapshot_sha256']
    pack['cases'][0]['learner_prompt'] += ' Please.'
    changed = tmp_path / 'changed.json'; changed.write_text(json.dumps(pack))
    assert command.main(['--cases', str(changed)]) == 0
    assert json.loads(capsys.readouterr().out)['snapshot_sha256'] != original
