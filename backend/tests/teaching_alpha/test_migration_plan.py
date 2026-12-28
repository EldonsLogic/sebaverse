"""Offline plan and refusal checks. Actual DDL runs only behind the PostgreSQL gate."""
from pathlib import Path
import runpy

from django.db.migrations.loader import MigrationLoader
import pytest

probe = runpy.run_path(str(Path(__file__).with_name('migration_probe.py')))


def test_candidate_is_exactly_three_additive_migrations():
    loader = MigrationLoader(None)
    graph = loader.graph
    base = probe['baseline'](graph)
    ancestors = {node for target in base for node in graph.forwards_plan(target)}
    proposed = set(graph.nodes) - ancestors
    steps = [(graph.nodes[node], False) for node in proposed]
    check = probe['check_plan']
    check(steps, False)
    check([(m, True) for m, _ in steps], True)
    for bad in (steps[:-1], steps + steps[:1], [(m, True) for m, _ in steps]):
        with pytest.raises(AssertionError, match='unexpected migration plan'):
            check(bad, False)
    historical = loader.project_state(base).apps
    current = loader.project_state().apps
    assert historical.get_model('usage', 'Budget')
    assert len(list(current.get_models())) - len(list(historical.get_models())) == 8


def test_migration_rehearsal_refuses_without_gate(monkeypatch):
    monkeypatch.delenv('SEBAVERSE_TEST_POSTGRES', raising=False)
    with pytest.raises(RuntimeError, match='gated synthetic PostgreSQL required'):
        probe['main']()
