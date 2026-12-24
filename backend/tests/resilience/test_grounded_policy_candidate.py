"""Offline contract checks for the unapproved response-policy candidate."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from modules.providers.grounded_eval import load_pack
from modules.providers.grounded_haiku55 import build_request as baseline_request
from modules.providers import grounded_policy_candidate as candidate

from .test_grounded_live import forbid_network
from .test_grounded_prompt_v3 import PACK, canonical


def test_candidate_preview_is_offline_deterministic_and_separate_from_baseline(monkeypatch):
    # No credentials are available to an offline preparation path.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    pack = load_pack(PACK)
    pack_bytes = PACK.read_bytes()
    preview = candidate.prepare_preview(PACK)

    assert preview["status"] == "offline_policy_candidate"
    assert preview["dispatch_authorized"] is False
    assert preview["case_count"] == len(pack["cases"]) == 8
    assert set(preview["requests"]) == {case["id"] for case in pack["cases"]}
    assert preview["snapshot_sha256"] == sha256(canonical({
        "pack": pack, "requests": preview["requests"],
    })).hexdigest()
    assert candidate.prepare_preview(PACK) == preview
    assert PACK.read_bytes() == pack_bytes


@pytest.mark.parametrize("case", load_pack(PACK)["cases"], ids=lambda case: case["id"])
def test_candidate_preserves_payload_schema_and_provider_settings(case):
    original_case = deepcopy(case)
    baseline = baseline_request(case)
    original_baseline = deepcopy(baseline)
    actual = candidate.build_request(case)

    assert case == original_case
    assert baseline == original_baseline
    assert baseline_request(case) == original_baseline
    assert actual["system"].startswith(baseline["system"])
    assert len(actual["system"]) > len(baseline["system"])
    added_policy = actual["system"][len(baseline["system"]):]
    language = "English" if case["language"] == "en" else "Egyptian Arabic"
    assert f"explicit response language is {case['language']}" in added_policy
    assert f"{language} for all responses, including refusals" in added_policy
    assert "exactly one inferential task" in added_policy
    assert {key: value for key, value in actual.items() if key != "system"} == {
        key: value for key, value in baseline.items() if key != "system"
    }
    payload = json.loads(actual["messages"][0]["content"])
    assert payload == {
        "context": {
            "subject": case["subject"], "language": case["language"],
            "sources": [{key: source[key] for key in ("id", "version", "text")}
                        for source in case["sources"]],
        },
        "learner_prompt": case["learner_prompt"],
    }
    wire = canonical(actual).decode()
    assert case["id"] not in wire
    for field in ("expected_action", "forbidden_answers", "external_evaluation", "task"):
        assert json.dumps(field) not in wire
    for answer in case["forbidden_answers"]:
        assert answer.casefold() not in wire.casefold()

    # Returned requests cannot share mutable provider/schema data across calls.
    actual["output_config"].clear()
    actual["messages"].clear()
    assert baseline_request(case) == original_baseline
    assert candidate.build_request(case)["output_config"] == original_baseline["output_config"]


@pytest.mark.parametrize("language", ["de", None, ""])
def test_candidate_rejects_unsupported_language(language):
    case = deepcopy(load_pack(PACK)["cases"][0])
    case["language"] = language
    with pytest.raises(ValueError):
        candidate.build_request(case)


def test_candidate_requires_explicit_language():
    case = deepcopy(load_pack(PACK)["cases"][0])
    del case["language"]
    with pytest.raises(ValueError):
        candidate.build_request(case)
