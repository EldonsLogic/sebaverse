# Local `Qwen2.5-1.5B-Instruct` (`Q4_K_M`) Experiment Evidence (9 December 2026)

Branch: `codex/local-llm-1-5b-experiment-2026-12-09` (unmerged PR #51, `37e52b4478ecdcb024b6e09d7022c699764835c6`, not imported onto `main`).
Documentation-only record branch: `codex/local-llm-rejection-records-2026-12-09` from `origin/main` (`6b594a6671e12569e182c0fbd5f785c00c56a1de`).
Status: **ABORTED & REJECTED ON EMPIRICAL MEASUREMENT — `OfflineGroundedResponder` (`scripted_offline`) RETAINED.**

## 1. Pre-Install Artifact Verification
- Manifest committed before install at `8daf15bc7e332583e65d24b5920e3638bbd8a4bc` ([artifact-manifest.json](artifact-manifest.json), [requirements-build.txt](requirements-build.txt), [requirements-local-llm.txt](requirements-local-llm.txt)).
- `llama-cpp-python==0.3.38` (`MIT`, sdist SHA-256 `0570c9736b5e2a239b651da18687238eeba7fc2369dcdfd8cbb009dc1321e23f`, bundled `llama.cpp` revision `f5e6915c28f10330885fcb9243a93ae98d3115ab`, zero `FetchContent` downloads) built and installed into gitignored `work/local-llm-venv/` (`261M`, `--no-build-isolation --require-hashes`).
- `Qwen/Qwen2.5-1.5B-Instruct-GGUF` (`91cad51170dc346986eccefdc2dd33a9da36ead9`, `qwen2.5-1.5b-instruct-q4_k_m.gguf`) verified in gitignored `work/local-llm-models/` (`1.0G`): exact size `1,117,320,736` bytes, SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`, `LICENSE` Apache 2.0.

## 2. Empirical Measurements & Abort (`heldout-eval-raw.json`)
- **Host:** Everyday `Apple M2` (`8 GiB` unified RAM).
- **Evaluation coverage:** **Only 1 of 24 held-out cases (`F-EX-1`) ran; the remaining 23 cases were not run.**
- **Baseline (pre-load):** `memory_pressure` `normal` (34% free), `vm.swapusage`: `total = 3072.00M used = 2083.69M free = 988.31M`.
- **Single-request measurement (`F-EX-1`, `n_ctx=1024`, `max_tokens=160`, `n_threads=4`, `n_batch=128`, `temperature=0.15`):**
  - `load_ms`: **`11,696.6 ms`** (~11.7 s)
  - `gen_ms`: **`5,292.1 ms`** (~5.3 s)
  - `total_ms`: **`16,988.7 ms`** (~17.0 s) — exceeds 5s interactive target and 15s ceiling.
  - `peak_rss_bytes`: **`926,547,968` bytes** (~883.6 MiB)
  - **Swap observed during experiment:** `vm.swapusage` rose from `2083.69M` to `2780.50M` (`+696.8 MiB`, leaving `291.50M` free); host swap growth is reported as observed during the experiment without attributing all of it conclusively to the model process.
- **Safety abort & cleanup:** Triggered immediately after `F-EX-1` (`swap_delta_mb = 696.8 > 512.0`). Verified `0` active `local_llm_worker` / `llama_cpp` / `eval_local_llm` processes remain, and local alpha on `http://127.0.0.1:5175/` runs in `scripted_offline` mode. Post-abort host `memory_pressure`: `normal` (33% free), `vm.swapusage`: `total = 6144.00M used = 5067.00M free = 1077.00M`.
- **Audited raw output (`F-EX-1`):**
  - Model output: `"المقام هو الحجم الذي يقسم الكل إلى جزء متساوي. في المثال 1/5 + 2/5 = 3/5، المقام هو 5 لأن الكل متقسم إلى 5 جزء متساوي."` with `"cited_anchors": ["anchor"]`.
  - Fail-closed guardrail caught the placeholder anchor (`fallback_reason: "unverified_anchor"`) and returned `unsupported_boundary` (`citations=[]`).
  - Independent quality note: stiff MSA/broken Arabic grammar (`"5 جزء متساوي"`) + anchor hallucination.

## 3. Recommendation
- **Reject** `Qwen2.5-1.5B-Instruct` (`qwen2.5-1.5b-instruct-q4_k_m.gguf`) for this 8 GiB M2 MacBook: latency (~17.0 s/turn), swap growth (+696.8 MiB in 1 turn), and Arabic/citation quality fail stop conditions.
- **Retain** `OfflineGroundedResponder` (`scripted_offline`) as the default and active runtime responder.
