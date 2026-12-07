"""AUTH-051 S2 bound-launcher diagnostic: pre-execution checks and image loading (prepared; never run).

Runs in the held workflow `.github/workflows/scanner-s2-run.yml` only, after the A2 recipe has been rebuilt offline
in the same job (`scanner_alpine.py fetch-verify`, `build-inspect`) and scanned (Syft, Grype, KEV-pinned
`summarize-scan`). Nothing here starts a container.

- `preflight`: the rebuilt archive must use the reviewed A2 recipe (Dockerfile and parent digests), pass static
  inspection, hash to its own build receipt, and have a fresh scan summary from the same run whose verdict is
  CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV, with KEV provenance re-verified now against the committed pin (stale KEV
  evidence refuses; there is no override).
- `load-image`: re-checks the preflight result and archive hash, `docker load`s exactly that archive, and accepts the
  loaded image ID only if it equals the archive's own index, platform-manifest or config digest. That ID is the only
  image reference the probe may use.
- `run-probe`: starts the skeleton's ephemeral PostgreSQL with the reviewed helpers of `tools/run_postgres_smoke.py`
  (imported, never modified: its digest is bound by infra/security-reviewed-findings.json), runs migrations and the
  probe in its real mode against it, and always attempts the reviewed task-owned teardown.

The A2 recipe is rebuilt per run and is not byte-reproducible (scanner-a3-run-47572788335.md), so the image identity
is: recipe digests + archive digest + the binary digests verified by the launcher + the image ID pinned in-run.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.proofs import kev_provenance as kp  # noqa: E402

AUTHORITY = "AUTH-051"
KEV_MAX_AGE_DAYS = 7
SUMMARY_MAX_AGE = timedelta(hours=2)
# The reviewed A2 recipe (development/evidence/scanner-a2-run-47560170696/build-receipt.json).
A2_RECIPE = {
    "dockerfile_sha256": "c91856e113b15d549b158bddc4cce7bb09210a6263f70a1881173d4329a0e3b0",
    "parent_platform_manifest_digest": "sha256:0f49f331d9212aff11b932863be4eb01cdf962969aa86dab7d1ee21ac6f5f52b",
    "parent_config_digest": "sha256:3ea06e4cb95e726ea6c6cc4377570ac4c4050d78710004cbd631ca809daf7e8e",
    "parent_layer_digest": "sha256:881fc932939efef04ca120ad44bbd2c0917851eb247aa4995428afb1e80ede17",
}
CLEARED = "CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV"
DIGEST_RE = re.compile(r"sha256:[0-9a-f]{64}")
ARCHIVE_NAME = "scanner-alpine.oci.tar"


class PreflightRefused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PreflightRefused(f"unreadable:{Path(path).name}") from None
    if type(data) is not dict:
        raise PreflightRefused(f"malformed:{Path(path).name}")
    return data


def _ts(value):
    if type(value) is not str:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def preflight(a2_dir, *, pin_path, now=None):
    """Return the preflight record, or raise PreflightRefused with a fixed code. Starts nothing."""
    now = now or datetime.now(timezone.utc)
    a2_dir = Path(a2_dir)
    receipt = _json(a2_dir / "build-receipt.json")
    for key, want in A2_RECIPE.items():
        if receipt.get(key) != want:
            raise PreflightRefused(f"recipe_mismatch:{key}")
    if receipt.get("image_executed") is not False:
        raise PreflightRefused("image_already_executed")
    archive = a2_dir / ARCHIVE_NAME
    if not archive.is_file() or archive.is_symlink():
        raise PreflightRefused("archive_missing")
    archive_sha = _sha256_file(archive)
    if receipt.get("oci_archive_sha256") != archive_sha:
        raise PreflightRefused("archive_digest_mismatch")
    inspection = _json(a2_dir / "inspection.json")
    if not (inspection.get("apk_layer_verified") is True and inspection.get("merged_permissions_verified") is True
            and inspection.get("archive_sha256") == archive_sha):
        raise PreflightRefused("inspection_not_passed")
    digests = {name: inspection.get(name) for name in ("index_digest", "platform_manifest_digest", "config_digest")}
    if not all(type(v) is str and DIGEST_RE.fullmatch(v) for v in digests.values()):
        raise PreflightRefused("inspection_digests_invalid")
    if (receipt.get("platform_manifest_digest") != digests["platform_manifest_digest"]
            or receipt.get("config_digest") != digests["config_digest"]):
        raise PreflightRefused("receipt_inspection_mismatch")
    summary = _json(a2_dir / "scan-summary.json")
    created = _ts(summary.get("created_at_utc"))
    if created is None or created > now + timedelta(minutes=5) or now - created > SUMMARY_MAX_AGE:
        raise PreflightRefused("scan_summary_not_from_this_run")
    sev = summary.get("by_severity")
    if not (summary.get("pipeline_verdict") == "VERIFIED_PASS" and summary.get("security_clearance_verdict") == CLEARED
            and type(sev) is dict and all(sev.get(k) == 0 for k in ("critical", "high", "unknown"))
            and summary.get("kev_matches") == 0 and summary.get("ignored_matches") == 0
            and summary.get("scanner_qualified") is False):
        raise PreflightRefused("security_gate_not_cleared")
    sbom_path, cves_path = a2_dir / "image-sbom.json", a2_dir / "image-cves.json"
    for key, path in (("sbom_path", sbom_path), ("cves_path", cves_path)):
        if type(summary.get(key)) is not str or Path(summary[key]).resolve() != path.resolve():
            raise PreflightRefused("summary_inputs_not_in_a2_dir")
    sbom = _json(sbom_path)
    source = sbom.get("source") if type(sbom.get("source")) is dict else {}
    metadata = source.get("metadata") if type(source.get("metadata")) is dict else {}
    user_input = str(metadata.get("userInput", "")).removeprefix("oci-archive:")  # Syft image sources have no "path"
    if not (user_input and Path(user_input).resolve() == archive.resolve()
            and metadata.get("architecture") == "amd64" and metadata.get("os") == "linux"
            and metadata.get("imageID") == digests["config_digest"]
            and metadata.get("manifestDigest") == digests["platform_manifest_digest"]):
        raise PreflightRefused("sbom_not_of_archive")
    cves = _json(cves_path)
    target = cves.get("source", {}).get("target") if type(cves.get("source")) is dict else None
    if not (type(target) is dict and target.get("imageID") == digests["config_digest"]
            and target.get("manifestDigest") == digests["platform_manifest_digest"]):
        raise PreflightRefused("cves_not_of_archive")
    artifacts, matches = sbom.get("artifacts"), cves.get("matches")
    if not (type(artifacts) is list and type(matches) is list and summary.get("sbom_artifact_count") == len(artifacts)
            and summary.get("total_matches") == len(matches)):
        raise PreflightRefused("summary_not_of_sbom_and_cves")
    if type(summary.get("embedded_inventory_inconclusive")) is not bool:
        raise PreflightRefused("embedded_inventory_flag_missing")
    try:
        pin = kp.load_kev_pin(pin_path)
        if summary.get("kev_pin_sha256") != pin.pin_sha256:
            raise PreflightRefused("kev_pin_mismatch")
        kp.verify_kev_provenance(summary.get("kev_provenance"), a2_dir / kp.RAW_NAME,
                                 max_age_days=KEV_MAX_AGE_DAYS, pin=pin, now=now)
    except PreflightRefused:
        raise
    except Exception:  # noqa: BLE001 - stale, missing or mismatched KEV evidence refuses; no override exists
        raise PreflightRefused("kev_evidence_not_current") from None
    return {
        "schema_version": 1, "authority": AUTHORITY, "status": "pass", "checked_at_utc": now.isoformat(),
        "recipe": dict(A2_RECIPE), "archive_sha256": archive_sha, "image_digests": digests,
        "scan_summary_created_at_utc": summary["created_at_utc"], "kev_pin_sha256": pin.pin_sha256,
        "kev_catalog_version": summary["kev_provenance"].get("catalogVersion"),
        "kev_date_released": summary["kev_provenance"].get("dateReleased"),
        "embedded_inventory_inconclusive": summary["embedded_inventory_inconclusive"],
        "github_sha": os.environ.get("GITHUB_SHA"),
        "note": ("Pre-execution check only. Medium matches are recorded in scan-summary.json; nothing is qualified. "
                 "embedded_inventory_inconclusive=true means components statically embedded in binaries were not "
                 "fully inventoried, so the zero-severity result does not cover them."),
    }


def load_image(a2_dir, preflight_record, *, runner=None):
    """`docker load` the preflighted archive and return its image ID; refuses on any mismatch."""
    if runner is None:  # never `runner or ...`
        runner = subprocess.run
    if type(preflight_record) is not dict or preflight_record.get("status") != "pass":
        raise PreflightRefused("preflight_not_passed")
    archive = Path(a2_dir) / ARCHIVE_NAME
    if _sha256_file(archive) != preflight_record.get("archive_sha256"):
        raise PreflightRefused("archive_changed")
    loaded = runner(["docker", "load", "--input", str(archive)], capture_output=True, text=True, timeout=300)
    if loaded.returncode != 0:
        raise PreflightRefused("docker_load_failed")
    # Like the reviewed F2 import (run_postgres_smoke.load_derived_image), never parse `docker load` output: look up each
    # digest verified from this archive. The containerd store addresses the image by its platform-manifest (or index)
    # digest; the classic store by its config digest. Real F2 CI imports matched on the platform-manifest digest.
    names = []
    for name in ("platform_manifest_digest", "index_digest", "config_digest"):
        target = preflight_record["image_digests"][name]
        inspected = runner(["docker", "image", "inspect", "--format", "{{.Id}} {{.Os}} {{.Architecture}}", target],
                           capture_output=True, text=True, timeout=60)
        if inspected.returncode == 0 and (inspected.stdout or "").split() == [target, "linux", "amd64"]:
            names.append(name)
    if not names:
        raise PreflightRefused("image_id_not_from_archive")
    image_id = preflight_record["image_digests"][names[0]]
    if _sha256_file(archive) != preflight_record.get("archive_sha256"):
        raise PreflightRefused("archive_changed")
    return {"schema_version": 1, "authority": AUTHORITY, "image_id": image_id, "matches": names,
            "archive_sha256": preflight_record["archive_sha256"]}


PROBE = "backend/tests/ingestion/scanner_s2_probe.py"
MIGRATE_TIMEOUT_SECONDS = 120
PROBE_TIMEOUT_SECONDS = 600  # 120 s + 600 s leaves 180 s of the 15-minute step for pre-use, readiness and teardown
GITHUB_NAMES = ("GITHUB_ACTIONS", "GITHUB_REF", "GITHUB_RUN_ATTEMPT", "GITHUB_SHA")  # SHA: recorded in s2-summary.json


def probe_commands(python, image_id, out_dir):
    """Migrate, then the probe in its real mode (the probe re-checks ref, attempt and image ID itself)."""
    if DIGEST_RE.fullmatch(image_id or "") is None:
        raise PreflightRefused("image_id_invalid")
    return [[python, "backend/manage.py", "migrate", "--noinput"],
            [python, PROBE, "--mode", "real", "--image-id", image_id, "--out-dir", str(out_dir)]]


def run_probe(image_id, out_dir, *, smoke=None, environ=None):
    """Ephemeral PostgreSQL via the reviewed smoke-runner helpers, then the real-mode probe; teardown always attempted.

    Mirrors the container sequence of `run_postgres_smoke.main` (pre-use replay first; internal network; read-only,
    capability-dropped, 512 MiB PostgreSQL; loopback relay; explicit client environment) with only the workload
    commands changed. Returns the teardown report; raises on any failure after attempting teardown."""
    import os
    import secrets
    import shutil
    import time
    import uuid
    if smoke is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("reviewed_run_postgres_smoke", ROOT / "tools/run_postgres_smoke.py")
        smoke = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(smoke)
    environ = os.environ if environ is None else environ
    if environ.get("GITHUB_ACTIONS") != "true" or not sys.platform.startswith("linux"):
        raise PreflightRefused("not_disposable_ci_runner")
    commands = probe_commands(str(ROOT / "backend/.venv/bin/python"), image_id, out_dir)
    report, pin = smoke.verify_preuse()
    runtime = report.get("image_runtime")
    suffix = uuid.uuid4().hex[:10]
    name = "sebaverse-s2db-" + suffix
    password = secrets.token_urlsafe(24)
    envdir = ROOT / ".local/f2"
    envdir.mkdir(parents=True, exist_ok=True)
    envfile = envdir / (suffix + ".env")
    fd = os.open(envfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        output.write("POSTGRES_DB=sebaverse_f2\nPOSTGRES_USER=postgres\nPOSTGRES_PASSWORD=" + password
                     + "\nPGDATA=/tmp/pgdata\nPOSTGRES_HOST_AUTH_METHOD=scram-sha-256\n")
    container = network = relay = None
    failure = None
    try:
        image = smoke.load_derived_image(runtime) if runtime else pin["reference"]
        network = "sebaverse-s2db-net-" + suffix
        smoke.run(["docker", "network", "create", "--internal", "--driver", "bridge", "--label",
                   "dev.sebaverse.task=DEV-006", network], capture_output=True)
        net = json.loads(smoke.run(["docker", "network", "inspect", network, "--format", "{{json .}}"],
                                   capture_output=True).stdout)
        if net.get("Internal") is not True or net.get("Labels", {}).get("dev.sebaverse.task") != "DEV-006":
            raise RuntimeError("Synthetic PostgreSQL network is not task-owned/internal")
        container = smoke.run(["docker", "run", "-d", "--name", name, "--pull=never", "--network", network, "--label",
                               "dev.sebaverse.task=DEV-006", "--user", "postgres", "--read-only", "--memory", "512m",
                               "--pids-limit", "128", "--cpus", "1", "--tmpfs", "/tmp:rw,mode=1777",
                               "--tmpfs", "/var/run/postgresql:rw,mode=3777", "--cap-drop", "ALL",
                               "--security-opt", "no-new-privileges", "--env-file", str(envfile),
                               "--platform", "linux/amd64", image, "postgres"], capture_output=True).stdout.strip()
        if not container:
            raise RuntimeError("Task-owned PostgreSQL container ID missing")
        for _ in range(60):
            probe = subprocess.run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres",
                                    "-d", "sebaverse_f2"], capture_output=True, timeout=5)
            if probe.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Ephemeral PostgreSQL did not become ready")
        endpoints = json.loads(smoke.run(["docker", "inspect", container, "--format", "{{json .NetworkSettings.Networks}}"],
                                         capture_output=True).stdout)
        relay = smoke.LoopbackRelay(smoke.internal_database_address(endpoints, network, net), 5432)
        environment = smoke.client_environment(ROOT, suffix, password, str(relay.port))
        environment.update({key: environ.get(key, "") for key in GITHUB_NAMES})
        for command, limit in zip(commands, (MIGRATE_TIMEOUT_SECONDS, PROBE_TIMEOUT_SECONDS), strict=True):
            smoke.run(command, env=environment, timeout=limit)
    except BaseException as error:  # noqa: BLE001 - teardown below always runs; re-raised after
        failure = error
    errors = smoke.cleanup_owned_resources(relay, container, network, envfile, envdir / (suffix + "-home"))
    teardown = {"schema_version": 1, "authority": AUTHORITY, "status": "fail" if errors else "pass",
                "errors": errors, "scope": "task-owned relay/container/network/credential/home only"}
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "postgres-teardown.json").write_text(json.dumps(teardown, indent=2) + "\n", encoding="utf-8")
    if failure is not None:
        raise failure
    if errors:
        raise RuntimeError("Task-owned PostgreSQL teardown failed")
    shutil.rmtree(envdir / (suffix + "-home"), ignore_errors=True)
    return teardown


def main(argv=None):
    parser = argparse.ArgumentParser(description="AUTH-051 S2 pre-execution checks (no container is started).")
    sub = parser.add_subparsers(dest="command", required=True)
    p_pre = sub.add_parser("preflight")
    p_pre.add_argument("--a2-dir", type=Path, required=True)
    p_pre.add_argument("--kev-pin", type=Path, required=True)
    p_pre.add_argument("--out", type=Path, required=True)
    p_load = sub.add_parser("load-image")
    p_load.add_argument("--a2-dir", type=Path, required=True)
    p_load.add_argument("--preflight", type=Path, required=True)
    p_load.add_argument("--out", type=Path, required=True)
    p_run = sub.add_parser("run-probe")
    p_run.add_argument("--identity", type=Path, required=True)
    p_run.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "run-probe":
        try:
            identity = _json(args.identity)
            if not (identity.get("authority") == AUTHORITY and type(identity.get("matches")) is list
                    and identity["matches"] and type(identity.get("archive_sha256")) is str):
                raise PreflightRefused("identity_not_from_load_image")
            print(json.dumps(run_probe(identity.get("image_id"), args.out_dir)))
        except PreflightRefused as refused:
            print(json.dumps({"authority": AUTHORITY, "status": "refused", "refused": refused.code}))
            return 1
        return 0
    try:
        if args.command == "preflight":
            record = preflight(args.a2_dir, pin_path=args.kev_pin)
        else:
            record = load_image(args.a2_dir, _json(args.preflight))
    except PreflightRefused as refused:
        record = {"schema_version": 1, "authority": AUTHORITY, "status": "refused", "refused": refused.code}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(record))
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
