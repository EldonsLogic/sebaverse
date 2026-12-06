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
