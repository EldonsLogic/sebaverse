# Authenticated provider connection preparation — 11 December 2026

R062/R067/R070. One bounded client-preparation unit after founder continuation, no API/model invocation or secret collection. Threat: leaking a key or transmitting content to the wrong host when a future client activates. Budget: existing stdlib only, one implementation/review cycle plus focused tests; no deployment or new dependencies.

## Prerequisite verified

Draft PR #56 final head `88b743d2f09252fb19eea4acb4a6650befbe5e09` passed all six checks, including gated PostgreSQL probes. Stack #53–#56 remains unmerged. New branch extends #56; it does not pretend these components are on main.

## Factory boundary

Prepare a factory for exact provider/model hosts and paths. It is disabled by default, before any environment or TLS access. Keys come only from the environment when enabled by trusted backend code; tests supply fake mappings. No key is written to disk, logs, browser bundles, URLs, repr, errors or evidence. A factory is not a budget grant and not an approved content-export decision.

Real connection construction is lazy; TLS uses Python default certificate/hostname verification. No plaintext fallback, proxy, caller-set auth/host headers, redirects, alternate paths or automatic retries. Actual cooperative/hard cancellation, DNS timing, account balances/model access, privacy mode, network behavior and billing have not been tested. A live controller still needs explicit ownership of the call lifecycle.

## Provenance guard

Existing run_exchange is a simulated fixture runner. It must reject an authenticated factory rather than emit a simulated usage receipt after a real request. This guard is protection against accidental internal misuse, not hostile arbitrary Python code; no authenticated call path is exposed to the learner UI or a CLI in this unit.

## Live decision status

Claude evaluation ceiling is USD 30 aggregate across sessions, not a target. Gemini remains zero billed/free-tier-only. Keys are not available in the agent environment, and no values are sought in project files. No consumer subscription implies API credits. Before live tests: provider/project terms, export rights, exact model/rates, durable global cap, native usage provenance, source/answer checks and operator key setup.

Official references inspected on 11 December:
- https://platform.claude.com/docs/en/models/haiku-4-5/overview
- https://platform.claude.com/docs/en/about-claude/pricing
- https://ai.google.dev/gemini-api/docs/pricing

These are dated vendor claims, not proof of account entitlement or quality. No price or availability is activated by this unit.

## Final review and local results

Two concurrent workers owned factory and tests; root integrated provenance/TLS corrections; independent auth_connection_review returned verified after two small guard/test corrections. Final focused auth+transport: 79 passed independently. New auth tests: 40; resilience: 238. Full backend: 1644 passed/15 skipped in 13.03s. Tools:195 passed in5.052s; printed npm timeout is an intentional negative fixture. Artifact/economics/foundation checks pass. No browser/build rerun because runtime/web unchanged.

The first disabled-path test patched an obsolete helper; it now patches the actual TLS helper. The provenance guard now requires an exact str before comparing. Root uses SSLContext(PROTOCOL_TLS_CLIENT) with default server trust rather than create_default_context so diagnostic SSLKEYLOGFILE is not opened at all; a regression verifies no file creation and certificate/hostname verification remains enabled. Python reference: https://docs.python.org/3.12/library/ssl.html .

No provider key read, external model call, handshake, account proof, real pricing/cost or quality evaluation has run. Request byte bounds do not validate the provider body schema; that belongs to the request codec/coordinator. Fake constructor injection is a trusted testing seam, not hostile-code isolation.

### Exact tested source hashes

- `backend/modules/providers/authentication.py`: `7239f344bfceae707eaa95d86888890b170e755b0e80c1823e3a90dc0578b2bc`
- `backend/modules/providers/transport.py`: `a88fab0b63228fea0a673a44295abe7a73aa89024ea96d8c8c2cb78e862a2d08`
- `backend/tests/resilience/test_provider_authentication.py`: `559cbd2da1fd9d1b2354bf3c5c7d7fe406308ba9cab14401510319dc2f733221`

Publish as a dependent draft PR against #56. CI is pending publication at this record checkpoint; final PR check state must be queried, not inferred from local results. No merge permission.
