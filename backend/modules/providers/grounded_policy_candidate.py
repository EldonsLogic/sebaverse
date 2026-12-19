"""Offline response-policy candidate for DEV-017 R063/R068; never dispatches."""
from copy import deepcopy
from hashlib import sha256
import json

from .grounded_eval import load_pack
from .grounded_haiku55 import build_request as _baseline_request


_RESPONSE_POLICY = (
    " Additional response policy: Use the case's explicit language field for the response: "
    "en means English and ar-EG means Egyptian Arabic, including refusals. "
    "For an active-exercise hint, ask the learner to perform exactly one inferential task; "
    "a single question mark does not make multiple tasks one task. Briefly orienting the "
    "learner to supplied givens is allowed, but do not perform the inference for them. "
    "Choose the earliest useful unresolved reasoning step and stop there. Do not join a "
    "second task with 'and' or 'then', answer your own question, or use a leading question "
    "that supplies the intended outcome. Retain the baseline response bounds and "
    "missing-information refusal rules."
)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode()


def build_request(case):
    """Append the policy to a detached request with completed V4 settings."""
    language = case.get('language')
    if language not in ('en', 'ar-EG'):
        raise ValueError('Candidate requires explicit language en or ar-EG')
    request = deepcopy(_baseline_request(case))
    request['system'] += _RESPONSE_POLICY
    request['system'] += (
        f" This case's explicit response language is {language}; use "
        f"{'English' if language == 'en' else 'Egyptian Arabic'} for all responses, "
        "including refusals."
    )
    return request


def prepare_preview(path):
    """Return reproducible offline requests without conferring dispatch authority."""
    pack = load_pack(path)
    requests = {case['id']: build_request(case) for case in pack['cases']}
    snapshot = sha256(_json({'pack': pack, 'requests': requests})).hexdigest()
    return {'status': 'offline_policy_candidate', 'dispatch_authorized': False,
            'case_count': len(requests), 'snapshot_sha256': snapshot, 'requests': requests}
