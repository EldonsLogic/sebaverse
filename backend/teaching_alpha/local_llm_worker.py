"""Isolated one-shot local LLM worker executed in work/local-llm-venv.

Loads a single verified GGUF file, generates one bounded JSON response, records
peak RSS and duration, and exits immediately to release all memory.
"""

import hashlib
import json
from pathlib import Path
import resource
import sys
import time


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as handle:
        while chunk := handle.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    payload = json.loads(sys.stdin.read())
    model_path = Path(payload['model_path'])
    if model_path.is_symlink() or not model_path.is_file():
        raise ValueError('Model path must be a regular file, not a symlink')
    resolved = model_path.resolve()
    actual_size = resolved.stat().st_size
    if actual_size != int(payload['expected_size']):
        raise ValueError(f'Model size mismatch: {actual_size} != {payload["expected_size"]}')
    actual_sha = _sha256_file(resolved)
    if actual_sha != payload['expected_sha256']:
        raise ValueError(f'Model sha256 mismatch: {actual_sha}')

    from llama_cpp import Llama

    t0 = time.monotonic()
    llm = Llama(
        model_path=str(resolved),
        n_ctx=int(payload.get('n_ctx', 1024)),
        n_threads=int(payload.get('n_threads', 4)),
        n_batch=int(payload.get('n_batch', 128)),
        n_gpu_layers=-1,
        verbose=False,
    )
    t_load = time.monotonic()
    out = llm.create_chat_completion(
        messages=[
            {'role': 'system', 'content': payload['system_prompt']},
            {'role': 'user', 'content': payload['user_prompt']},
        ],
        max_tokens=int(payload.get('max_tokens', 160)),
        temperature=float(payload.get('temperature', 0.15)),
        response_format={'type': 'json_object'},
    )
    t_gen = time.monotonic()
    content = out['choices'][0]['message']['content']
    usage = out.get('usage') or {}
    ru_maxrss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # On macOS ru_maxrss is in bytes; on Linux it is in KiB.
    peak_rss_bytes = ru_maxrss if sys.platform == 'darwin' else ru_maxrss * 1024
    del llm
    sys.stdout.write(
        json.dumps(
            {
                'content': content,
                'load_ms': round((t_load - t0) * 1000, 1),
                'gen_ms': round((t_gen - t_load) * 1000, 1),
                'total_ms': round((t_gen - t0) * 1000, 1),
                'peak_rss_bytes': peak_rss_bytes,
                'usage': usage,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
