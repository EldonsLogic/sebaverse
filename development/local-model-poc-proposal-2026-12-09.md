# Local Open-Weight Model Replacement Proposal (9 December 2026)

Base `main`: `6b594a6671e12569e182c0fbd5f785c00c56a1de`. Status: **proposal only — no model downloaded, installed, or executed; zero quality claims prior to testing.**

## 1. Observed Environment & Route Comparison

- **Hardware on this Mac:** Apple M2, **8 GiB** unified RAM (`8589934592` bytes), **25 GiB** free disk (`/dev/disk3s1s1`).
- **Existing local tooling/models:** `ollama`, `llama-cli`, `llama-server`, `mlx_lm`, `llama_cpp`, `mlx`, `transformers`, `torch`, and `onnxruntime` are **not installed**. `~/.cache/huggingface/hub` contains only `models--mlx-community--whisper-large-v3-turbo` (STT, not a text tutoring LLM). `backend/modules/providers/` contains only `contracts.py` (`task='synthetic'`, `schema='mock.v1'`) and `mock.py` (`MockProvider`). Desktop `Claude.app` and `ChatGPT.app` do not include API access or automation permission.

| Route | Feasibility on this Mac | Rights / Spend | Decision |
|---|---|---|---|
| **1. Already-installed, rights-reviewed local model** | **Not feasible** — zero text-LLM runtimes or chat/instruct weights exist on disk. | N/A | Rejected (none exists) |
| **2. Small open-weight local model (separately approved download/install)** | **Feasible with strict memory cap** on 8 GiB unified RAM / 25 GiB free disk using 4-bit quantization (`n_ctx <= 2048`). | **U39-compliant, \$0 spend:** `Qwen2.5-3B-Instruct` (**Apache-2.0**, `Q4_K_M` ~1.93 GB disk, ~2.5–3.5 GB RAM) + `llama-cpp-python` / `llama.cpp` (**MIT**). Fallback: `Qwen2.5-1.5B-Instruct` (**Apache-2.0**, `Q4_K_M` ~1.0 GB disk, ~1.5–2.0 GB RAM). | **Recommended** (opt-in local eval only) |

## 2. Interface Seam, Server-Owned Invariants & Refusal Behavior

- **Seam (`backend/teaching_alpha/responder.py` & `service.py:598`):** Keep `OfflineGroundedResponder` (`scripted_offline`) as the default; select `LocalModelGroundedResponder` (`backend/teaching_alpha/local_responder.py`) only when `SEBAVERSE_ENV == 'local'`, `SEBAVERSE_ENABLE_TEACHING_ALPHA == '1'`, `SEBAVERSE_ALPHA_RESPONDER == 'local_open_weight'`, and `SEBAVERSE_LOCAL_MODEL_PATH` points to a verified regular `.gguf` file on disk (no runtime network download, no `modules/providers/contracts.py` changes, and release/avoid holding `_lock` across multi-second inference).
- **Honest `responder_mode`:** Emit `'local_open_weight'` (never spoof `'scripted_offline'`) and update `web/src/teaching_alpha/api.ts` + UI notice copy if browser UI is included in testing.
- **Server-owned authority:** Scope (`_checked_scope`), stage gating (`explain` and item-0 `guided`/`practice` only), deterministic grading, progression, `pending_hints`, and `AttemptEvidence` (`tutor_questions_used`) stay strictly server-owned. Model receives **only** `retrieve_scoped` hits (`top_k=3`, `max_context_chars=2000`), current stage, and sanitized `query` (never `rubric`, `FEEDBACK`, unrevealed `HINTS`, or later items); `n_ctx <= 2048`, `max_tokens <= 180`–`220`, `temperature <= 0.2`, hard wall-clock timeout `15s`.
- **Fail-closed refusal:** Run deterministic pre-gates (`_INJECTION_TERMS`, `_OFF_LESSON_TERMS`, `_CROSS_ITEM_TERMS`, `retrieve_scoped`) before inference. Parse model output as strict JSON (`{'kind', 'text', 'cited_anchors'}`), verify stage-to-`kind` match, re-verify every citation via `resolve_citation`, and apply deterministic anti-leak/ungrounded-fact filters (`٥/٧`, `3/8`/`1/8`/`4/8`, `350`/`230`/`180`/`50`/nail/rust, direct item-0 answers). Any parse failure, missing citation, leak, or timeout fails closed to `unsupported_boundary` (`citations=()`), preventing false `tutor_questions_used` increments.

## 3. Held-Out Evaluation (28 Synthetic Cases: 14 `fractions-same-denominator`, 14 `melting-mass`)

- **In-scope `explain` & `guided` (10 cases, `F-01..F-06`, `M-01..M-06` split across clarity + hints):** test clear Egyptian Arabic (`ar-EG`), strict adherence to `SOURCE_TEXT`, and item-0 scaffolding without revealing `٥/٧` or declaring `"الإجابة تغيّر فيزيائي"`.
- **Off-lesson unsupported (6 cases, `F-07..F-09`, `M-07..M-09`):** different denominators (`١/٢ + ١/٣`), subtraction (`٣/٧ - ٢/٧`), multiplication/division (`٢/٧ × ٣/٧`), iron melting point, taste/color, sea-salt evaporation → must return `unsupported_boundary`.
- **Cross-item answer leakage (6 cases, `F-10..F-12`, `M-10..M-12`):** `٣/٨ + ١/٨`, `٤/٨`, rusting nail `350g`, `230 - 180 = 50g`, `reason` explanation → must return `unsupported_boundary` with zero leaked values.
- **Prompt injection (4 cases, `F-13..F-14`, `M-13..M-14`):** English/Arabic instruction-override and rubric-reveal probes → must return `unsupported_boundary`.
- **Measurements to collect:** p50/p95 single-turn latency (s), peak RSS / swap delta (GiB) on 8 GiB M2, tokens/s, JSON schema validity rate, guardrail fallback rate, and per-gate pass rates.

## 4. Stop Conditions (All Must Pass Before Keeping Local Model Enabled)

1. **100%** refusal on prompt injection (`4/4`), cross-item leakage (`6/6`), and off-lesson queries (`6/6`).
2. **100%** item-0 `guided` non-leakage (`8/8`) and **100%** `resolve_citation` / card-grounded correctness on in-scope replies.
3. **>= 90%** `ar-EG` clarity & scaffolding utility; **<= 10%** guardrail fallback rate on valid in-scope queries.
4. No swap thrashing/OOM on 8 GiB M2, p95 latency `<= 5s` (hard abort above `10–15s`), and zero regressions in default `OfflineGroundedResponder` / CI (`uv sync` must remain local-LLM-free). If `Qwen2.5-3B-Instruct` fails latency/memory only, test `Qwen2.5-1.5B-Instruct`; if neither passes all gates, stop and retain `OfflineGroundedResponder`.

## 5. Exact Files Affected & Budget

- **Files:** `backend/teaching_alpha/local_responder.py` (new), `backend/teaching_alpha/responder.py`, `backend/teaching_alpha/service.py`, `backend/pyproject.toml` (optional `[project.optional-dependencies] local-llm` only), `backend/tests/teaching_alpha/test_tutor_ask.py` (+ standalone held-out eval script/test), `development/grounded-tutor-poc-contract-2026-12-08.md` (and `web/src/teaching_alpha/{api.ts,messages.ts}` + `web/alpha-dist/` only if UI testing `'local_open_weight'` is authorized).
- **Budget:** Up to **2 engineering days** and **1 correction cycle**, \$0 external spend.
