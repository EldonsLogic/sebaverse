"""Fixed-case Haiku 5.5 comparison; prepares requests without dispatch."""
from hashlib import sha256
import json

from .grounded_eval import load_pack
from .grounded_prompt_v3 import build_request as _baseline_request

MODEL = 'claude-haiku-5-5'


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode()


def build_request(case):
    request = _baseline_request(case)
    request['model'] = MODEL
    request['thinking'] = {'type': 'disabled'}
    request['inference_geo'] = 'global'
    request['output_config']['effort'] = 'medium'
    return request


def prepare_preview(path):
    pack = load_pack(path)
    requests = {case['id']: build_request(case) for case in pack['cases']}
    snapshot = sha256(_json({'pack': pack, 'requests': requests})).hexdigest()
    return {'status': 'offline_preparation', 'dispatch_authorized': False,
            'case_count': len(requests), 'snapshot_sha256': snapshot, 'requests': requests}
