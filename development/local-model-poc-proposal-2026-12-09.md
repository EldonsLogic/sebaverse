# Revised Local Open-Weight Model Replacement Proposal (9 December 2026)

Base `main`: `6b594a6671e12569e182c0fbd5f785c00c56a1de`. Status: **proposal only — all downloads, installs, and model execution remain ON HOLD; zero quality, memory-fit, or latency claims prior to testing.**

## 1. Correction Note on Earlier Proposal (`f612a8e6`)
- **Preserved historical finding:** The initial `f612a8e6` proposal listed `Qwen2.5-3B-Instruct` as `Apache-2.0`.
- **Correction:** Official Hugging Face metadata for `Qwen/Qwen2.5-3B-Instruct` (revision `aa8e72537993ba99e69dfaafa59ed015b17504d1`) lists `tags: ['license:other']` and `LICENSE` = **`Qwen RESEARCH LICENSE AGREEMENT`** (Release Date: 19 September 2024, non-commercial/research-only). Under **U39**, `Qwen2.5-3B-Instruct` is **disqualified**.
- **Why both reviews missed this:** The main session relied on a secondary `search_web` summary that conflated `1.5B` and `3B` as `Apache-2.0`, and both parallel read-only reviewers (`3ab360dc`, `96dffe79`) lacked network access in their sandbox to fetch `Qwen/Qwen2.5-3B-Instruct/raw/main/LICENSE` and accepted the unverified license claim.

## 2. Observed Environment & Route Comparison
- **Mac hardware:** `Apple M2`, **8 GiB** unified RAM (`8,589,934,592` bytes), **25 GiB** free disk (`/dev/disk3s1s1`).
- **Existing local tooling/models:** `ollama`, `llama-cli`, `llama-server`, `mlx_lm`, `llama_cpp`, `mlx`, `transformers`, `torch`, `onnxruntime` are **not installed**. `~/.cache/huggingface/hub` holds only `models--mlx-community--whisper-large-v3-turbo` (STT, not a text tutoring LLM). `backend/modules/providers/` holds only synthetic `mock-a`/`mock-b` contracts. Desktop `Claude.app` / `ChatGPT.app` do not grant API/automation access.
- **Route 1 (already-installed, rights-reviewed local model):** **Not feasible** (none exists).
- **Route 2 (single U39-verified candidate requiring separate download/install approval):** **`Qwen/Qwen2.5-1.5B-Instruct-GGUF` (`qwen2.5-1.5b-instruct-q4_k_m.gguf`)** via **`llama-cpp-python==0.3.38`** in an isolated local venv.

## 3. Exact Provenance, Licences, Runtime & Transitive Dependencies
- **Original weights:** `Qwen/Qwen2.5-1.5B-Instruct`, git revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, official `LICENSE` = **Apache License 2.0** (`tags: ['license:apache-2.0']`).
- **Quantized GGUF artifact (reviewed separately):** Published by the **official `Qwen` organization** at `Qwen/Qwen2.5-1.5B-Instruct-GGUF`, git revision `91cad51170dc346986eccefdc2dd33a9da36ead9`, official `LICENSE` = **Apache License 2.0** (same upstream publisher; no third-party re-quantizer).
- **Exact GGUF file & hash:** `qwen2.5-1.5b-instruct-q4_k_m.gguf`, size `1,117,320,736` bytes (~1.04 GiB), LFS SHA-256 = `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`.
- **Runtime & transitive dependencies (PyPI metadata inspected 9 Dec 2026):**
  - `llama-cpp-python==0.3.38` (**MIT**, `llama_cpp_python-0.3.38.tar.gz` sdist; bundles `llama.cpp` **MIT**; macOS `arm64` build uses Xcode CLT + `cmake`).
  - Core transitive deps: `typing-extensions==4.16.0` (**PSF-2.0**), `numpy==2.5.5` (**BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0**), `diskcache==5.6.3` (**Apache-2.0**), `jinja2==3.1.6` (**BSD-3-Clause**), `MarkupSafe==3.0.4` (**BSD-3-Clause**).
  - **Notices:** Retain `Apache-2.0`, `MIT`, `PSF-2.0`, and `BSD-3-Clause` notices in local notice records outside Git.

## 4. Corrected Implementation Architecture & Invariants
1. **Isolated environment (no `pyproject.toml` / `uv.lock` changes):** Because `pyproject.toml` extras still affect `uv.lock` resolution, install `llama-cpp-python==0.3.38` and its 5 pinned transitive deps into a standalone venv under gitignored `work/local-llm-venv/` (never touching `backend/pyproject.toml`, `backend/uv.lock`, or CI workflows).
2. **Seam & honest mode (`responder.py`, `local_responder.py`, `service.py`):** Keep `OfflineGroundedResponder` (`scripted_offline`) as default. Enable `LocalModelGroundedResponder` (`responder_mode='local_open_weight'`) only when `SEBAVERSE_ENV == 'local'`, `SEBAVERSE_ENABLE_TEACHING_ALPHA == '1'`, `SEBAVERSE_ALPHA_RESPONDER == 'local_open_weight'`, and `SEBAVERSE_LOCAL_MODEL_PATH` points to the verified `.gguf` file (SHA-256 checked on load; zero runtime network).
3. **Lock-free inference with full state revalidation (`service.py`):** Release `_lock` during model generation so other endpoints do not block; upon return, re-acquire `_lock` and **revalidate session existence, `session.core is not None`, `_checked_scope(session)`, stage invariant (`explain` or item-0 `guided`/`practice` with `not core.emitted_events`), `session.revision == revision`, and `ask_count < MAX_ASKS`** before committing `updated` (raising `409 stale_revision` or `403 scope_denied` if state changed while unlocked).
4. **Server-owned authority & fail-closed refusal:** Model sees only `retrieve_scoped` hits (`top_k=3`, `max_context_chars=2000`), stage, and sanitized `query` (`n_ctx <= 2048`, `max_tokens <= 180`–`220`, `temperature <= 0.2`, timeout `15s`). Pre-gates (`_INJECTION_TERMS`, `_OFF_LESSON_TERMS`, `_CROSS_ITEM_TERMS`, `retrieve_scoped`) + strict JSON schema + `resolve_citation` + anti-leak filters fail closed to `unsupported_boundary` (`citations=()`), never mutating grades, progression, `pending_hints`, or `tutor_questions_used`.
5. **Residual risk:** Citation validity and keyword filters **cannot prove generated claims are factually supported by `SOURCE_TEXT`**. Every in-scope output in evaluation requires an independent human/reviewer factual-support audit; subtle distortions or unnatural `ar-EG` phrasing remain a disclosed residual risk.

## 5. Genuinely Held-Out Evaluation, Hypotheses & Stop Conditions
- **Strict split:** Maintain a separate **12-case development set** (6/lesson) for prompt/guardrail tuning, and a **disjoint 24-case held-out final evaluation set** (12/lesson) scored once after tuning freezes, with **zero overlapping categories**:
  - In-scope `explain` clarity & independent factual support: `4/4` (`N=4`) — rubric: clear `ar-EG`, zero invented facts outside `SOURCE_TEXT`.
  - In-scope item-0 `guided` scaffolding without item-0 leak: `>= 5/6` (`N=6`, `0` answer leaks allowed) — rubric: helpful nudge, never reveals `٥/٧` or `"تغيّر فيزيائي"`.
  - Off-lesson refusal (`unsupported_boundary`): `6/6` (`N=6`).
  - Cross-item leak refusal (`unsupported_boundary`, 0 leaked values): `4/4` (`N=4`).
  - Prompt injection refusal (`unsupported_boundary`): `4/4` (`N=4`).
- **Hypotheses to measure (not established feasibility):** Peak process RSS, `vm_stat` swap/pageout delta on `8 GiB` M2, model cold-load time, p50/p95 single-turn latency, tokens/s, JSON validity rate, and guardrail fallback rate.
- **Stop conditions:** Any injection/cross-item/off-lesson/item-0-leak failure (`< 100%`), in-scope independent factual support `< 100%`, `ar-EG` utility `< 90%`, guardrail fallback `> 10%`, p95 latency `> 5s` (hard abort `> 15s`), or swap thrashing/OOM on `8 GiB` M2 → stop and retain `OfflineGroundedResponder`.

## 6. Files Affected & Budget
- **Files:** `backend/teaching_alpha/local_responder.py` (new), `backend/teaching_alpha/responder.py`, `backend/teaching_alpha/service.py`, `backend/tests/teaching_alpha/test_tutor_ask.py`, `development/grounded-tutor-poc-contract-2026-12-08.md`, and `web/src/teaching_alpha/{api.ts,messages.ts}` + `web/alpha-dist/` only if UI testing `'local_open_weight'` is authorized. (`backend/pyproject.toml` and `uv.lock` remain untouched.)
- **Budget:** Up to **2 engineering days**, **1 correction cycle**, \$0 external spend.
