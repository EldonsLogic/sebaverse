"""AUTH-051 S2 pre-execution checks and held workflow guards. No docker, no network, fixed clocks."""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("scanner_s2_under_test", ROOT / "tools/proofs/scanner_s2.py")
s2 = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = s2
_spec.loader.exec_module(s2)
kp = s2.kp
PIN = ROOT / "infra/security/kev-pin.json"
KEV_BYTES = ROOT / "development/evidence/kev-pin-refresh-2026-12-07/raw/source-1.bytes"
WORKFLOW = ROOT / ".github/workflows/scanner-s2-run.yml"
REAL_SBOM = ROOT / "development/evidence/f2-passed-43730557172/security/image-sbom.json"  # real Syft oci-archive SBOM
REAL_CVES = ROOT / "development/evidence/scanner-a2-run-47560170696/image-cves.json"  # real Grype report from A2
REF = "codex/scanner-s2-authorized-20261207"
NOW = datetime(2026, 12, 8, 0, 0, tzinfo=timezone.utc)  # inside the committed pin's proof window
DIGESTS = {"index_digest": "sha256:" + "1" * 64, "platform_manifest_digest": "sha256:" + "2" * 64,
           "config_digest": "sha256:" + "3" * 64}


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


class Fixture:
    """A run directory shaped like the workflow's work/scanner-a2 after a passing rebuild and scan."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="s2-pre-"))
        archive = self.dir / s2.ARCHIVE_NAME
        archive.write_bytes(b"synthetic oci archive bytes")
        self.archive_sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.receipt = {**s2.A2_RECIPE, "image_executed": False, "oci_archive_sha256": self.archive_sha,
                        "platform_manifest_digest": DIGESTS["platform_manifest_digest"],
                        "config_digest": DIGESTS["config_digest"]}
        self.inspection = {"apk_layer_verified": True, "merged_permissions_verified": True,
                           "archive_sha256": self.archive_sha, **DIGESTS}
        pin = kp.load_kev_pin(PIN)
        source = next(s for s in pin.sources if s["final_url"].startswith("https://www.cisa.gov/"))
        raw = KEV_BYTES.read_bytes()
        prov = kp.parse_kev_bytes(raw, source_url=source["final_url"], fetched_at=source["fetched_at"])
        kp.save_kev_artifact(raw, prov, self.dir)
        self.summary = {"created_at_utc": (NOW - timedelta(minutes=10)).isoformat(), "pipeline_verdict": "VERIFIED_PASS",
                        "security_clearance_verdict": s2.CLEARED,
                        "by_severity": {"critical": 0, "high": 0, "unknown": 0, "medium": 3},
                        "kev_matches": 0, "ignored_matches": 0, "scanner_qualified": False,
                        "kev_pin_sha256": pin.pin_sha256, "kev_provenance": prov.to_record(),
                        "sbom_path": str(self.dir / "image-sbom.json"), "cves_path": str(self.dir / "image-cves.json"),
                        "sbom_artifact_count": 2, "total_matches": 3, "embedded_inventory_inconclusive": True}
        image = {"imageID": DIGESTS["config_digest"], "manifestDigest": DIGESTS["platform_manifest_digest"]}
        # Shapes copied from real Syft/Grype output in committed evidence; only identity values are replaced.
        real_sbom = json.loads(REAL_SBOM.read_text(encoding="utf-8"))
        metadata = {**real_sbom["source"]["metadata"], **image, "userInput": str(archive)}
        self.sbom = {"source": {**real_sbom["source"], "metadata": metadata}, "artifacts": [{}, {}]}
        real_cves = json.loads(REAL_CVES.read_text(encoding="utf-8"))
        target = {**real_cves["source"]["target"], **image, "userInput": str(archive)}
        self.cves = {"source": {**real_cves["source"], "target": target}, "matches": [{}, {}, {}]}
        self.save()

    def save(self):
        _write(self.dir / "build-receipt.json", self.receipt)
        _write(self.dir / "inspection.json", self.inspection)
        _write(self.dir / "scan-summary.json", self.summary)
        _write(self.dir / "image-sbom.json", self.sbom)
        _write(self.dir / "image-cves.json", self.cves)

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.cleanup)

    def refused(self, code, now=NOW):
        with self.assertRaises(s2.PreflightRefused) as caught:
            s2.preflight(self.fx.dir, pin_path=PIN, now=now)
        self.assertEqual(caught.exception.code, code)

    def test_passing_run_directory(self):
        record = s2.preflight(self.fx.dir, pin_path=PIN, now=NOW)
        self.assertEqual(record["status"], "pass")
        self.assertEqual(record["archive_sha256"], self.fx.archive_sha)
        self.assertEqual(record["image_digests"], DIGESTS)
        self.assertEqual(record["kev_catalog_version"], "2026.12.04")

    def test_recipe_must_be_the_reviewed_a2_recipe(self):
        for key in s2.A2_RECIPE:
            with self.subTest(key=key):
                saved = self.fx.receipt[key]
                self.fx.receipt[key] = "sha256:" + "f" * 64
                self.fx.save()
                self.refused(f"recipe_mismatch:{key}")
                self.fx.receipt[key] = saved
                self.fx.save()

    def test_archive_must_match_its_receipt(self):
        (self.fx.dir / s2.ARCHIVE_NAME).write_bytes(b"other bytes")
        self.refused("archive_digest_mismatch")

    def test_inspection_must_pass_and_bind_the_archive(self):
        self.fx.inspection["merged_permissions_verified"] = False
        self.fx.save()
        self.refused("inspection_not_passed")

    def test_receipt_and_inspection_digests_must_agree(self):
        self.fx.receipt["config_digest"] = "sha256:" + "9" * 64
        self.fx.save()
        self.refused("receipt_inspection_mismatch")

    def test_scan_summary_must_be_from_this_run(self):
        self.fx.summary["created_at_utc"] = (NOW - timedelta(hours=3)).isoformat()
        self.fx.save()
        self.refused("scan_summary_not_from_this_run")

    def test_security_gate_must_be_cleared(self):
        for mutate in (lambda s: s["by_severity"].update(high=1), lambda s: s.update(kev_matches=1),
                       lambda s: s.update(security_clearance_verdict="NOT_CLEARED_BLOCKED_HIGH"),
                       lambda s: s.update(pipeline_verdict="PIPELINE_NOT_VERIFIED"),
                       lambda s: s.update(ignored_matches=1), lambda s: s["by_severity"].update(unknown=1)):
            with self.subTest():
                fx = Fixture()
                self.addCleanup(fx.cleanup)
                mutate(fx.summary)
                fx.save()
                with self.assertRaises(s2.PreflightRefused) as caught:
                    s2.preflight(fx.dir, pin_path=PIN, now=NOW)
                self.assertEqual(caught.exception.code, "security_gate_not_cleared")

    def test_sbom_must_describe_the_archive(self):
        for key, value in (("userInput", "work/other/" + s2.ARCHIVE_NAME), ("userInput", ""), ("architecture", "arm64"),
                           ("os", "windows")):
            with self.subTest(key=key, value=value):
                fx = Fixture()
                self.addCleanup(fx.cleanup)
                fx.sbom["source"]["metadata"][key] = value
                fx.save()
                with self.assertRaises(s2.PreflightRefused) as caught:
                    s2.preflight(fx.dir, pin_path=PIN, now=NOW)
                self.assertEqual(caught.exception.code, "sbom_not_of_archive")

    def test_real_syft_metadata_keys_are_what_preflight_reads(self):
        metadata = json.loads(REAL_SBOM.read_text(encoding="utf-8"))["source"]["metadata"]
        self.assertNotIn("path", metadata)  # Syft image sources carry the archive in userInput
        for key in ("userInput", "imageID", "manifestDigest", "architecture", "os"):
            self.assertIn(key, metadata)
        target = json.loads(REAL_CVES.read_text(encoding="utf-8"))["source"]["target"]
        for key in ("imageID", "manifestDigest"):
            self.assertIn(key, target)

    def test_oci_archive_prefix_in_user_input_is_accepted(self):
        self.fx.sbom["source"]["metadata"]["userInput"] = "oci-archive:" + str(self.fx.dir / s2.ARCHIVE_NAME)
        self.fx.save()
        self.assertEqual(s2.preflight(self.fx.dir, pin_path=PIN, now=NOW)["status"], "pass")

    def test_sbom_must_name_the_archive_image_digests(self):
        for key in ("imageID", "manifestDigest"):
            with self.subTest(key=key):
                fx = Fixture()
                self.addCleanup(fx.cleanup)
                fx.sbom["source"]["metadata"][key] = "sha256:" + "8" * 64
                fx.save()
                with self.assertRaises(s2.PreflightRefused) as caught:
                    s2.preflight(fx.dir, pin_path=PIN, now=NOW)
                self.assertEqual(caught.exception.code, "sbom_not_of_archive")

    def test_cve_report_must_target_the_archive_image(self):
        for key in ("imageID", "manifestDigest"):
            with self.subTest(key=key):
                fx = Fixture()
                self.addCleanup(fx.cleanup)
                fx.cves["source"]["target"][key] = "sha256:" + "8" * 64
                fx.save()
                with self.assertRaises(s2.PreflightRefused) as caught:
                    s2.preflight(fx.dir, pin_path=PIN, now=NOW)
                self.assertEqual(caught.exception.code, "cves_not_of_archive")

    def test_summary_must_be_computed_from_these_sbom_and_cve_files(self):
        for mutate, code in ((lambda f: f.summary.update(sbom_path="/elsewhere/image-sbom.json"), "summary_inputs_not_in_a2_dir"),
                             (lambda f: f.summary.update(cves_path=None), "summary_inputs_not_in_a2_dir"),
                             (lambda f: f.summary.update(sbom_artifact_count=3), "summary_not_of_sbom_and_cves"),
                             (lambda f: f.summary.update(total_matches=0), "summary_not_of_sbom_and_cves"),
                             (lambda f: f.summary.pop("embedded_inventory_inconclusive"), "embedded_inventory_flag_missing")):
            with self.subTest(code=code):
                fx = Fixture()
                self.addCleanup(fx.cleanup)
                mutate(fx)
                fx.save()
                with self.assertRaises(s2.PreflightRefused) as caught:
                    s2.preflight(fx.dir, pin_path=PIN, now=NOW)
                self.assertEqual(caught.exception.code, code)

    def test_preflight_records_the_embedded_inventory_limit(self):
        record = s2.preflight(self.fx.dir, pin_path=PIN, now=NOW)
        self.assertIs(record["embedded_inventory_inconclusive"], True)

    def test_stale_kev_refuses_with_no_override(self):
        # One microsecond after the proof-consumer end (dateReleased + 7 days); summary age itself is fine.
        late = datetime(2026, 12, 11, 18, 49, 17, 545901, tzinfo=timezone.utc)
        self.fx.summary["created_at_utc"] = (late - timedelta(minutes=10)).isoformat()
        self.fx.save()
        self.refused("kev_evidence_not_current", now=late)
        self.assertNotIn("override", json.dumps(s2.A2_RECIPE))
        self.assertNotRegex((ROOT / "tools/proofs/scanner_s2.py").read_text(), r"(?i)--(force|skip|allow-stale)")

    def test_kev_pin_must_be_the_committed_pin(self):
        self.fx.summary["kev_pin_sha256"] = "0" * 64
        self.fx.save()
        self.refused("kev_pin_mismatch")

    def test_tampered_kev_artifact_refuses(self):
        (self.fx.dir / kp.RAW_NAME).write_bytes(b"{}")
        self.refused("kev_evidence_not_current")


class FakeDocker:
    """`docker load` prints nothing the code relies on; `image inspect` resolves only `resolvable` digests, each to itself
    (containerd store: platform-manifest/index digest; classic store: config digest)."""

    def __init__(self, resolvable, load_rc=0, platform="linux amd64", load_stdout="Loaded image: something:else\n"):
        self.resolvable, self.load_rc, self.platform, self.load_stdout = set(resolvable), load_rc, platform, load_stdout
        self.calls = []

    def __call__(self, cmd, **_kw):
        self.calls.append(list(cmd))
        if cmd[:2] == ["docker", "load"]:
            return subprocess.CompletedProcess(cmd, self.load_rc, self.load_stdout, "")
        if cmd[:3] == ["docker", "image", "inspect"]:
            target = cmd[-1]
            if target in self.resolvable:
                return subprocess.CompletedProcess(cmd, 0, f"{target} {self.platform}\n", "")
            return subprocess.CompletedProcess(cmd, 1, "", "No such image")
        raise AssertionError(f"unexpected docker call {cmd[:2]}")


class LoadImageTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.cleanup)
        self.record = s2.preflight(self.fx.dir, pin_path=PIN, now=NOW)

    def test_containerd_store_resolves_the_platform_manifest_digest(self):
        docker = FakeDocker([DIGESTS["platform_manifest_digest"], DIGESTS["index_digest"]])
        out = s2.load_image(self.fx.dir, self.record, runner=docker)
        self.assertEqual(out["image_id"], DIGESTS["platform_manifest_digest"])
        self.assertEqual(out["matches"], ["platform_manifest_digest", "index_digest"])
        self.assertFalse(any(c[:2] in (["docker", "run"], ["docker", "create"]) for c in docker.calls))

    def test_classic_store_resolves_the_config_digest(self):
        out = s2.load_image(self.fx.dir, self.record, runner=FakeDocker([DIGESTS["config_digest"]]))
        self.assertEqual((out["image_id"], out["matches"]), (DIGESTS["config_digest"], ["config_digest"]))

    def test_load_output_is_never_trusted(self):
        for stdout in ("", "Loaded image ID: sha256:" + "8" * 64 + "\n", "Loaded image: a\nLoaded image: b\n"):
            with self.subTest(stdout=stdout):
                out = s2.load_image(self.fx.dir, self.record,
                                    runner=FakeDocker([DIGESTS["platform_manifest_digest"]], load_stdout=stdout))
                self.assertEqual(out["image_id"], DIGESTS["platform_manifest_digest"])

    def test_no_archive_digest_resolves_refuses(self):
        with self.assertRaises(s2.PreflightRefused) as caught:
            s2.load_image(self.fx.dir, self.record, runner=FakeDocker(["sha256:" + "8" * 64]))
        self.assertEqual(caught.exception.code, "image_id_not_from_archive")

    def test_wrong_platform_refuses(self):
        with self.assertRaises(s2.PreflightRefused) as caught:
            s2.load_image(self.fx.dir, self.record,
                          runner=FakeDocker([DIGESTS["platform_manifest_digest"]], platform="linux arm64"))
        self.assertEqual(caught.exception.code, "image_id_not_from_archive")

    def test_archive_changed_after_preflight_refuses_before_docker(self):
        (self.fx.dir / s2.ARCHIVE_NAME).write_bytes(b"swapped")
        docker = FakeDocker([DIGESTS["index_digest"]])
        with self.assertRaises(s2.PreflightRefused) as caught:
            s2.load_image(self.fx.dir, self.record, runner=docker)
        self.assertEqual((caught.exception.code, docker.calls), ("archive_changed", []))

    def test_failed_preflight_or_load_refuses(self):
        with self.assertRaises(s2.PreflightRefused):
            s2.load_image(self.fx.dir, {"status": "refused"}, runner=FakeDocker([DIGESTS["index_digest"]]))
        with self.assertRaises(s2.PreflightRefused) as caught:
            s2.load_image(self.fx.dir, self.record, runner=FakeDocker([DIGESTS["index_digest"]], load_rc=1))
        self.assertEqual(caught.exception.code, "docker_load_failed")


class FakeSmoke:
    """Stands in for the reviewed tools/run_postgres_smoke.py helpers; records calls, starts nothing."""

    def __init__(self, fail_on=None):
        self.fail_on, self.commands, self.cleaned, self.envs = fail_on, [], [], []

    def verify_preuse(self):
        return {"image_runtime": None}, {"reference": "postgres@sha256:" + "4" * 64}

    def run(self, command, **kw):
        self.commands.append(list(command))
        self.envs.append(dict(kw.get("env") or {}))
        if self.fail_on and self.fail_on in command:
            raise subprocess.CalledProcessError(1, command[:2])
        if command[:3] == ["docker", "network", "inspect"]:
            return subprocess.CompletedProcess(command, 0, json.dumps({"Internal": True, "Labels": {"dev.sebaverse.task": "DEV-006"}}), "")
        if command[:2] == ["docker", "run"]:
            return subprocess.CompletedProcess(command, 0, "cid\n", "")
        if command[:2] == ["docker", "inspect"]:
            return subprocess.CompletedProcess(command, 0, "{}", "")
        return subprocess.CompletedProcess(command, 0, "", "")

    def internal_database_address(self, *_a):
        return "10.0.0.2"

    class LoopbackRelay:
        port = 55432

        def __init__(self, *_a):
            pass

    def client_environment(self, root, suffix, password, port):
        return {"POSTGRES_PASSWORD": password, "POSTGRES_PORT": port}

    def cleanup_owned_resources(self, relay, container, network, envfile, home):
        self.cleaned.append((container, network))
        envfile.unlink(missing_ok=True)
        return []


class RunProbeTests(unittest.TestCase):
    GH = {"GITHUB_ACTIONS": "true", "GITHUB_REF": "refs/heads/" + REF, "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": "c" * 40}
    IMAGE = "sha256:" + "6" * 64

    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="s2-run-"))
        self.addCleanup(shutil.rmtree, self.out, True)
        ready = mock.patch.object(s2.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"", b""))
        ready.start()
        self.addCleanup(ready.stop)
        plat = mock.patch.object(s2.sys, "platform", "linux")
        plat.start()
        self.addCleanup(plat.stop)

    def test_refuses_off_the_ci_runner_or_with_a_bad_image_id(self):
        smoke = FakeSmoke()
        for environ, image in (({}, self.IMAGE), (self.GH, "sebaverse:candidate"), (self.GH, None)):
            with self.assertRaises(s2.PreflightRefused):
                s2.run_probe(image, self.out, smoke=smoke, environ=environ)
        self.assertEqual(smoke.commands, [])

    def test_migrate_then_real_probe_with_the_pinned_id_and_teardown(self):
        smoke = FakeSmoke()
        report = s2.run_probe(self.IMAGE, self.out, smoke=smoke, environ=self.GH)
        workload = [c for c in smoke.commands if c[0].endswith("python")]
        self.assertEqual([c[1:] for c in workload], [
            ["backend/manage.py", "migrate", "--noinput"],
            [s2.PROBE, "--mode", "real", "--image-id", self.IMAGE, "--out-dir", str(self.out)]])
        pg = next(c for c in smoke.commands if c[:2] == ["docker", "run"])
        for flag in ("--read-only", "--cap-drop", "ALL", "--memory", "512m", "--pull=never", "no-new-privileges"):
            self.assertIn(flag, pg)
        self.assertEqual((report["status"], smoke.cleaned), ("pass", [("cid", pg[pg.index("--network") + 1])]))
        probe_env = smoke.envs[smoke.commands.index(workload[1])]
        self.assertEqual(probe_env["GITHUB_SHA"], "c" * 40)  # the probe records the commit under test
        saved = (self.out / "postgres-teardown.json").read_text()
        self.assertNotIn("POSTGRES_PASSWORD", saved)

    def test_probe_failure_still_tears_down_and_reraises(self):
        smoke = FakeSmoke(fail_on=s2.PROBE)
        with self.assertRaises(subprocess.CalledProcessError):
            s2.run_probe(self.IMAGE, self.out, smoke=smoke, environ=self.GH)
        self.assertEqual(len(smoke.cleaned), 1)
        self.assertEqual(json.loads((self.out / "postgres-teardown.json").read_text())["status"], "pass")

    def test_reviewed_smoke_runner_is_unchanged(self):
        bound = json.loads((ROOT / "infra/security-reviewed-findings.json").read_text())
        digests = {d for entry in bound.get("findings", bound if isinstance(bound, list) else [])
                   if isinstance(entry, dict) for k, d in entry.get("workload_files", {}).items()
                   if k == "tools/run_postgres_smoke.py"}
        actual = hashlib.sha256((ROOT / "tools/run_postgres_smoke.py").read_bytes()).hexdigest()
        self.assertIn(actual, (ROOT / "infra/security-reviewed-findings.json").read_text())
        self.assertTrue(digests <= {actual})


class WorkflowGuards(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_trigger_is_only_the_reserved_ref(self):
        on = re.search(r"^on:\n((?:\s+.*\n)+?)(?=^\S)", self.text, re.M).group(1)
        self.assertEqual(re.findall(r"^\s+- (\S+)$", on, re.M), [REF])
        for word in ("pull_request", "workflow_dispatch", "schedule", "workflow_run", "repository_dispatch"):
            self.assertNotIn(word, self.text)

    def test_one_attempt_guard_runs_first(self):
        first = re.search(r"steps:\n\s+- name: (.*)\n\s+run: \|\n((?:\s{10}.*\n)+)", self.text)
        self.assertEqual(first.group(1), "One attempt on the reserved ref only")
        for line in (f'test "$GITHUB_REF" = "refs/heads/{REF}"', 'test "$GITHUB_RUN_ATTEMPT" = "1"',
                     'test "$GITHUB_EVENT_NAME" = "push"', 'test "$REF_CREATED" = "true"',
                     'test "$REF_FORCED" = "false"', 'test -z "$(docker ps -aq)"'):
            self.assertIn(line, first.group(2))
        guard = self.text[first.start():self.text.index("- uses: actions/checkout")]
        self.assertIn("REF_CREATED: ${{ github.event.created }}", guard)  # later pushes to the ref are refused
        self.assertIn("REF_FORCED: ${{ github.event.forced }}", guard)
        expressions = [line.strip() for line in self.text.splitlines() if "${{" in line]
        self.assertTrue(all(re.fullmatch(r"[A-Z_]+: \$\{\{ [\w.]+ \}\}(/[\w/-]+)?", e) for e in expressions),
                        expressions)  # expressions only as env values, never inside a shell line

    def test_probe_timeout_leaves_room_inside_the_step(self):
        step = re.search(r"timeout-minutes: (\d+)\n(?:.*\n){0,3}.*scanner_s2.py run-probe", self.text)
        self.assertEqual(step.group(1), "15")
        self.assertLessEqual(s2.MIGRATE_TIMEOUT_SECONDS + s2.PROBE_TIMEOUT_SECONDS, 15 * 60 - 180)

    def test_unchecked_receipts_are_discarded_before_upload_and_teardown_is_valid_json(self):
        discard = self.text.index("test -f work/scanner-s2/probe/s2-summary.json || rm -rf work/scanner-s2/probe/receipts")
        self.assertLess(self.text.index("Assert no containers remain"), discard)
        self.assertLess(discard, self.text.index("actions/upload-artifact"))
        self.assertIn("json.dumps({\"remaining_containers\"", self.text)
        self.assertNotIn("printf '{\"remaining_containers\"", self.text)

    def test_limits_permissions_and_no_secrets(self):
        self.assertIn("permissions:\n  contents: read\n", self.text)
        self.assertIn("cancel-in-progress: false", self.text)
        self.assertEqual(re.findall(r"^    timeout-minutes: (\d+)$", self.text, re.M), ["45"])
        self.assertEqual(len(re.findall(r"^  \S+:$", self.text.split("jobs:", 1)[1], re.M)), 1)  # one job
        for word in ("secrets.", "continue-on-error", "matrix", "--retry", "max-attempts", "GITHUB_TOKEN", "id-token"):
            self.assertNotIn(word, self.text)
        for uses in re.findall(r"uses: (\S+)", self.text):
            self.assertRegex(uses, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
        self.assertIn("retention-days: 14", self.text)

    def test_order_gate_before_load_before_any_container(self):
        idx = {name: self.text.index(name) for name in (
            "summarize-scan", "scanner_s2.py preflight", "check_reports.py --scope synthetic-ci",
            "scanner_s2.py load-image", "scanner_s2.py run-probe", "Assert no containers remain")}
        self.assertEqual(sorted(idx, key=idx.get), list(idx))
        self.assertNotIn("docker run", self.text)
        self.assertNotIn("buildx build", self.text)  # the executed image is the scanned archive, not a second build

    def test_no_official_definitions_or_registry_changes(self):
        for word in ("freshclam", "database.clamav.net", "main.cvd", "daily.cvd", "approved-assets", "docker push",
                     "docker login", "ghcr.io"):
            self.assertNotIn(word, self.text)

    def test_artifacts_are_bounded_receipts(self):
        paths = re.search(r"path: \|\n((?:\s{12}\S.*\n)+)", self.text).group(1).split()
        self.assertTrue(all(p.startswith("work/") and p.endswith(".json") for p in paths), paths)
        self.assertNotIn("work/scanner-a2/image-sbom.json", paths)


if __name__ == "__main__":
    unittest.main()
