# Authored scanner qualification inputs

DEV-010, R040/R041/R046, existing AUTH-004 synthetic scope. `synthetic_fixtures.build_synthetic_fixture_bundle()` returns three immutable original test artifacts and their SHA-256 manifest entirely in memory. Standard library only; no file writes, external input, scanner command or approved-asset mutation.

- Sebaverse.TestOnly.CleanCandidate.pdf: intended clean-path input, NOT a clean verdict.
- Sebaverse.TestOnly.DetectionTarget.pdf: distinct original PDF.
- Sebaverse.TestOnly.DetectionTarget.hdb: test-only ClamAV hash rule matching the second PDF's exact MD5 and byte count. Never merge into or describe as official definitions.

Bundle is 1,949 bytes. MD5 is used only for the scanner's HDB format; the separate manifest binds all artifacts with SHA-256. Labels describe future test roles, not observed scanner behavior. No EICAR or malware sample included in this preparation slice.

Run `python3 -m unittest tools.tests.test_scanner_fixtures -v` for structural offsets/stream lengths, exact target/mutation binding, manifest, determinism, immutability and size tests. This is not extraction fidelity, PDF rendering, antivirus detection or isolation proof. Independent review receipt: [scanner-fixture-review-2026-12-01.json](../../development/evidence/scanner-fixture-review-2026-12-01.json).

Before a native qualification run: qualify exact runtime and separate signed/fresh definitions, review rights and isolated run config, then explicitly keep test rule separate. Existing review-plan failure cases and direct vendor test-pattern detection remain required; this helper does not replace them or enable ingestion.
