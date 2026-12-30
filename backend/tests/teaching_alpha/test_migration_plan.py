"""Offline plan and refusal checks. Actual DDL runs only behind the PostgreSQL gate."""
from pathlib import Path
import runpy

from django.db.migrations.executor import MigrationExecutor
import pytest

probe = runpy.run_path(str(Path(__file__).with_name('migration_probe.py')))


def test_candidate_is_exactly_three_additive_migrations():
    executor = MigrationExecutor(None)
    loader = executor.loader
    graph = loader.graph
    base = probe['baseline'](graph)
    ancestors = {node for target in base for node in graph.forwards_plan(target)}
    # Exercise Django's actual planner in both directions without a connection.
    # Never infer reversal order by flipping the forward steps' flags.
    loader.applied_migrations = dict.fromkeys(ancestors)
    check = probe['check_plan']
    steps = executor.migration_plan(graph.leaf_nodes())
    check(steps, False)
    assert all(operation.reversible for step, _ in steps for operation in step.operations)
    loader.applied_migrations = dict.fromkeys(graph.nodes)
    reverse = executor.migration_plan([('teaching_alpha', None), probe['BASE_USAGE']])
    check(reverse, True)
    for step, _ in reverse:
        del loader.applied_migrations[step.app_label, step.name]
    assert set(loader.applied_migrations) == ancestors
    assert executor.migration_plan(graph.leaf_nodes()) == steps
    wrong_node = [(graph.nodes[probe['BASE_USAGE']], False), *steps[1:]]
    for bad in (steps[:-1], steps + steps[:1], wrong_node, [(m, True) for m, _ in steps]):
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
