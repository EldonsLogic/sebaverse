# Software units: KEV provenance control and scan-run mapper (6 December 2026)

Software only, synthetic fixtures only. No download, build, CI, scanner or candidate execution. Not a qualification or security clearance.

## E1a review corrections (read-only re-check)
- **Confirmed (observed):** wheel `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` sha256 `ef452a71...2276b3a` matches; `auditwheel.cdx.json` lists `libgcc` and `libstdc++` `14.2.0-r6`; both vendored `.so` carry `GCC: (Alpine 14.2.0) 14.2.0`.
- **Advisory applicability (correction):** `CVE-2026-95619` and `CVE-2026-102010` were observed only as Grype matches on Debian `gcc-14 14.2.0-19` `[wont-fix]` (`parser-p2-3.../blocking-cves.json`); Alpine tracker rows are empty. That Alpine 14.2.0-r6 is affected is **inferred** from the shared upstream version; no affected-range evidence was gathered. The earlier wording "directly relevant" overstates it.
- **Reachability:** not shown (no analysis of `libpdfium` use of aligned `operator new` or `priority_queue::erase_if`).
- **Licensing:** unresolved external-redistribution notice obligations unchanged.
- E1b stays held, now because the vendored runtime is unresolved and unpatchable by Alpine packages, not because a vulnerability is confirmed.

## Units
1. `tools/proofs/kev_provenance.py` + `tools/tests/test_kev_provenance.py` (11 tests): parse/save/verify KEV JSON with sha256, count, version/date, CISA URL allowlist, min_count floor, staleness, duplicate-key and ASCII-CVE checks; `require_kev_for_gate` recomputes `kev_matches` from scanned id groups against the verified set. Limits: record is unsigned (proves self-consistency and freshness, not origin); existing scan code (`postgres_option_c.py:873/895`, `scanner_alpine.py:34/791/865`, `parser_debian.py:1293-1358`) is NOT yet wired to it.
2. `workers/parser/scan_result_mapper.py` + `backend/tests/ingestion/test_scan_result_mapper.py` (24 tests): `map_scan_run` ports the A3 mapper, binds argv via `clamscan_args_digest`, builds `ScanVerdict` only through `from_run`; returns `ScanRunResult` (`verdict` is None on invalid argv or hashes, treat as non-clean). Parity test against A3 on 24 shared cases. Limits: `--database` not bound to `definitions_observed` (caller duty, documented); not wired to broker or `scanner_controller.py`; trusts the scanner's output.

## Independent review: ACCEPT WITH CORRECTIONS (separate read-only agent, attack scripts)
No path found where infected/missing-hash/mismatched argv maps to clean. Confirmed defects, all fixed and re-tested: NaN/inf age limit or clock made stale definitions clean (mapper); KEV any-https-host, tiny catalog, gate ignoring `kev_matches`, Unicode-digit CVE ids, `OverflowError` on huge `max_age_days`, duplicate JSON keys, optional `count`, stat-then-read. Corrected code was not re-reviewed by a second reviewer.

## Tested snapshot (base `9e6033b`, files untracked at test time; commit SHA in ACTIVE-HANDOFF)
- `python3 -m unittest discover -s tools/tests -p 'test_kev_provenance.py'`: 11 OK.
- `backend/.venv/bin/python -m pytest backend/tests/ingestion/test_scan_result_mapper.py -q` (SEBAVERSE_ENV=local DJANGO_DEBUG=1): 24 passed.
- `make test-ingestion`: exit 0, 976 passed, 56 skipped, 35 subtests.
- `python3 -m unittest discover -s tools/tests -p 'test_*.py'`: 525 OK.
- `validate_project.py` and `check_foundation.py`: exit 0. `model_economics.py` not run (no economics docs changed).
- Not run: CI, PostgreSQL probe, any scanner, wiring tests, second review of corrections.

---
# Integration checkpoint (6 December 2026, second pass)

Base `af644ebc`. Software only, synthetic fixtures only; no download, build, scanner, CI, real upload or production enablement.

## Definitions binding (answers "how is `--database` tied to verified content?")
Before: `map_scan_run` accepted a caller-asserted dict of hashes; `--database=/evil` could map clean. Now (`workers/parser/scan_result_mapper.py`): `measure_definitions(host_dir, scan_path=, created_at=)` hashes the real directory (dirfd-based open, O_NOFOLLOW, regular files only, fstat stability check, per-file/total caps) into a sealed `DefinitionsSnapshot` that cannot be built, copied or pickled directly. `map_scan_run` requires before and after snapshots, exactly one `--database` equal to the snapshot `scan_path`, no drift, files equal to the pinned expected set. Non-clean reasons: `definitions_not_measured`, `definitions_path_mismatch`, `definitions_drift`, `definitions_hash_mismatch`. Not bound: the launcher's mount of `host_dir` at `scan_path` (launcher contract), swap-and-restore between measurements, hostile in-process code, `created_at` (launcher-asserted).

## Integrations
1. KEV: `postgres_option_c.summarize_scan` and `scanner_alpine.summarize_scan` now take verified KEV bytes (the unverified `kev_ids` parameter was removed), save `kev.json` + `kev.provenance.json` (no overwrite) and embed `kev_provenance`; `parser_debian.scan_gate` calls `require_kev_for_gate` against the saved file, recomputes `kev_matches` from the Grype report (hash-bound), requires `kev_provenance_verified` and a bound Grype target. Thresholds unchanged. Workflows untouched (they call the CLI, which fetches and saves the bytes itself).
2. Controller: `ScannerController.attest_scan_run` + `ScanRunRecord` (carries `invocation_id`, compared with `hmac.compare_digest`) calls `map_scan_run` with controller-owned source size/hash, scanner id, rules digest and a definitions pin given to the constructor. Signs only if the mapper is clean and the verdict matches the registry scanner id, measured source hash and grant rules digest. Runner is still trusted for exit code, output, argv, expected_path, before/after hashes and snapshots. Legacy `attest_scan` (signs a runner-asserted verdict) is deprecated, not removed (32 test call sites); no production callers.

## Independent reviews (three separate read-only agents with attack scripts; all ACCEPT WITH CORRECTIONS)
- R1 (committed `af644ebc`): all earlier fixes held; A3 itself returns clean for NaN/inf limit and clock (mapper safe). Fixed: test module not registered in `sys.modules` (failed under venv 3.12), FIFO read hang, unvalidated `scanned_id_groups`, untyped errors, forged-record save, overflow and uncapped age limit, argv TOCTOU, lost infected status.
- R2 (integration tree): fixed `invocation_id` binding, docstring overclaims, gate flag/binding/RecursionError hardening, dirfd + total cap.
- R3 (corrections): fixed the one availability bug it found: the gate rejected non-CVE advisory ids (GHSA) that Grype emits as primary ids, which would have failed the gate permanently; the gate now ignores well-formed non-CVE ids and still rejects mangled CVE-like ids; temp files use `mkstemp`. This last fix and its test were not re-reviewed.
- Open, recorded: KEV `min_count` floor stays 500 (a fabricated 500-entry or truncated genuine catalog still passes; needs a release-config pin of catalogVersion/count, a founder or config decision); KEV record proves self-consistency and freshness only; the gate also re-checks the 7-day freshness at gate time, so a gate run more than 7 days after capture fails (intended); generator exceptions from a caller's id iterable propagate unconverted (fail closed).

## Tested snapshot (working tree on `af644ebc`, before commit; commit SHA in ACTIVE-HANDOFF)
- `python3 -m unittest discover -s tools/tests -p 'test_*.py'`: 543 OK (py3.15.2).
- `backend/.venv/bin/python -m unittest discover -s tools/tests -p 'test_kev_provenance.py'`: 17 OK (py3.12.13).
- `make test-ingestion`: 1006 passed, 56 skipped, 35 subtests (run before the final gate-id fix; re-run below).
- `validate_project.py`, `check_foundation.py`, `model_economics.py`: exit 0.
- Not run: CI, PostgreSQL probe, any scanner, launcher change, second review of the last fix.

## Proposal needing authority (not done): real launcher change
`tools/proofs/scanner_a3.py` (held scanner path) must call `measure_definitions` before and after the scan, pass both snapshots and the run record to `attest_scan_run`, and mount `host_dir` at `scan_path`. Changes a held scanner path; no execution implied. Needs founder go-ahead together with any scanner activation.
