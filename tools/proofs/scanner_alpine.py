"""AUTH-034 scanner candidate (Alpine + ClamAV 1.4.7): offline verified APK bootstrap, static OCI inspector, scan summarizer.

Mirrors tools/proofs/postgres_option_c.py (imported, never edited). Nothing here starts clamscan, freshclam or
any container from the built image. The verdicts it writes never state that the scanner is qualified.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from postgres_option_c import (  # noqa: E402
    APK_DB_ALLOWED_PATHS,
    APK_LOG_PATH,
    ALLOWED_APK_LOG_MODES,
    INHERITED_CONFIG_KEYS,
    MAX_APK_LOG_BYTES,
    MAX_ARCHIVE,
    MAX_JSON,
    SHA,
    _apply_layer_to_fs,
    KEV_MAX_AGE_DAYS,
    kp,
    resolve_kev,
    _https_get,
    _normalize_layer_path,
    _parse_apk_installed,
    _require,
    _sha256_bytes,
    _sha256_file,
    verify_apk_bytes,
)

ROOT = Path(__file__).resolve().parents[2]
RECIPE_REL = "infra/local/scanner-alpine"
DEFAULT_OUT = ROOT / "work/scanner-a2"
MAX_APK = 32 * 1024 * 1024
MAX_PARENT_LAYER = 64 * 1024 * 1024
EXPECTED_PACKAGE_COUNT = 24
EXPECTED_AUTHORITY = "AUTH-034"
USER_SPEC = "65534:65534"
PARENT_REPOSITORY = "docker.io/library/alpine"
OCI_NAME = "scanner-alpine.oci.tar"
APK_URL = re.compile(r"https://dl-cdn\.alpinelinux\.org/alpine/v3\.24/(?:main|community)/x86_64/[A-Za-z0-9_.+\-]+\.apk")
EMBEDDED_MARKER = re.compile(rb"registry/src/[^/]+/([A-Za-z0-9_\-]+)-(\d+\.\d+\.\d+[0-9A-Za-z.\-+]*)/")
EMBEDDED_NOTE = (
    "Heuristic inventory only: Rust crate names/versions are recovered from cargo registry path strings embedded "
    "in the scanned binaries. It can miss statically linked components without such strings and is not an SBOM."
)
SEVERITIES = ("critical", "high", "medium", "low", "negligible", "unknown")
MAX_DIR_ID = 999


class _TrackPaths:
    """Set-like predicate telling the layer replayer which file contents to keep."""

    def __contains__(self, norm: object) -> bool:
        return isinstance(norm, str) and (
            norm == "lib/apk/db/installed"
            or norm.startswith("usr/lib/libclamav")
            or norm.startswith("usr/bin/clam")
            or norm in {"usr/bin/freshclam", "usr/bin/sigtool"}
        )


def _is_inventory_path(norm: str) -> bool:
    return norm in _TrackPaths() and norm != "lib/apk/db/installed"


def validate_recipe(root: Path = ROOT) -> tuple[dict, str]:
    """Strictly validate manifest.json, Dockerfile and the Alpine signing key."""
    root = Path(root).resolve()
    recipe_dir = root / RECIPE_REL
    manifest_path = recipe_dir / "manifest.json"
    dockerfile_path = recipe_dir / "Dockerfile"
    pubkey_path = recipe_dir / "alpine-6165ee59.rsa.pub"
    for p in (manifest_path, dockerfile_path, pubkey_path):
        _require(p.is_file() and not p.is_symlink(), f"Required recipe file missing or symlink: {p}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    _require(manifest.get("authority") == EXPECTED_AUTHORITY, "Unexpected manifest authority")
    parent = manifest.get("parent", {})
    parent_digest = parent.get("platform_manifest_digest", "")
    _require(parent.get("repository") == PARENT_REPOSITORY, "Unexpected parent repository")
    for key in ("platform_manifest_digest", "config_digest", "layer_digest", "index_digest"):
        _require(SHA.fullmatch(parent.get(key, "")) is not None, f"Malformed parent {key}")
    _require(parent.get("platform") == {"os": "linux", "architecture": "amd64"}, "Unexpected parent platform")
    stale = parent.get("base_installed_stale")
    _require(isinstance(stale, dict) and stale, "parent.base_installed_stale must be a non-empty object")

    key_meta = manifest.get("alpine_signing_key", {})
    _require(key_meta.get("filename") == "alpine-6165ee59.rsa.pub", "Unexpected alpine_signing_key filename")
    _require(_sha256_file(pubkey_path) == key_meta.get("sha256"), "Alpine signing key SHA-256 mismatch")

    packages = manifest.get("packages")
    _require(
        isinstance(packages, list) and len(packages) == EXPECTED_PACKAGE_COUNT,
        f"manifest must list exactly {EXPECTED_PACKAGE_COUNT} packages",
    )
    names = [p.get("name") for p in packages]
    _require(len(set(names)) == len(names), "Duplicate package names in manifest")
    apk_args: list[str] = []
    for pkg in packages:
        filename = pkg.get("filename", "")
        _require(
            isinstance(filename, str)
            and filename.endswith(".apk")
            and "/" not in filename
            and "\\" not in filename
            and filename not in {".", ".."},
            f"Unsafe or invalid package filename in manifest: {filename!r}",
        )
        _require(filename == f"{pkg.get('name')}-{pkg.get('version')}.apk", f"Filename does not match name/version: {filename}")
        _require(re.fullmatch(r"[0-9a-f]{64}", str(pkg.get("sha256", ""))) is not None, f"Malformed sha256 for {filename}")
        _require(
            isinstance(pkg.get("size"), int) and 0 < pkg["size"] <= MAX_APK,
            f"APK size missing or above {MAX_APK} cap: {filename}",
        )
        _require(
            isinstance(pkg.get("url"), str) and APK_URL.fullmatch(pkg["url"]) is not None and pkg["url"].endswith("/" + filename),
            f"Unexpected APK URL for {filename}",
        )
        _require(isinstance(pkg.get("allowed_control_scripts"), list), f"allowed_control_scripts missing for {filename}")
        apk_args.append(f"/tmp/sebaverse-apks/{filename}")
    for name in stale:
        _require(name in names, f"Stale base package {name} must be replaced by a manifest package")
    expected_run_line = (
        "RUN --mount=type=bind,source=apks,target=/tmp/sebaverse-apks,readonly "
        + json.dumps(["/sbin/apk", "add", "--no-network", "--no-scripts", "--no-cache", "--upgrade", *apk_args])
    )

    dockerfile_text = dockerfile_path.read_text(encoding="utf-8")
    _require(
        not re.search(r"(?im)^\s*#\s*(syntax|escape)\s*=", dockerfile_text),
        "Dockerfile parser directives (# syntax= / # escape=) are forbidden",
    )
    lines = [
        line.strip()
        for line in dockerfile_text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    expected_lines = [
        f"FROM docker.io/library/alpine@{parent_digest}",
        expected_run_line,
        f"USER {USER_SPEC}",
    ]
    _require(lines == expected_lines, f"Dockerfile lines do not match exact reviewed scanner recipe: {lines}")
    return manifest, _sha256_file(dockerfile_path)


def fetch_and_verify(root: Path = ROOT, out_dir: Path = DEFAULT_OUT) -> dict:
    """Download pinned Alpine APKs over HTTPS, verify them, and write apk-verification.json."""
    root = Path(root).resolve()
    out_dir = Path(out_dir)
    manifest, dockerfile_sha256 = validate_recipe(root)
    apks_dir = out_dir / "apks"
    apks_dir.mkdir(parents=True, exist_ok=True)
    pubkey_path = root / RECIPE_REL / manifest["alpine_signing_key"]["filename"]
    signature_member = manifest["alpine_signing_key"]["signature_member"]

    verified: list[dict] = []
    for spec in manifest["packages"]:
        apk_bytes = _https_get(spec["url"], max_bytes=MAX_APK, timeout=60)
        result = verify_apk_bytes(apk_bytes, spec, pubkey_path, signature_member)
        (apks_dir / spec["filename"]).write_bytes(apk_bytes)
        verified.append(result)

    report = {
        "schema_version": 1,
        "authority": manifest["authority"],
        "founder_source": manifest["founder_source"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dockerfile_sha256": dockerfile_sha256,
        "alpine_signing_key_sha256": manifest["alpine_signing_key"]["sha256"],
        "control_scripts_note": "Control scripts are verified present in each APK but never executed (--no-scripts).",
        "packages": verified,
    }
    (out_dir / "apk-verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _fetch_parent(parent: dict, out_dir: Path | None = None) -> tuple[dict, dict, bytes]:
    """Fetch immutable Alpine parent manifest, config and layer by digest; verify against the recipe manifest."""
    parent_digest = parent["platform_manifest_digest"]
    accept = "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"
    token_doc = json.loads(
        _https_get(
            "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/alpine:pull",
            max_bytes=MAX_JSON,
            timeout=30,
        )
    )
    headers = {"Accept": accept, "Authorization": f"Bearer {token_doc['token']}"}
    base = "https://registry-1.docker.io/v2/library/alpine/"

    manifest_bytes = _https_get(base + "manifests/" + parent_digest, max_bytes=MAX_JSON, timeout=30, headers=headers)
    _require("sha256:" + _sha256_bytes(manifest_bytes) == parent_digest, "Parent manifest digest mismatch")
    parent_manifest = json.loads(manifest_bytes)

    config_digest = parent_manifest["config"]["digest"]
    _require(config_digest == parent["config_digest"], "Parent config digest differs from recipe manifest")
    config_bytes = _https_get(base + "blobs/" + config_digest, max_bytes=MAX_JSON, timeout=30, headers=headers)
    _require("sha256:" + _sha256_bytes(config_bytes) == config_digest, "Parent config digest mismatch")
    parent_config = json.loads(config_bytes)
    _require(
        parent_config.get("os") == "linux" and parent_config.get("architecture") == "amd64",
        "Parent platform mismatch",
    )
    _require(not parent_config.get("config", {}).get("OnBuild"), "Parent ONBUILD is forbidden")

    layers = parent_manifest.get("layers")
    _require(isinstance(layers, list) and len(layers) == 1, "Parent must have exactly one layer")
    layer_digest = layers[0]["digest"]
    _require(layer_digest == parent["layer_digest"], "Parent layer digest differs from recipe manifest")
    layer_bytes = _https_get(base + "blobs/" + layer_digest, max_bytes=MAX_PARENT_LAYER, timeout=60, headers=headers)
    _require("sha256:" + _sha256_bytes(layer_bytes) == layer_digest, "Parent layer digest mismatch")
    _require(
        parent_config.get("rootfs", {}).get("diff_ids") and len(parent_config["rootfs"]["diff_ids"]) == 1,
        "Parent config must have exactly one diff_id",
    )

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "parent-manifest.json").write_bytes(manifest_bytes)
        (out_dir / "parent-config.json").write_bytes(config_bytes)
    return parent_manifest, parent_config, layer_bytes


def _resolve(path: str, fs: dict[str, dict], follow_last: bool = False) -> str:
    """Resolve symlinked ancestors (and optionally the final component) against ``fs``; reject root escapes."""
    pending = [p for p in path.split("/") if p]
    done: list[str] = []
    hops = 0
    while pending:
        part = pending.pop(0)
        cur = "/".join(done + [part])
        entry = fs.get(cur)
        is_last = not pending
        if entry is not None and entry.get("type") == "symlink" and (follow_last or not is_last):
            hops += 1
            _require(hops <= 16, f"Too many symlink hops resolving {path}")
            target = entry.get("linkname", "")
            if target.startswith("/"):
                joined = posixpath.normpath(target)
            else:
                joined = posixpath.normpath(posixpath.join("/".join(done), target))
            _require(not joined.startswith(".."), f"Symlink escapes filesystem root: {cur} -> {target}")
            pending = [p for p in joined.split("/") if p not in ("", ".")] + pending
            done = []
            continue
        done.append(part)
    return "/".join(done)


def _setid_paths(fs: dict[str, dict]) -> set[str]:
    return {k for k, v in fs.items() if v.get("mode", 0) & 0o6000}


def _installed_pairs(fs: dict[str, dict], label: str) -> list[tuple[str, str]]:
    entry = fs.get("lib/apk/db/installed")
    _require(
        entry is not None and entry.get("type") == "file" and entry.get("content") is not None,
        f"{label} filesystem missing lib/apk/db/installed",
    )
    return _parse_apk_installed(entry["content"].decode("utf-8"))


def _stale_owned_paths(installed_text: str, stale_names: set[str]) -> tuple[set[str], set[str]]:
    """Files and directories that /lib/apk/db/installed (F:/R: lines) assigns to the stale packages."""
    files: set[str] = set()
    dirs: set[str] = set()
    pkg: str | None = None
    cur_dir = ""
    for line in installed_text.splitlines() + [""]:
        if not line.strip():
            pkg, cur_dir = None, ""
        elif line.startswith("P:"):
            pkg = line[2:].strip()
        elif line.startswith("F:"):
            cur_dir = line[2:].strip().strip("/")
            if pkg in stale_names and cur_dir:
                dirs.add(cur_dir)
        elif line.startswith("R:") and pkg in stale_names:
            name = line[2:].strip()
            files.add(f"{cur_dir}/{name}" if cur_dir else name)
    return files, dirs


def _whiteout_allowed(target: str, parent_fs: dict[str, dict], owned_files: set[str], owned_dirs: set[str]) -> bool:
    if target in owned_files:
        return True
    if target in owned_dirs:
        prefix = target + "/"
        below = [k for k in parent_fs if k.startswith(prefix)]
        return all(k in owned_files or k in owned_dirs for k in below)
    return False


def scan_embedded_components(files: dict[str, bytes]) -> list[dict]:
    """Sorted unique Rust crate name/version pairs found in cargo registry path strings (heuristic)."""
    found: set[tuple[str, str]] = set()
    for data in files.values():
        for match in EMBEDDED_MARKER.finditer(data):
            found.add((match.group(1).decode("ascii"), match.group(2).decode("ascii")))
    return [{"name": n, "version": v} for n, v in sorted(found)]


def build_embedded_inventory(fs: dict[str, dict]) -> dict:
    """Hash ClamAV binaries/libs in the final filesystem and inventory embedded Rust crates (heuristic)."""
    hashed: dict[str, str] = {}
    symlinks: dict[str, str] = {}
    contents: dict[str, bytes] = {}
    for path in sorted(fs):
        entry = fs[path]
        if not _is_inventory_path(path):
            continue
        if entry.get("type") == "symlink":
            symlinks[path] = entry.get("linkname", "")
        elif entry.get("type") == "file":
            _require(entry.get("content") is not None, f"Content not captured for {path}")
            hashed[path] = _sha256_bytes(entry["content"])
            contents[path] = entry["content"]
    for required in ("usr/bin/clamscan", "usr/bin/freshclam"):
        _require(required in hashed, f"Final filesystem missing regular file: {required}")
    _require(any(p.startswith("usr/lib/libclamav.so") for p in hashed), "Final filesystem missing usr/lib/libclamav.so* regular file")
    scan_paths = sorted(
        p for p in hashed if p.startswith("usr/lib/libclamav.so") or p in {"usr/bin/clamscan", "usr/bin/freshclam"}
    )
    components = scan_embedded_components({p: contents[p] for p in scan_paths})
    return {
        "schema_version": 1,
        "heuristic": True,
        "note": EMBEDDED_NOTE,
        "components": components,
        "inventory_inconclusive": not components,
        "scanned_files": [
            {"path": p, "sha256": hashed[p], "size": len(contents[p])} for p in scan_paths
        ],
        "file_sha256": hashed,
        "symlinks": symlinks,
    }


def inspect_oci_archive(
    archive_path: Path,
    parent_manifest: dict,
    parent_config: dict,
    parent_layer_bytes: bytes,
    manifest: dict,
    expected_apk_paths: set[str],
) -> dict:
    """Statically inspect the scanner OCI archive without executing any container."""
    archive_path = Path(archive_path)
    _require(archive_path.is_file() and archive_path.stat().st_size <= MAX_ARCHIVE, "OCI archive missing or oversized")
    archive_hash = _sha256_file(archive_path)
    parent_info = manifest["parent"]

    seen: set[str] = set()
    sizes: dict[str, int] = {}
    total = 0
    with tarfile.open(archive_path, "r|*") as archive:
        for member in archive:
            name = member.name
            _require(name not in seen and len(seen) < 2000, "OCI archive duplicate or excessive members")
            seen.add(name)
            _require(
                not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts,
                f"Unsafe OCI archive member path: {name}",
            )
            if member.isdir():
                _require(name.rstrip("/") in {"blobs", "blobs/sha256"}, f"Unexpected OCI directory: {name}")
                continue
            _require(member.isfile(), f"Non-regular OCI archive member forbidden: {name}")
            blob_match = re.fullmatch(r"blobs/sha256/([0-9a-f]{64})", name)
            _require(blob_match is not None or name in {"index.json", "oci-layout"}, f"Unexpected OCI member: {name}")
            total += member.size
            _require(0 <= member.size <= MAX_ARCHIVE and total <= MAX_ARCHIVE, "OCI expanded content exceeds bound")
            h = hashlib.sha256()
            source = archive.extractfile(member)
            _require(source is not None, f"Cannot read OCI member: {name}")
            for block in iter(lambda: source.read(1024 * 1024), b""):
                h.update(block)
            _require(blob_match is None or h.hexdigest() == blob_match[1], f"OCI blob digest mismatch: {name}")
            sizes[name] = member.size

    def read_member_bytes(member_name: str, limit: int = MAX_ARCHIVE) -> bytes:
        with tarfile.open(archive_path, "r:*") as tf:
            info = tf.getmember(member_name)
            _require(info.isfile() and info.size <= limit, f"OCI member invalid or oversized: {member_name}")
            src = tf.extractfile(info)
            _require(src is not None, f"Cannot extract OCI member: {member_name}")
            return src.read()

    _require(json.loads(read_member_bytes("oci-layout", MAX_JSON)) == {"imageLayoutVersion": "1.0.0"}, "Unsupported OCI layout")
    index_bytes = read_member_bytes("index.json", MAX_JSON)
    index = json.loads(index_bytes)
    _require(
        index.get("schemaVersion") == 2 and isinstance(index.get("manifests"), list) and len(index["manifests"]) == 1,
        "Exactly one OCI manifest required in index.json",
    )
    descriptor = index["manifests"][0]
    _require(descriptor.get("platform") == {"os": "linux", "architecture": "amd64"}, "OCI descriptor platform mismatch")

    def read_json_descriptor(desc: dict) -> dict:
        match = SHA.fullmatch(desc.get("digest", ""))
        _require(match is not None, f"Malformed OCI descriptor digest: {desc.get('digest')}")
        blob_name = "blobs/sha256/" + match[1]
        _require(sizes.get(blob_name) == desc.get("size"), f"OCI descriptor size mismatch: {blob_name}")
        raw = read_member_bytes(blob_name, MAX_JSON)
        _require("sha256:" + _sha256_bytes(raw) == desc["digest"], f"OCI descriptor digest changed: {blob_name}")
        return json.loads(raw)

    oci_manifest = read_json_descriptor(descriptor)
    _require(oci_manifest.get("schemaVersion") == 2 and isinstance(oci_manifest.get("layers"), list), "Malformed OCI image manifest")
    oci_config = read_json_descriptor(oci_manifest["config"])
    _require(
        oci_config.get("os") == "linux" and oci_config.get("architecture") == "amd64",
        "OCI config platform mismatch",
    )
    cfg = oci_config.get("config", {})
    _require(cfg.get("User") == USER_SPEC, f"OCI config User must be {USER_SPEC}, got {cfg.get('User')!r}")
    _require(not cfg.get("OnBuild"), "OCI config OnBuild must be empty/absent")

    parent_layers = parent_manifest.get("layers")
    layers = oci_manifest["layers"]
    _require(
        isinstance(parent_layers, list)
        and len(parent_layers) == 1
        and parent_layers[0].get("digest") == parent_info["layer_digest"]
        and parent_manifest.get("config", {}).get("digest") == parent_info["config_digest"],
        "Parent manifest does not match recipe manifest config/layer digests",
    )
    _require("sha256:" + _sha256_bytes(parent_layer_bytes) == parent_info["layer_digest"], "Parent layer bytes do not match layer_digest")
    _require(len(layers) == 2, f"Expected 2 layers (parent + apk RUN), got {len(layers)}")
    _require(
        (layers[0].get("digest"), layers[0].get("size")) == (parent_layers[0].get("digest"), parent_layers[0].get("size")),
        "Parent layer prefix mismatch",
    )
    for layer in layers:
        match = SHA.fullmatch(layer.get("digest", ""))
        _require(match is not None and sizes.get("blobs/sha256/" + match[1]) == layer.get("size"), "OCI layer descriptor mismatch")

    parent_cfg = parent_config.get("config", {})
    for key in INHERITED_CONFIG_KEYS:
        _require(cfg.get(key) == parent_cfg.get(key), f"Inherited config mismatch for key: {key}")

    diff_ids = oci_config.get("rootfs", {}).get("diff_ids", [])
    parent_diff_ids = parent_config.get("rootfs", {}).get("diff_ids", [])
    _require(len(diff_ids) == 2 and diff_ids[:1] == parent_diff_ids, "OCI rootfs diff_ids lineage mismatch")

    # Independent parent state from the digest-verified fetched parent layer.
    track = _TrackPaths()
    parent_fs: dict[str, dict] = {}
    _apply_layer_to_fs(parent_layer_bytes, parent_fs, track)
    parent_pairs = _installed_pairs(parent_fs, "Parent")
    parent_setid = _setid_paths(parent_fs)

    fs: dict[str, dict] = {}
    apk_layer_records: list[tuple[str, tarfile.TarInfo, bytes | None]] = []
    with tarfile.open(archive_path, "r:*") as tf:
        blob_members = {m.name: m for m in tf.getmembers() if m.isfile()}
        for idx, layer in enumerate(layers):
            blob_name = "blobs/sha256/" + layer["digest"].split(":", 1)[1]
            src = tf.extractfile(blob_members[blob_name])
            _require(src is not None, f"Cannot extract layer blob: {blob_name}")
            records = _apply_layer_to_fs(src.read(), fs, track)
            if idx == 1:
                apk_layer_records = records

    # --- APK layer validation ---
    expected_norm: set[str] = set()
    for p in expected_apk_paths:
        norm = _normalize_layer_path(p)
        expected_norm.add(norm)
        expected_norm.add(_resolve(norm, parent_fs))
    allowed_layer_files = expected_norm | APK_DB_ALLOWED_PATHS

    leftover_apks = sorted({norm for norm, _, _ in apk_layer_records if norm.endswith(".apk")})
    apk_log_verified = False
    whiteouts: list[str] = []
    stale_files, stale_dirs = _stale_owned_paths(
        parent_fs["lib/apk/db/installed"]["content"].decode("utf-8"), set(parent_info["base_installed_stale"])
    )
    non_root_dirs: dict[str, str] = {}
    for norm, member, _ in apk_layer_records:
        base = norm.rsplit("/", 1)[-1]
        if base == ".wh..wh..opq":
            raise ValueError(f"Opaque whiteout forbidden in APK layer: {norm}")
        if base.startswith(".wh."):
            target = norm.rsplit("/", 1)[0] + "/" + base[4:] if "/" in norm else base[4:]
            _require(target in parent_fs, f"Whiteout of path absent from parent: {target}")
            _require(
                _whiteout_allowed(target, parent_fs, stale_files, stale_dirs),
                f"Whiteout not covered by a replaced stale package: {target}",
            )
            whiteouts.append(target)
            continue
        _require(
            member.isfile() or member.isdir() or member.issym() or member.islnk(),
            f"Special file forbidden in APK layer: {norm}",
        )
        ancestors = ["/".join(norm.split("/")[:i]) for i in range(1, len(norm.split("/")))]
        for anc in ancestors:
            for label, tree in (("parent", parent_fs), ("final", fs)):
                _require(
                    tree.get(anc, {}).get("type") != "symlink",
                    f"APK layer member {norm} traverses symlinked directory {anc} ({label})",
                )
        if member.issym():
            target = member.linkname
            if not target.startswith("/"):
                joined = posixpath.normpath(posixpath.join(posixpath.dirname(norm), target))
                _require(not joined.startswith(".."), f"Symlink escapes filesystem root: {norm} -> {target}")
        if member.islnk():
            link_target = _normalize_layer_path(member.linkname)
            _require(link_target in fs, f"Hardlink target missing: {norm} -> {member.linkname}")
        if member.isdir():
            _require(
                member.uid <= MAX_DIR_ID and member.gid <= MAX_DIR_ID,
                f"APK layer directory {norm} owned by non-system id {member.uid}:{member.gid}",
            )
            if (member.uid, member.gid) != (0, 0):
                non_root_dirs[norm] = f"{member.uid}:{member.gid}"
        else:
            _require(
                member.uid == 0 and member.gid == 0,
                f"APK layer member {norm} uid/gid must be 0:0, got {member.uid}:{member.gid}",
            )
            if not member.issym():
                _require((member.mode & 0o002) == 0, f"World-writable member in APK layer: {norm} ({oct(member.mode)})")
        if member.mode & 0o6000:
            _require(
                norm in parent_setid,
                f"Setuid/setgid bit added by APK layer: {norm} ({oct(member.mode)})",
            )
        if norm == APK_LOG_PATH:
            _require(member.isfile(), f"Invalid {APK_LOG_PATH} in APK layer: must be a regular file")
            _require(
                0 <= member.size <= MAX_APK_LOG_BYTES,
                f"Invalid {APK_LOG_PATH} in APK layer: size {member.size} exceeds {MAX_APK_LOG_BYTES}",
            )
            _require(
                (member.mode & 0o777) in ALLOWED_APK_LOG_MODES,
                f"Invalid {APK_LOG_PATH} in APK layer: mode {oct(member.mode & 0o777)} not in allowed modes",
            )
            apk_log_verified = True
    unexpected_members = sorted(
        {
            norm
            for norm, member, _ in apk_layer_records
            if not member.isdir()
            and not norm.rsplit("/", 1)[-1].startswith(".wh.")
            and norm not in allowed_layer_files
            and norm != APK_LOG_PATH
        }
    )
    if leftover_apks or unexpected_members:
        parts: list[str] = []
        if leftover_apks:
            parts.append(f"leftover .apk files: {leftover_apks}")
        if unexpected_members:
            parts.append(f"unexpected non-directory members: {unexpected_members}")
        raise ValueError("APK layer validation failed (" + "; ".join(parts) + ")")

    _require(_setid_paths(fs) <= parent_setid, f"Final setuid/setgid set exceeds parent: {sorted(_setid_paths(fs) - parent_setid)}")

    # --- merged installed DB ---
    installed_pairs = _installed_pairs(fs, "Merged")
    installed_names = [n for n, _ in installed_pairs]
    _require(len(installed_names) == len(set(installed_names)), "Duplicate package names in merged installed DB")
    target_map = {pkg["name"]: pkg["version"] for pkg in manifest["packages"]}
    for name, stale_version in parent_info["base_installed_stale"].items():
        _require(
            (name, stale_version) in set(parent_pairs),
            f"Parent installed DB does not carry expected stale {name}={stale_version}",
        )
        _require(
            (name, stale_version) not in set(installed_pairs),
            f"Stale package still present in installed DB: {name}={stale_version}",
        )
    for name, version in target_map.items():
        matching = [v for n, v in installed_pairs if n == name]
        _require(matching == [version], f"Target package {name} mismatch in installed DB: {matching} != [{version}]")
    parent_other = {(n, v) for n, v in parent_pairs if n not in target_map}
    final_other = {(n, v) for n, v in installed_pairs if n not in target_map}
    _require(
        final_other == parent_other,
        "Non-manifest packages changed: "
        f"unexpected extra={sorted(final_other - parent_other)} altered/removed={sorted(parent_other - final_other)}",
    )
    _require(any(n == "musl" for n, _ in final_other), "Merged installed DB must preserve parent musl")
    expected_total = len(parent_other) + len(target_map)
    _require(len(installed_pairs) == expected_total, "Unexpected package count in merged installed DB")

    # --- merged permissions, busybox ---
    busybox_path = _resolve("bin/busybox", parent_fs)
    entry = fs.get(busybox_path)
    _require(entry is not None and entry.get("type") == "file", f"Merged filesystem missing regular file: {busybox_path}")
    _require(entry["uid"] == 0 and entry["gid"] == 0, f"Merged {busybox_path} uid/gid must be 0:0")
    _require((entry["mode"] & 0o777) == 0o755, f"Merged {busybox_path} mode must be 0755, got {oct(entry['mode'] & 0o777)}")
    for lib_path in ("usr/lib/libcrypto.so.3", "usr/lib/libssl.so.3"):
        real = _resolve(lib_path, parent_fs, follow_last=True)
        lib = fs.get(real)
        _require(lib is not None, f"Merged filesystem missing library: {lib_path}")
        _require(lib["uid"] == 0 and lib["gid"] == 0, f"Merged {lib_path} uid/gid must be 0:0")

    verified_symlinks: dict[str, str] = {}
    sh_path = _resolve("bin/sh", parent_fs)
    sh = fs.get(sh_path)
    _require(sh is not None and sh.get("type") == "symlink", f"Missing required busybox symlink: {sh_path}")
    _require(
        _resolve(sh_path, fs, follow_last=True) == _resolve(busybox_path, fs, follow_last=True),
        f"Busybox symlink {sh_path} has unexpected target: {sh.get('linkname')!r}",
    )
    verified_symlinks[sh_path] = sh.get("linkname", "")

    inventory = build_embedded_inventory(fs)
    _require(_sha256_file(archive_path) == archive_hash, "OCI archive changed during inspection")

    return {
        "index_digest": "sha256:" + _sha256_bytes(index_bytes),
        "platform_manifest_digest": descriptor["digest"],
        "config_digest": oci_manifest["config"]["digest"],
        "archive_sha256": archive_hash,
        "platform": {"os": "linux", "architecture": "amd64"},
        "user": USER_SPEC,
        "layer_count": len(layers),
        "parent_layer_prefix_verified": True,
        "inherited_config_verified": True,
        "apk_layer_verified": True,
        "apk_log_verified": apk_log_verified,
        "apk_layer_non_dir_count": sum(1 for _, m, _ in apk_layer_records if not m.isdir()),
        "apk_layer_whiteouts": sorted(whiteouts),
        "apk_layer_non_root_directories": non_root_dirs,
        "installed_target_packages": target_map,
        "stale_replaced": dict(parent_info["base_installed_stale"]),
        "parent_unchanged_packages": sorted(f"{n}={v}" for n, v in parent_other),
        "total_packages": len(installed_pairs),
        "non_target_packages": len(final_other),
        "merged_permissions_verified": True,
        "verified_symlinks": verified_symlinks,
        "embedded_components": inventory,
    }


def build_and_inspect(root: Path = ROOT, out_dir: Path = DEFAULT_OUT) -> dict:
    """Build the OCI archive offline with --network none and statically inspect it. Never runs the image."""
    root = Path(root).resolve()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest, dockerfile_sha256 = validate_recipe(root)

    verification_path = out_dir / "apk-verification.json"
    _require(verification_path.is_file(), f"Missing apk-verification.json at {verification_path}; run fetch-verify first")
    verification = json.loads(verification_path.read_text(encoding="utf-8"))
    verified_by_name = {pkg["name"]: pkg for pkg in verification.get("packages", [])}

    apks_dir = out_dir / "apks"
    expected_apk_paths: set[str] = set()
    verified_apk_hashes: dict[str, str] = {}
    for spec in manifest["packages"]:
        apk_path = apks_dir / spec["filename"]
        _require(apk_path.is_file() and not apk_path.is_symlink(), f"Missing local verified APK: {apk_path}")
        _require(apk_path.stat().st_size == spec["size"], f"Local APK size mismatch: {apk_path}")
        actual_sha = _sha256_file(apk_path)
        _require(actual_sha == spec["sha256"], f"Local APK SHA-256 mismatch: {apk_path}")
        vrec = verified_by_name.get(spec["name"])
        _require(
            vrec is not None
            and vrec.get("signature_verified") is True
            and vrec.get("sha256") == spec["sha256"]
            and vrec.get("version") == spec["version"],
            f"apk-verification.json record invalid for {spec['name']}",
        )
        expected_apk_paths.update(vrec.get("data_entries", []))
        verified_apk_hashes[spec["filename"]] = actual_sha

    parent_digest = manifest["parent"]["platform_manifest_digest"]
    parent_manifest, parent_config, parent_layer = _fetch_parent(manifest["parent"], out_dir)

    context_dir = out_dir / "context"
    if context_dir.exists():
        shutil.rmtree(context_dir)
    (context_dir / "apks").mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / RECIPE_REL / "Dockerfile", context_dir / "Dockerfile")
    for spec in manifest["packages"]:
        shutil.copy2(apks_dir / spec["filename"], context_dir / "apks" / spec["filename"])

    oci_tar = out_dir / OCI_NAME
    oci_tar.unlink(missing_ok=True)
    command = [
        "docker",
        "buildx",
        "build",
        "--platform",
        "linux/amd64",
        "--network",
        "none",
        "--provenance=false",
        "--sbom=false",
        "--output",
        f"type=oci,dest={oci_tar}",
        "--file",
        str(context_dir / "Dockerfile"),
        str(context_dir),
    ]
    buildx_version = subprocess.run(
        ["docker", "buildx", "version"], cwd=root, capture_output=True, text=True, timeout=30, check=True
    ).stdout.strip()
    subprocess.run(command, cwd=root, check=True, timeout=420)

    inspection = inspect_oci_archive(oci_tar, parent_manifest, parent_config, parent_layer, manifest, expected_apk_paths)
    inventory = inspection.pop("embedded_components")
    inventory["oci_archive_sha256"] = inspection["archive_sha256"]
    (out_dir / "embedded-components.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    (out_dir / "inspection.json").write_text(json.dumps(inspection, indent=2) + "\n", encoding="utf-8")

    receipt = {
        "schema_version": 1,
        "authority": manifest["authority"],
        "founder_source": manifest["founder_source"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dockerfile_sha256": dockerfile_sha256,
        "parent_platform_manifest_digest": parent_digest,
        "parent_config_digest": parent_manifest["config"]["digest"],
        "parent_layer_digest": manifest["parent"]["layer_digest"],
        "apk_hashes": verified_apk_hashes,
        "buildx_version": buildx_version,
        "command": command,
        "oci_archive": str(oci_tar),
        "oci_archive_sha256": inspection["archive_sha256"],
        "platform_manifest_digest": inspection["platform_manifest_digest"],
        "config_digest": inspection["config_digest"],
        "inspection_path": str(out_dir / "inspection.json"),
        "embedded_components_path": str(out_dir / "embedded-components.json"),
        "image_executed": False,
        "imported_helper_sha256": _sha256_file(Path(__file__).resolve().parent / "postgres_option_c.py"),
    }
    (out_dir / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def _load_json_object(path: Path, label: str) -> dict:
    path = Path(path)
    _require(path.is_file() and not path.is_symlink(), f"Missing or invalid {label}: {path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"{label} is not valid JSON: {exc}") from exc
    _require(isinstance(doc, dict), f"{label} must be a JSON object")
    return doc


def match_id_groups(matches: list) -> list[set[str]]:
    """One id set per Grype match (vulnerability id plus related ids), as summarize_scan counts KEV hits."""
    groups = []
    for match in matches:
        _require(isinstance(match, dict) and isinstance(match.get("vulnerability"), dict), "Malformed Grype match entry")
        vuln_id = str(match["vulnerability"].get("id", ""))
        related = match.get("relatedVulnerabilities", [])
        # Fail closed: a dropped related CVE would silently lose a KEV match in the gate.
        _require(isinstance(related, list), "Malformed Grype relatedVulnerabilities")
        for r in related:
            _require(isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"] != "",
                     "Malformed Grype related vulnerability entry")
        ids = {r["id"] for r in related}
        groups.append(({vuln_id} if vuln_id else set()) | ids)
    return groups


def summarize_scan(
    sbom_path: Path,
    cves_path: Path,
    out_path: Path,
    kev_bytes: bytes | None = None,
    kev_fetched_at: str | None = None,
    now: datetime | None = None,
    inspection_path: Path | None = None,
    manifest: dict | None = None,
    embedded_path: Path | None = None,
    kev_pin=None,
) -> dict:
    """Summarize Syft SBOM + Grype results. Fails closed on missing/malformed inputs; never claims qualification.

    `kev_pin` (path, mapping or KevPin) is required; without it the summary refuses (kev_pin_missing)."""
    sbom_path, cves_path, out_path = Path(sbom_path), Path(cves_path), Path(out_path)
    sbom_doc = _load_json_object(sbom_path, "SBOM")
    cves_doc = _load_json_object(cves_path, "Grype report")
    artifacts = sbom_doc.get("artifacts")
    matches = cves_doc.get("matches")
    _require(isinstance(artifacts, list) and artifacts, "SBOM artifacts must be a non-empty list")
    _require(isinstance(matches, list), "Grype report matches must be a list")
    _require(
        isinstance(cves_doc.get("descriptor"), dict) and cves_doc["descriptor"].get("name") == "grype",
        "Grype report descriptor missing or not grype",
    )
    inspection = _load_json_object(inspection_path, "inspection.json") if inspection_path is not None else None
    ignored = cves_doc.get("ignoredMatches")
    ignored_count = len(ignored) if isinstance(ignored, list) else (0 if ignored in (None, []) else 1)
    embedded_inconclusive = None
    if embedded_path is not None and Path(embedded_path).is_file():
        embedded_inconclusive = _load_json_object(embedded_path, "embedded-components.json").get("inventory_inconclusive")
    kev_raw, kev_prov, active_kev, pin = resolve_kev(kev_bytes, kev_fetched_at, now, kev_pin=kev_pin)

    by_severity = {s: 0 for s in SEVERITIES}
    kev_matches = 0
    remaining_actionable: list[dict] = []
    for match in matches:
        _require(isinstance(match, dict) and isinstance(match.get("vulnerability"), dict), "Malformed Grype match entry")
        vuln = match["vulnerability"]
        artifact = match.get("artifact", {}) if isinstance(match.get("artifact"), dict) else {}
        vuln_id = str(vuln.get("id", ""))
        raw_sev = str(vuln.get("severity", "unknown")).lower()
        severity = raw_sev if raw_sev in by_severity else "unknown"
        by_severity[severity] += 1
        related = match.get("relatedVulnerabilities", [])
        related_ids = {str(r["id"]) for r in related if isinstance(r, dict) and r.get("id")} if isinstance(related, list) else set()
        all_ids = ({vuln_id} if vuln_id else set()) | related_ids
        is_kev = any(cid in active_kev for cid in all_ids)
        kev_matches += 1 if is_kev else 0
        if severity in {"critical", "high", "unknown"} or is_kev:
            fix = vuln.get("fix", {}) if isinstance(vuln.get("fix"), dict) else {}
            remaining_actionable.append(
                {
                    "id": vuln_id,
                    "severity": severity,
                    "package": str(artifact.get("name", "")),
                    "version": str(artifact.get("version", "")),
                    "fix_state": str(fix.get("state", "unknown")),
                    "fix_versions": list(fix.get("versions", [])) if isinstance(fix.get("versions"), list) else [],
                    "kev": is_kev,
                }
            )

    if manifest is None:
        manifest = _load_json_object(ROOT / RECIPE_REL / "manifest.json", "recipe manifest")
    sbom_names = {str(a.get("name")) for a in artifacts if isinstance(a, dict)}
    missing_packages = sorted(p["name"] for p in manifest["packages"] if p["name"] not in sbom_names)

    pipeline_problems: list[str] = []
    if inspection is None:
        pipeline_problems.append("inspection.json not supplied")
    elif not (inspection.get("apk_layer_verified") is True and inspection.get("merged_permissions_verified") is True):
        pipeline_problems.append("inspection.json does not record a passed static inspection")
    if missing_packages:
        pipeline_problems.append(f"SBOM missing manifest packages: {missing_packages}")
    pipeline_verdict = "VERIFIED_PASS" if not pipeline_problems else "PIPELINE_NOT_VERIFIED"

    reasons = [
        label
        for label, hit in (
            ("CRITICAL", by_severity["critical"]),
            ("HIGH", by_severity["high"]),
            ("UNKNOWN", by_severity["unknown"]),
            ("KEV", kev_matches),
        )
        if hit
    ]
    if ignored_count:
        clearance = "NOT_CLEARED_BLOCKED_IGNORED_MATCHES"
    elif pipeline_verdict != "VERIFIED_PASS":
        clearance = "NOT_CLEARED_PIPELINE_NOT_VERIFIED"
    elif reasons:
        clearance = "NOT_CLEARED_BLOCKED_" + "_".join(reasons)
    else:
        clearance = "CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV"

    summary = {
        "schema_version": 1,
        "authority": EXPECTED_AUTHORITY,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "sbom_path": str(sbom_path),
        "cves_path": str(cves_path),
        "sbom_artifact_count": len(artifacts),
        "total_matches": len(matches),
        "by_severity": by_severity,
        "kev_matches": kev_matches,
        "kev_provenance": kev_prov.to_record(),
        "kev_pin_sha256": pin.pin_sha256,
        "pipeline_verdict": pipeline_verdict,
        "pipeline_problems": pipeline_problems,
        "security_clearance_verdict": clearance,
        "ignored_matches": ignored_count,
        "embedded_inventory_inconclusive": embedded_inconclusive,
        "scanner_qualified": False,
        "qualification_note": (
            "This summary is a point-in-time vulnerability-match result for a synthetic CI build only. "
            "It does not qualify, approve or clear the scanner; scanner behaviour was not executed or tested."
        ),
        "remaining_actionable": remaining_actionable,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    kp.save_kev_artifact(kev_raw, kev_prov, out_path.parent)
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AUTH-034 scanner candidate APK verifier, OCI builder/inspector, and scan summarizer.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch-verify", help="Download and verify pinned Alpine APKs.")
    p_fetch.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)

    p_build = sub.add_parser("build-inspect", help="Build offline OCI archive and statically inspect it.")
    p_build.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)

    p_scan = sub.add_parser("summarize-scan", help="Summarize Syft SBOM and Grype CVE scan results.")
    p_scan.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p_scan.add_argument("--sbom", type=Path, default=None)
    p_scan.add_argument("--cves", type=Path, default=None)
    p_scan.add_argument("--out", type=Path, default=None)
    p_scan.add_argument("--kev-pin", type=Path, default=None,
                        help="Reviewed sebaverse.kev-pin.v1 file. Required: without it the summary refuses (kev_pin_missing).")
    p_scan.add_argument("--kev-json", type=Path, default=None,
                        help="Committed KEV catalog bytes that hash to the pin. Required (kev_bytes_missing); never downloaded.")

    args = parser.parse_args(argv)
    if args.command == "fetch-verify":
        result = fetch_and_verify(ROOT, args.out_dir)
    elif args.command == "build-inspect":
        result = build_and_inspect(ROOT, args.out_dir)
    elif args.command == "summarize-scan":
        result = summarize_scan(
            args.sbom or (args.out_dir / "image-sbom.json"),
            args.cves or (args.out_dir / "image-cves.json"),
            args.out or (args.out_dir / "scan-summary.json"),
            inspection_path=args.out_dir / "inspection.json",
            embedded_path=args.out_dir / "embedded-components.json",
            kev_bytes=args.kev_json,
            kev_pin=args.kev_pin,
        )
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
