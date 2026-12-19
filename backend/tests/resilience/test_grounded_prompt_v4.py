"""Offline request freeze for the fixed v3 cases under the Haiku 5.5 candidate."""
from copy import deepcopy
from hashlib import sha256
import json

from modules.providers.grounded_eval import load_pack
from modules.providers.grounded_haiku55 import prepare_preview
from modules.providers.grounded_prompt_v3 import build_request as v3_request

from .test_grounded_live import ROOT
from .test_grounded_prompt_v3 import PACK, canonical


GRANT = ROOT / "evals/providers/grounded_v4/external-evaluation-grant.json"


def test_v4_preview_is_offline_and_preserves_exact_v3_case_pack():
    pack = load_pack(PACK)
    preview = prepare_preview(PACK)
    grant = json.loads(GRANT.read_bytes())

    assert pack["version"] == 1
    assert len(pack["cases"]) == preview["case_count"] == 8
    assert preview["dispatch_authorized"] is False
    manifest_path = ROOT / "evals/providers/grounded_v4/execution-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    assert sha256(manifest_path.read_bytes()).hexdigest() == grant["manifest_sha256"]
    assert sha256(PACK.read_bytes()).hexdigest() == manifest["files"]["evals/providers/grounded_v3/cases.json"]
    assert preview["snapshot_sha256"] == sha256(canonical({
        "pack": pack, "requests": preview["requests"],
    })).hexdigest()
    assert prepare_preview(PACK) == preview
    assert set(preview["requests"]) == {case["id"] for case in pack["cases"]}

    for case in pack["cases"]:
        actual = preview["requests"][case["id"]]
        expected = deepcopy(v3_request(case))
        expected["model"] = "claude-haiku-5-5"
        expected["thinking"] = {"type": "disabled"}
        expected["inference_geo"] = "global"
        expected["output_config"]["effort"] = "medium"
        assert actual == expected
        assert actual["max_tokens"] == grant["max_output_tokens"] == 384
        body = canonical(actual)
        assert len(body) <= grant["max_request_bytes"]
        assert sha256(body).hexdigest() == grant["request_sha256"][case["id"]]
        for field in ("expected_action", "forbidden_answers", "external_evaluation"):
            assert json.dumps(field).encode() not in body

