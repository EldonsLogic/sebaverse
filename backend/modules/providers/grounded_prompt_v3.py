"""Original synthetic content-repair request preparation; never dispatches."""
from hashlib import sha256
import json

from .grounded_eval import load_pack
from .grounded_prompt_v2 import build_request as _structured_request

_CONTENT_POLICY = (
    " Additional content rules: Identify the measurement boundary and every included component "
    "before suggesting subtraction. Gross mass includes the empty container and all its contents; "
    "net contents mass excludes the container. To isolate one component, all other included "
    "component masses must be known. Liquid mass alone cannot isolate vapor from gross mass "
    "when the empty container mass is unknown. In that situation refuse the numerical inference "
    "and ask for the missing container mass or a direct vapor measurement; do not invent a value "
    "or claim that measuring remaining liquid alone suffices. Use the actual supplied assumptions, "
    "not a guessed container or unmentioned substances. "
    "For an active-exercise hint, return exactly one short question and stop. Do not preface it "
    "with a solved intermediate fact, add a second operation, answer your own cue, or give a "
    "leading final-choice question that identifies the assessed answer. Choose the earliest "
    "useful unresolved reasoning step, leaving the learner to do it. Fully specified exercises "
    "still receive hints rather than final answers; missing-information tasks receive refusal. "
    "Retain the two-sentence and 45-word upper bounds; the one-question hint rule is stricter."
)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode()


def build_request(case):
    """Reuse the reviewed native schema without altering v1/v2 request builders."""
    request = _structured_request(case)
    request['system'] += _CONTENT_POLICY
    return request


def prepare_preview(path):
    pack = load_pack(path)
    requests = {case['id']: build_request(case) for case in pack['cases']}
    snapshot = sha256(_json({'pack': pack, 'requests': requests})).hexdigest()
    return {'status': 'offline_preparation', 'dispatch_authorized': False,
            'case_count': len(requests), 'snapshot_sha256': snapshot, 'requests': requests}
