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

The A2 recipe is rebuilt per run and is not byte-reproducible (scanner-a3-run-47572788335.md), so the image identity
is: recipe digests + archive digest + the binary digests verified by the launcher + the image ID pinned in-run.
"""
import argparse
import hashlib
import json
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
    sbom = _json(a2_dir / "image-sbom.json")
    source = sbom.get("source") if type(sbom.get("source")) is dict else {}
    metadata = source.get("metadata") if type(source.get("metadata")) is dict else {}
    if not str(metadata.get("path", "")).endswith(ARCHIVE_NAME):
        raise PreflightRefused("sbom_not_of_archive")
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
        "note": "Pre-execution check only. Medium matches are recorded in scan-summary.json; nothing is qualified.",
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
    match = re.search(r"Loaded image(?: ID)?: (\S+)", loaded.stdout or "")
    if not match:
        raise PreflightRefused("docker_load_output_not_understood")
    inspected = runner(["docker", "image", "inspect", "--format", "{{.Id}}", match.group(1)],
                       capture_output=True, text=True, timeout=60)
    image_id = (inspected.stdout or "").strip()
    if inspected.returncode != 0 or DIGEST_RE.fullmatch(image_id) is None:
        raise PreflightRefused("image_unresolved")
    names = [name for name, value in preflight_record["image_digests"].items() if value == image_id]
    if not names:
        raise PreflightRefused("image_id_not_from_archive")
    return {"schema_version": 1, "authority": AUTHORITY, "image_id": image_id, "matches": names,
            "archive_sha256": preflight_record["archive_sha256"]}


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
    args = parser.parse_args(argv)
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
