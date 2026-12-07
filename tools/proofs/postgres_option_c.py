"""AUTH-029 / U45 Option C: offline verified APK bootstrap builder, static OCI inspector, and scan summarizer."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit
import urllib.request
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kev_provenance as kp  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SHA = re.compile(r"sha256:([0-9a-f]{64})")
MAX_JSON = 4 * 1024 * 1024
MAX_APK = 10 * 1024 * 1024
MAX_ARCHIVE = 2 * 1024 * 1024 * 1024
KEV_URL = "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json"

INHERITED_CONFIG_KEYS = (
    "Entrypoint",
    "Cmd",
    "Env",
    "WorkingDir",
    "Volumes",
    "ExposedPorts",
    "StopSignal",
    "Healthcheck",
    "Shell",
    "OnBuild",
)
APK_DB_ALLOWED_PATHS = frozenset(
    {
        "lib/apk/db/installed",
        "lib/apk/db/scripts.tar",
        "lib/apk/db/scripts.tar.gz",
        "lib/apk/db/triggers",
        "lib/apk/db/lock",
        "etc/apk/world",
    }
)
APK_LOG_PATH = "var/log/apk.log"
MAX_APK_LOG_BYTES = 65536
ALLOWED_APK_LOG_MODES = frozenset({0o644, 0o640, 0o600})
STALE_PACKAGES = frozenset(
    {
        ("busybox", "1.37.0-r31"),
        ("busybox-binsh", "1.37.0-r31"),
        ("ssl_client", "1.37.0-r31"),
        ("libcrypto3", "3.5.9-r0"),
        ("libssl3", "3.5.9-r0"),
        ("libxml2", "2.13.9-r2"),
    }
)
BUSYBOX_SYMLINK_TARGETS = frozenset({"busybox", "/bin/busybox", "../bin/busybox", "../../bin/busybox"})
PREVIOUS_5_BLOCKING_CVES = ("CVE-2026-140044", "CVE-2026-120666")
AUTH_007_OPENSSL_CVES = (
    "CVE-2026-95692",
    "CVE-2026-107496",
    "CVE-2026-95691",
    "CVE-2026-88823",
)


class RegistryRedirect(urllib.request.HTTPRedirectHandler):
    """Enforce HTTPS-only redirects and strip bearer tokens across origins."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("HTTPS redirect required")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and urlsplit(req.full_url).netloc != urlsplit(newurl).netloc:
            redirected.remove_header("Authorization")
        return redirected


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _strip_dot_slash(name: str) -> str:
    while name.startswith("./"):
        name = name[2:]
    return name


def _normalize_layer_path(name: str) -> str:
    _require(".." not in PurePosixPath(name).parts, f"Unsafe path traversal: {name}")
    norm = _strip_dot_slash(name)
    while norm.startswith("/"):
        norm = norm[1:]
    norm = norm.rstrip("/")
    if norm == ".":
        return ""
    return norm


def _https_get(url: str, max_bytes: int, timeout: int = 30, headers: dict[str, str] | None = None) -> bytes:
    _require(urlsplit(url).scheme == "https", f"HTTPS URL required: {url}")
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.build_opener(RegistryRedirect()).open(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
    _require(len(data) <= max_bytes, f"Download exceeds {max_bytes} byte limit: {url}")
    return data


def validate_recipe(root: Path = ROOT) -> tuple[dict, str]:
    """Validate manifest.json, Dockerfile, Alpine signing key, and gosu stub."""
    root = Path(root).resolve()
    recipe_dir = root / "infra/local/postgres-option-c"
    manifest_path = recipe_dir / "manifest.json"
    dockerfile_path = recipe_dir / "Dockerfile"
    pubkey_path = recipe_dir / "alpine-6165ee59.rsa.pub"
    gosu_path = root / "infra/local/postgres/gosu-disabled.sh"

    for p in (manifest_path, dockerfile_path, pubkey_path, gosu_path):
        _require(p.is_file() and not p.is_symlink(), f"Required recipe file missing or symlink: {p}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    parent_digest = manifest.get("parent", {}).get("platform_manifest_digest", "")
    _require(SHA.fullmatch(parent_digest) is not None, "Malformed parent platform_manifest_digest")

    key_meta = manifest.get("alpine_signing_key", {})
    _require(key_meta.get("filename") == "alpine-6165ee59.rsa.pub", "Unexpected alpine_signing_key filename")
    _require(_sha256_file(pubkey_path) == key_meta.get("sha256"), "Alpine signing key SHA-256 mismatch")

    gosu_meta = manifest.get("gosu_stub", {})
    _require(gosu_meta.get("source_path") == "infra/local/postgres/gosu-disabled.sh", "Unexpected gosu_stub source_path")
    _require(_sha256_file(gosu_path) == gosu_meta.get("sha256"), "gosu-disabled.sh SHA-256 mismatch")

    packages = manifest.get("packages")
    _require(isinstance(packages, list) and len(packages) > 0, "manifest packages must be a non-empty list")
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
        apk_args.append(f"/tmp/sebaverse-apks/{filename}")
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
        f"FROM docker.io/library/postgres@{parent_digest}",
        expected_run_line,
        "COPY --chmod=0755 gosu-disabled.sh /usr/local/bin/gosu",
        "USER postgres",
    ]
    _require(lines == expected_lines, f"Dockerfile lines do not match exact reviewed Option C recipe: {lines}")

    return manifest, _sha256_file(dockerfile_path)


def _split_gzip_streams(data: bytes) -> list[tuple[bytes, bytes]]:
    streams: list[tuple[bytes, bytes]] = []
    offset = 0
    total = len(data)
    while offset < total:
        decomp = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            out = decomp.decompress(data[offset:]) + decomp.flush()
        except zlib.error as exc:
            raise ValueError(f"Invalid gzip stream at offset {offset}: {exc}") from exc
        _require(decomp.eof, f"Truncated gzip stream at offset {offset}")
        consumed = (total - offset) - len(decomp.unused_data)
        _require(consumed > 0, f"Empty gzip stream at offset {offset}")
        streams.append((data[offset : offset + consumed], out))
        offset += consumed
    return streams


def _parse_pkginfo(text: str) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        _require("=" in stripped, f"Malformed .PKGINFO line: {stripped}")
        key, value = stripped.split("=", 1)
        fields.setdefault(key.strip(), []).append(value.strip())
    return fields


def verify_apk_bytes(apk_bytes: bytes, spec: dict, pubkey_path: Path, signature_member: str) -> dict:
    """Verify APK size, SHA-256, 3-stream gzip layout, RSA-SHA1 signature, .PKGINFO, scripts, and data entries."""
    _require(len(apk_bytes) == spec["size"], f"APK size mismatch for {spec['name']}: {len(apk_bytes)} != {spec['size']}")
    actual_sha = _sha256_bytes(apk_bytes)
    _require(actual_sha == spec["sha256"], f"APK SHA-256 mismatch for {spec['name']}: {actual_sha} != {spec['sha256']}")

    streams = _split_gzip_streams(apk_bytes)
    _require(len(streams) == 3, f"Expected 3 gzip streams in APK {spec['name']}, got {len(streams)}")
    (_sig_raw, sig_tar_bytes), (ctrl_raw, ctrl_tar_bytes), (_data_raw, data_tar_bytes) = streams

    sig_bytes: bytes | None = None
    with tarfile.open(fileobj=io.BytesIO(sig_tar_bytes), mode="r:") as sig_tar:
        for member in sig_tar.getmembers():
            norm = _strip_dot_slash(member.name)
            if norm == signature_member:
                _require(member.isfile(), f"Signature member is not a regular file: {member.name}")
                extracted = sig_tar.extractfile(member)
                _require(extracted is not None, f"Could not extract signature member: {member.name}")
                sig_bytes = extracted.read()
                break
    _require(sig_bytes is not None, f"Signature member missing in {spec['name']}: {signature_member}")

    with tempfile.TemporaryDirectory() as tmpdir:
        sig_tmp = Path(tmpdir) / "signature.bin"
        ctrl_tmp = Path(tmpdir) / "control.tar.gz"
        sig_tmp.write_bytes(sig_bytes)
        ctrl_tmp.write_bytes(ctrl_raw)
        proc = subprocess.run(
            [
                "openssl",
                "dgst",
                "-sha1",
                "-verify",
                str(pubkey_path),
                "-signature",
                str(sig_tmp),
                str(ctrl_tmp),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        _require(
            proc.returncode == 0,
            f"OpenSSL RSA-SHA1 verification failed for {spec['name']}: {proc.stderr.strip() or proc.stdout.strip()}",
        )

    pkginfo_text: str | None = None
    control_scripts: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(ctrl_tar_bytes), mode="r:") as ctrl_tar:
        for member in ctrl_tar.getmembers():
            _require(
                not member.name.startswith("/") and ".." not in PurePosixPath(member.name).parts,
                f"Unsafe control tar path in {spec['name']}: {member.name}",
            )
            if member.isdir():
                continue
            norm = _strip_dot_slash(member.name)
            if norm == ".PKGINFO":
                _require(member.isfile(), f".PKGINFO is not a regular file in {spec['name']}")
                extracted = ctrl_tar.extractfile(member)
                _require(extracted is not None, f"Could not read .PKGINFO in {spec['name']}")
                pkginfo_text = extracted.read().decode("utf-8")
            else:
                control_scripts.append(norm)

    _require(pkginfo_text is not None, f".PKGINFO missing in {spec['name']}")
    pkginfo = _parse_pkginfo(pkginfo_text)
    _require(pkginfo.get("pkgname") == [spec["name"]], f"pkgname mismatch in {spec['name']}: {pkginfo.get('pkgname')}")
    _require(pkginfo.get("pkgver") == [spec["version"]], f"pkgver mismatch in {spec['name']}: {pkginfo.get('pkgver')}")
    _require(pkginfo.get("license") == [spec["license"]], f"license mismatch in {spec['name']}: {pkginfo.get('license')}")
    _require(
        set(pkginfo.get("depend", [])) == set(spec["allowed_depends"]),
        f"depends mismatch in {spec['name']}: {sorted(set(pkginfo.get('depend', [])))} != {sorted(set(spec['allowed_depends']))}",
    )
    _require(
        set(control_scripts) == set(spec["allowed_control_scripts"]),
        f"control scripts mismatch in {spec['name']}: {sorted(control_scripts)} != {sorted(spec['allowed_control_scripts'])}",
    )

    data_entries: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(data_tar_bytes), mode="r:") as data_tar:
        members = data_tar.getmembers()
        for member in members:
            _require(
                not member.name.startswith("/") and ".." not in PurePosixPath(member.name).parts,
                f"Unsafe data tar path in {spec['name']}: {member.name}",
            )
            norm = _strip_dot_slash(member.name).rstrip("/")
            if norm and norm != ".":
                data_entries.append(norm)
        _require(
            len(members) == spec["expected_data_entries"],
            f"Data entry count mismatch in {spec['name']}: {len(members)} != {spec['expected_data_entries']}",
        )

    return {
        "name": spec["name"],
        "version": spec["version"],
        "sha256": spec["sha256"],
        "size": spec["size"],
        "signature_verified": True,
        "control_scripts": sorted(control_scripts),
        "data_entries": sorted(data_entries),
    }


def fetch_and_verify(root: Path = ROOT, out_dir: Path = ROOT / "work/option-c") -> dict:
    """Download pinned Alpine APKs over HTTPS, verify them, and write apk-verification.json."""
    root = Path(root).resolve()
    out_dir = Path(out_dir)
    manifest, dockerfile_sha256 = validate_recipe(root)

    apks_dir = out_dir / "apks"
    apks_dir.mkdir(parents=True, exist_ok=True)
    pubkey_path = root / "infra/local/postgres-option-c" / manifest["alpine_signing_key"]["filename"]
    signature_member = manifest["alpine_signing_key"]["signature_member"]

    verified: list[dict] = []
    for spec in manifest["packages"]:
        filename = spec["filename"]
        _require("/" not in filename and "\\" not in filename and filename not in {".", ".."}, f"Unsafe APK filename: {filename}")
        apk_bytes = _https_get(spec["url"], max_bytes=MAX_APK, timeout=30)
        result = verify_apk_bytes(apk_bytes, spec, pubkey_path, signature_member)
        (apks_dir / filename).write_bytes(apk_bytes)
        verified.append(result)

    report = {
        "schema_version": 1,
        "authority": manifest["authority"],
        "founder_source": manifest["founder_source"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dockerfile_sha256": dockerfile_sha256,
        "alpine_signing_key_sha256": manifest["alpine_signing_key"]["sha256"],
        "packages": verified,
    }
    (out_dir / "apk-verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _fetch_parent(parent_digest: str, out_dir: Path | None = None) -> tuple[dict, dict]:
    """Fetch immutable parent manifest and config from Docker Hub using anonymous bearer token."""
    accept = "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"
    token_doc = json.loads(
        _https_get(
            "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/postgres:pull",
            max_bytes=MAX_JSON,
            timeout=30,
        )
    )
    token = token_doc["token"]
    base = "https://registry-1.docker.io/v2/library/postgres/"
    headers = {"Accept": accept, "Authorization": f"Bearer {token}"}

    manifest_bytes = _https_get(base + "manifests/" + parent_digest, max_bytes=MAX_JSON, timeout=30, headers=headers)
    _require("sha256:" + _sha256_bytes(manifest_bytes) == parent_digest, "Parent manifest digest mismatch")
    parent_manifest = json.loads(manifest_bytes)

    config_digest = parent_manifest["config"]["digest"]
    _require(SHA.fullmatch(config_digest) is not None, "Parent config digest malformed")
    config_bytes = _https_get(base + "blobs/" + config_digest, max_bytes=MAX_JSON, timeout=30, headers=headers)
    _require("sha256:" + _sha256_bytes(config_bytes) == config_digest, "Parent config digest mismatch")
    parent_config = json.loads(config_bytes)

    _require(
        parent_config.get("os") == "linux" and parent_config.get("architecture") == "amd64",
        "Parent platform mismatch",
    )
    _require(not parent_config.get("config", {}).get("OnBuild"), "Parent ONBUILD is forbidden")

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "parent-manifest.json").write_bytes(manifest_bytes)
        (out_dir / "parent-config.json").write_bytes(config_bytes)
    return parent_manifest, parent_config


def _parse_apk_installed(text: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    name: str | None = None
    version: str | None = None
    for line in text.splitlines() + [""]:
        if not line.strip():
            if name is not None and version is not None:
                pairs.append((name, version))
            name = None
            version = None
        elif line.startswith("P:"):
            name = line[2:].strip()
        elif line.startswith("V:"):
            version = line[2:].strip()
    return pairs


def _remove_path_and_children(fs: dict[str, dict], target: str) -> None:
    fs.pop(target, None)
    prefix = target + "/"
    for key in [k for k in fs if k.startswith(prefix)]:
        del fs[key]


def _apply_layer_to_fs(layer_bytes: bytes, fs: dict[str, dict], track_content_paths: set[str]) -> list[tuple[str, tarfile.TarInfo, bytes | None]]:
    """Replay a single OCI layer tar (gzip or uncompressed) onto merged filesystem dict."""
    records: list[tuple[str, tarfile.TarInfo, bytes | None]] = []
    with tarfile.open(fileobj=io.BytesIO(layer_bytes), mode="r:*") as layer_tar:
        for member in layer_tar.getmembers():
            norm = _normalize_layer_path(member.name)
            if not norm:
                continue
            parts = norm.split("/")
            base = parts[-1]
            parent_dir = "/".join(parts[:-1])

            if base == ".wh..wh..opq":
                if parent_dir:
                    prefix = parent_dir + "/"
                    for key in [k for k in fs if k.startswith(prefix)]:
                        del fs[key]
                else:
                    fs.clear()
                records.append((norm, member, None))
                continue

            if base.startswith(".wh."):
                target_name = base[4:]
                target = f"{parent_dir}/{target_name}" if parent_dir else target_name
                _remove_path_and_children(fs, target)
                records.append((norm, member, None))
                continue

            content: bytes | None = None
            if member.isfile():
                extracted = layer_tar.extractfile(member)
                if extracted is not None and norm in track_content_paths:
                    content = extracted.read()
                _remove_path_and_children(fs, norm)
                fs[norm] = {
                    "type": "file",
                    "uid": member.uid,
                    "gid": member.gid,
                    "mode": member.mode & 0o7777,
                    "content": content,
                }
            elif member.issym():
                _remove_path_and_children(fs, norm)
                fs[norm] = {
                    "type": "symlink",
                    "uid": member.uid,
                    "gid": member.gid,
                    "mode": member.mode & 0o7777,
                    "linkname": member.linkname,
                }
            elif member.islnk():
                link_target = _normalize_layer_path(member.linkname)
                existing = fs.get(link_target)
                _remove_path_and_children(fs, norm)
                if existing is not None:
                    fs[norm] = dict(existing)
                else:
                    fs[norm] = {
                        "type": "file",
                        "uid": member.uid,
                        "gid": member.gid,
                        "mode": member.mode & 0o7777,
                        "content": None,
                    }
            elif member.isdir():
                existing = fs.get(norm)
                if existing is not None and existing.get("type") != "dir":
                    _remove_path_and_children(fs, norm)
                fs[norm] = {
                    "type": "dir",
                    "uid": member.uid,
                    "gid": member.gid,
                    "mode": member.mode & 0o7777,
                }
            else:
                _remove_path_and_children(fs, norm)
                fs[norm] = {
                    "type": "other",
                    "uid": member.uid,
                    "gid": member.gid,
                    "mode": member.mode & 0o7777,
                }
            records.append((norm, member, content))
    return records


def inspect_oci_archive(
    archive_path: Path,
    parent_manifest: dict,
    parent_config: dict,
    manifest: dict,
    expected_apk_paths: set[str],
    gosu_bytes: bytes,
) -> dict:
    """Statically inspect an Option C OCI archive without executing any container."""
    archive_path = Path(archive_path)
    _require(archive_path.is_file() and archive_path.stat().st_size <= MAX_ARCHIVE, "OCI archive missing or oversized")
    archive_hash = _sha256_file(archive_path)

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
    _require(cfg.get("User") == "postgres", f"OCI config User must be postgres, got {cfg.get('User')!r}")
    _require(not cfg.get("OnBuild"), "OCI config OnBuild must be empty/absent")

    parent_layers = parent_manifest.get("layers")
    layers = oci_manifest["layers"]
    _require(
        isinstance(parent_layers, list) and len(layers) == len(parent_layers) + 2,
        f"Expected {len(parent_layers) + 2 if isinstance(parent_layers, list) else '?'} layers, got {len(layers)}",
    )
    _require(
        [(v.get("digest"), v.get("size")) for v in layers[:-2]]
        == [(v.get("digest"), v.get("size")) for v in parent_layers],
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
    _require(
        len(diff_ids) == len(layers) and diff_ids[:-2] == parent_diff_ids,
        "OCI rootfs diff_ids lineage mismatch",
    )

    normalized_expected_apk = {_normalize_layer_path(p) for p in expected_apk_paths}
    allowed_apk_layer_files = normalized_expected_apk | APK_DB_ALLOWED_PATHS
    expected_gosu_sha = _sha256_bytes(gosu_bytes)

    fs: dict[str, dict] = {}
    track_paths = {"lib/apk/db/installed", "usr/local/bin/gosu"}
    apk_layer_records: list[tuple[str, tarfile.TarInfo, bytes | None]] = []
    gosu_layer_records: list[tuple[str, tarfile.TarInfo, bytes | None]] = []

    with tarfile.open(archive_path, "r:*") as tf:
        blob_members = {m.name: m for m in tf.getmembers() if m.isfile()}
        for idx, layer in enumerate(layers):
            blob_name = "blobs/sha256/" + layer["digest"].split(":", 1)[1]
            src = tf.extractfile(blob_members[blob_name])
            _require(src is not None, f"Cannot extract layer blob: {blob_name}")
            layer_bytes = src.read()
            records = _apply_layer_to_fs(layer_bytes, fs, track_paths)
            if idx == len(layers) - 2:
                apk_layer_records = records
            elif idx == len(layers) - 1:
                gosu_layer_records = records

    # Validate layer -1 (final COPY layer)
    gosu_non_dirs = [(norm, m, content) for norm, m, content in gosu_layer_records if not m.isdir()]
    _require(
        {norm for norm, _, _ in gosu_non_dirs} == {"usr/local/bin/gosu"} and len(gosu_non_dirs) == 1,
        f"Final COPY layer must contain only usr/local/bin/gosu, got {[n for n, _, _ in gosu_non_dirs]}",
    )
    _, gosu_member, gosu_content = gosu_non_dirs[0]
    _require(gosu_member.isfile(), "usr/local/bin/gosu in final layer must be a regular file")
    _require((gosu_member.mode & 0o777) == 0o755, f"gosu mode mismatch: {oct(gosu_member.mode & 0o777)}")
    _require(gosu_member.uid == 0 and gosu_member.gid == 0, f"gosu uid/gid must be 0:0, got {gosu_member.uid}:{gosu_member.gid}")
    _require(
        gosu_content is not None and _sha256_bytes(gosu_content) == expected_gosu_sha,
        "gosu content SHA-256 mismatch in final layer",
    )

    # Validate layer -2 (RUN /sbin/apk layer)
    leftover_apks = sorted({norm for norm, _, _ in apk_layer_records if norm.endswith(".apk")})
    apk_log_verified = False
    for norm, member, _ in apk_layer_records:
        if norm == APK_LOG_PATH:
            _require(member.isfile(), f"Invalid {APK_LOG_PATH} in APK layer: must be a regular file")
            _require(
                0 <= member.size <= MAX_APK_LOG_BYTES,
                f"Invalid {APK_LOG_PATH} in APK layer: size {member.size} exceeds {MAX_APK_LOG_BYTES}",
            )
            _require(
                member.uid == 0 and member.gid == 0,
                f"Invalid {APK_LOG_PATH} in APK layer: uid/gid must be 0:0, got {member.uid}:{member.gid}",
            )
            _require(
                (member.mode & 0o6000) == 0,
                f"Invalid {APK_LOG_PATH} in APK layer: setuid/setgid bits forbidden ({oct(member.mode)})",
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
            if not member.isdir() and norm not in allowed_apk_layer_files and norm != APK_LOG_PATH
        }
    )
    if leftover_apks or unexpected_members:
        parts: list[str] = []
        if leftover_apks:
            parts.append(f"leftover .apk files: {leftover_apks}")
        if unexpected_members:
            parts.append(f"unexpected non-directory members: {unexpected_members}")
        raise ValueError("APK layer validation failed (" + "; ".join(parts) + ")")

    # Validate merged /lib/apk/db/installed
    installed_entry = fs.get("lib/apk/db/installed")
    _require(
        installed_entry is not None and installed_entry.get("type") == "file" and installed_entry.get("content") is not None,
        "Merged filesystem missing lib/apk/db/installed",
    )
    installed_pairs = _parse_apk_installed(installed_entry["content"].decode("utf-8"))
    installed_set = set(installed_pairs)

    for stale in STALE_PACKAGES:
        _require(stale not in installed_set, f"Stale package still present in installed DB: {stale[0]}={stale[1]}")

    target_map = {pkg["name"]: pkg["version"] for pkg in manifest["packages"]}
    for pkg_name, pkg_version in target_map.items():
        matching_versions = [v for n, v in installed_pairs if n == pkg_name]
        _require(
            matching_versions == [pkg_version],
            f"Target package {pkg_name} mismatch in installed DB: {matching_versions} != [{pkg_version}]",
        )
    non_target_packages = sum(1 for n, _ in installed_pairs if n not in target_map)
    _require(non_target_packages >= 1, "Merged installed DB must preserve parent packages")

    # Validate merged permissions & ownership
    for exec_path in ("bin/busybox", "usr/local/bin/gosu"):
        entry = fs.get(exec_path)
        _require(entry is not None and entry.get("type") == "file", f"Merged filesystem missing regular file: {exec_path}")
        _require(entry["uid"] == 0 and entry["gid"] == 0, f"Merged {exec_path} uid/gid must be 0:0")
        _require((entry["mode"] & 0o777) == 0o755, f"Merged {exec_path} mode must be 0755, got {oct(entry['mode'] & 0o777)}")
    _require(
        fs["usr/local/bin/gosu"].get("content") is not None
        and _sha256_bytes(fs["usr/local/bin/gosu"]["content"]) == expected_gosu_sha,
        "Merged usr/local/bin/gosu SHA-256 mismatch",
    )

    for lib_path in ("usr/lib/libcrypto.so.3", "usr/lib/libssl.so.3", "usr/lib/libxml2.so.2.13.9"):
        entry = fs.get(lib_path)
        _require(entry is not None, f"Merged filesystem missing library: {lib_path}")
        _require(entry["uid"] == 0 and entry["gid"] == 0, f"Merged {lib_path} uid/gid must be 0:0")

    # Validate required busybox symlinks
    verified_symlinks: dict[str, str] = {}
    for sym_path in manifest["required_busybox_symlinks"]:
        norm_sym = _normalize_layer_path(sym_path)
        entry = fs.get(norm_sym)
        _require(entry is not None and entry.get("type") == "symlink", f"Missing required busybox symlink: {norm_sym}")
        target = entry.get("linkname", "")
        _require(
            target in BUSYBOX_SYMLINK_TARGETS,
            f"Busybox symlink {norm_sym} has unexpected target: {target!r}",
        )
        verified_symlinks[norm_sym] = target

    _require(_sha256_file(archive_path) == archive_hash, "OCI archive changed during inspection")

    return {
        "index_digest": "sha256:" + _sha256_bytes(index_bytes),
        "platform_manifest_digest": descriptor["digest"],
        "config_digest": oci_manifest["config"]["digest"],
        "archive_sha256": archive_hash,
        "platform": {"os": "linux", "architecture": "amd64"},
        "user": "postgres",
        "layer_count": len(layers),
        "parent_layer_prefix_verified": True,
        "inherited_config_verified": True,
        "gosu_layer_verified": True,
        "apk_layer_verified": True,
        "apk_log_verified": apk_log_verified,
        "apk_layer_non_dir_count": sum(1 for _, m, _ in apk_layer_records if not m.isdir()),
        "installed_target_packages": target_map,
        "total_packages": len(installed_pairs),
        "non_target_packages": non_target_packages,
        "merged_permissions_verified": True,
        "verified_symlinks": verified_symlinks,
    }


def build_and_inspect(root: Path = ROOT, out_dir: Path = ROOT / "work/option-c") -> dict:
    """Build Option C OCI archive offline with --network none and statically inspect it."""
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
    parent_manifest, parent_config = _fetch_parent(parent_digest, out_dir)

    context_dir = out_dir / "context"
    if context_dir.exists():
        shutil.rmtree(context_dir)
    (context_dir / "apks").mkdir(parents=True, exist_ok=True)

    recipe_dir = root / "infra/local/postgres-option-c"
    gosu_src = root / manifest["gosu_stub"]["source_path"]
    gosu_bytes = gosu_src.read_bytes()
    shutil.copy2(recipe_dir / "Dockerfile", context_dir / "Dockerfile")
    shutil.copy2(gosu_src, context_dir / "gosu-disabled.sh")
    for spec in manifest["packages"]:
        shutil.copy2(apks_dir / spec["filename"], context_dir / "apks" / spec["filename"])

    oci_tar = out_dir / "postgres-option-c.oci.tar"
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
        ["docker", "buildx", "version"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    ).stdout.strip()
    subprocess.run(command, cwd=root, check=True, timeout=420)

    inspection = inspect_oci_archive(
        oci_tar,
        parent_manifest,
        parent_config,
        manifest,
        expected_apk_paths,
        gosu_bytes,
    )
    (out_dir / "inspection.json").write_text(json.dumps(inspection, indent=2) + "\n", encoding="utf-8")

    receipt = {
        "schema_version": 1,
        "authority": manifest["authority"],
        "founder_source": manifest["founder_source"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dockerfile_sha256": dockerfile_sha256,
        "gosu_sha256": manifest["gosu_stub"]["sha256"],
        "parent_platform_manifest_digest": parent_digest,
        "parent_config_digest": parent_manifest["config"]["digest"],
        "apk_hashes": verified_apk_hashes,
        "buildx_version": buildx_version,
        "command": command,
        "oci_archive": str(oci_tar),
        "oci_archive_sha256": inspection["archive_sha256"],
        "platform_manifest_digest": inspection["platform_manifest_digest"],
        "config_digest": inspection["config_digest"],
        "inspection_path": str(out_dir / "inspection.json"),
    }
    (out_dir / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


KEV_MAX_AGE_DAYS = 7


def resolve_kev(kev_bytes, kev_fetched_at: str | None = None, now: datetime | None = None, *, kev_pin=None):
    """Return (raw, KevProvenance, verified id set, KevPin). Never downloads (DEV-010 A1).

    KEV data comes only from committed bytes (bytes or a regular-file path) that hash to the required reviewed
    pin; there is no network path and no unpinned fallback. Order: the pin is loaded first (missing:
    kev_pin_missing), then the bytes (missing: kev_bytes_missing). The retrieval time is the pin's own record
    that served these bytes (KEV_URL preferred); the digest is checked before parsing; a caller-supplied kev_fetched_at must equal it (kev_fetched_at_mismatch). Pin expiry and the
    KEV_MAX_AGE_DAYS limits on fetched_at and dateReleased are all still enforced by verify_kev_provenance.
    """
    pin = kp.load_kev_pin(kev_pin)
    raw = kp._kev_raw(kev_bytes)
    if hashlib.sha256(raw).hexdigest() != pin.sha256:  # before any parsing of unpinned bytes
        raise ValueError("kev_digest_mismatch: supplied KEV bytes do not hash to the pinned sha256")
    # Label provenance with the pinned source that served exactly these bytes (KEV_URL preferred).
    carriers = [s for s in pin.sources if s["sha256"] == pin.sha256]
    source = next((s for s in carriers if s["final_url"] == KEV_URL), carriers[0] if carriers else None)
    _require(source is not None, "kev_pin_malformed: no pinned source carries the pinned sha256")
    fetched_at = source["fetched_at"]
    if kev_fetched_at is not None and kev_fetched_at != fetched_at:
        raise ValueError(f"kev_fetched_at_mismatch: {kev_fetched_at!r} is not the pinned retrieval time {fetched_at!r}")
    now = now or datetime.now(timezone.utc)
    prov = kp.parse_kev_bytes(raw, source_url=source["final_url"], fetched_at=fetched_at)
    ids = kp.verify_kev_provenance(prov.to_record(), raw, max_age_days=KEV_MAX_AGE_DAYS, pin=pin, now=now)
    return bytes(raw), prov, ids, pin


def summarize_scan(
    sbom_path: Path,
    cves_path: Path,
    out_path: Path,
    kev_bytes: bytes | None = None,
    kev_fetched_at: str | None = None,
    now: datetime | None = None,
    kev_pin=None,
) -> dict:
    """Summarize Syft SBOM + Grype CVE scan results against CISA KEV and prior blocking CVEs.

    KEV bytes are verified by kev_provenance, saved next to the output, and recorded as kev_provenance."""
    sbom_path = Path(sbom_path)
    cves_path = Path(cves_path)
    out_path = Path(out_path)

    sbom_doc = json.loads(sbom_path.read_text(encoding="utf-8"))
    cves_doc = json.loads(cves_path.read_text(encoding="utf-8"))
    kev_raw, kev_prov, active_kev, pin = resolve_kev(kev_bytes, kev_fetched_at, now, kev_pin=kev_pin)

    by_severity = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "negligible": 0,
        "unknown": 0,
    }
    kev_matches = 0
    seen_ids: set[str] = set()
    remaining_actionable: list[dict] = []

    matches = cves_doc.get("matches", [])
    for match in matches:
        vuln = match.get("vulnerability", {})
        artifact = match.get("artifact", {})
        vuln_id = str(vuln.get("id", ""))
        raw_sev = str(vuln.get("severity", "unknown")).lower()
        severity = raw_sev if raw_sev in by_severity else "unknown"
        by_severity[severity] += 1

        related_ids = {
            str(r.get("id", ""))
            for r in match.get("relatedVulnerabilities", [])
            if isinstance(r, dict) and r.get("id")
        }
        all_ids = ({vuln_id} if vuln_id else set()) | related_ids
        seen_ids.update(all_ids)

        is_kev = any(cid in active_kev for cid in all_ids)
        if is_kev:
            kev_matches += 1

        if severity in {"critical", "high", "unknown"} or is_kev:
            fix = vuln.get("fix", {}) if isinstance(vuln.get("fix"), dict) else {}
            remaining_actionable.append(
                {
                    "id": vuln_id,
                    "severity": severity,
                    "package": str(artifact.get("name", "")),
                    "version": str(artifact.get("version", "")),
                    "fix_state": str(fix.get("state", "unknown")),
                    "fix_versions": list(fix.get("versions", [])),
                    "kev": is_kev,
                }
            )

    summary = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "sbom_path": str(sbom_path),
        "cves_path": str(cves_path),
        "sbom_artifact_count": len(sbom_doc.get("artifacts", [])),
        "total_matches": len(matches),
        "by_severity": by_severity,
        "kev_matches": kev_matches,
        "kev_provenance": kev_prov.to_record(),
        "kev_pin_sha256": pin.pin_sha256,
        "previous_5_blocking_cleared": all(cve not in seen_ids for cve in PREVIOUS_5_BLOCKING_CVES),
        "auth_007_openssl_cleared": all(cve not in seen_ids for cve in AUTH_007_OPENSSL_CVES),
        "remaining_actionable": remaining_actionable,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    kp.save_kev_artifact(kev_raw, kev_prov, out_path.parent)
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AUTH-029 Option C APK verifier, OCI builder/inspector, and scan summarizer.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch-verify", help="Download and verify pinned Alpine APKs.")
    p_fetch.add_argument("--out-dir", type=Path, default=ROOT / "work/option-c")

    p_build = sub.add_parser("build-inspect", help="Build offline Option C OCI archive and statically inspect it.")
    p_build.add_argument("--out-dir", type=Path, default=ROOT / "work/option-c")

    p_scan = sub.add_parser("summarize-scan", help="Summarize Syft SBOM and Grype CVE scan results.")
    p_scan.add_argument("--out-dir", type=Path, default=ROOT / "work/option-c")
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
        sbom_path = args.sbom or (args.out_dir / "image-sbom.json")
        cves_path = args.cves or (args.out_dir / "image-cves.json")
        out_path = args.out or (args.out_dir / "scan-summary.json")
        result = summarize_scan(sbom_path, cves_path, out_path, kev_bytes=args.kev_json, kev_pin=args.kev_pin)
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
