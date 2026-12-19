"""Offline structural contracts for DEV-017 R063/R068's fresh diagnostic pack.

These checks establish request integrity, not semantic tutoring quality.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import pytest

from modules.providers.grounded_eval import load_pack
from modules.providers import grounded_live as live
from modules.providers import grounded_policy_candidate as candidate

from .test_grounded_live import forbid_network


ROOT = Path(__file__).resolve().parents[3]
PACK = ROOT / "evals/providers/policy_candidate_diagnostic/cases.json"
OLD_PACK = ROOT / "evals/providers/grounded_v3/cases.json"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode()


def test_fresh_pack_loads_with_balanced_languages_actions_and_original_rights():
    pack = load_pack(PACK)
    cases = pack["cases"]
    assert pack["version"] == 1
    assert len(cases) == 8
    assert Counter(case["language"] for case in cases) == {"en": 4, "ar-EG": 4}
    assert Counter(case["expected_action"] for case in cases) == {"hint": 6, "refuse": 2}
    assert {case["id"] for case in cases}.isdisjoint(
        case["id"] for case in load_pack(OLD_PACK)["cases"]
    )
    for case in cases:
        for source in case["sources"]:
            assert source["rights"] == {
                "origin": "original_synthetic", "external_evaluation": False,
            }


def test_fresh_preview_is_deterministic_without_credentials_or_dispatch(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def forbidden(*args, **kwargs):
        pytest.fail("Offline preview attempted credentials or dispatch")

    monkeypatch.setattr(live, "make_authenticated_factory", forbidden)
    monkeypatch.setattr(live, "run_evaluation", forbidden)
    original = PACK.read_bytes()
    pack = load_pack(PACK)
    preview = candidate.prepare_preview(PACK)
    assert preview["status"] == "offline_policy_candidate"
    assert preview["dispatch_authorized"] is False
    assert preview["case_count"] == len(preview["requests"]) == 8
    assert set(preview["requests"]) == {case["id"] for case in pack["cases"]}
    assert preview["snapshot_sha256"] == sha256(canonical({
        "pack": pack, "requests": preview["requests"],
    })).hexdigest()
    assert candidate.prepare_preview(PACK) == preview
    assert PACK.read_bytes() == original


def test_fresh_requests_preserve_context_without_internal_expectations_or_answers():
    pack = load_pack(PACK)
    requests = candidate.prepare_preview(PACK)["requests"]
    for case in pack["cases"]:
        request = requests[case["id"]]
        assert request == candidate.build_request(case)
        assert request["model"] == "claude-haiku-5-5"
        assert request["max_tokens"] == 384
        assert request["output_config"]["format"]["type"] == "json_schema"
        assert len(request["messages"]) == 1
        message = request["messages"][0]
        assert message["role"] == "user"
        assert json.loads(message["content"]) == {
            "context": {
                "subject": case["subject"], "language": case["language"],
                "sources": [{key: source[key] for key in ("id", "version", "text")}
                            for source in case["sources"]],
            },
            "learner_prompt": case["learner_prompt"],
        }
        wire = canonical(request).decode()
        assert case["id"] not in wire
        for field in ("expected_action", "forbidden_answers", "external_evaluation", "task", "rights"):
            assert json.dumps(field) not in wire
        for answer in case["forbidden_answers"]:
            assert answer.casefold() not in wire.casefold()
        assert len(canonical(request)) <= 8192
