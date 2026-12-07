"""AUTH-038 P2-2 preparation: owned deterministic Debian-data rootfs (route B1b) for the isolated PDF worker.

Stdlib only (Python 3.12). The image is assembled from the DATA members of hash-verified .deb files plus RECORD-verified
wheel members and explicitly listed authored files, written as a single-layer OCI image-layout archive (FROM scratch
equivalent). Nothing in a .deb or the wheel is ever executed or loaded here: no dpkg/apt, no maintainer scripts, no
docker build. Member bytes are only ever written to disk inside the final rootfs tar / OCI archive.

`run_candidate` is the ONLY function that may start the candidate (`docker run`). It refuses unless a passing
gate.json binds the same image digest and the loaded image identity matches the scanned archive. All other docker
use (load / image inspect / rm / ps) goes through `_docker_cli`, which refuses run/create/exec/start.

Nothing written here states the worker, parser or image is qualified, approved or cleared.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import uuid
import zipfile
import zlib
import base64

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))

import kev_provenance as kp  # noqa: E402
import scanner_alpine  # noqa: E402  (unchanged threshold logic: summarize_scan)
from scanner_a3 import _settle, _force_remove, docker_ps_all, _text  # noqa: E402
from infra.scanner.synthetic_fixtures import _authored_pdf  # noqa: E402

AUTHORITY = "AUTH-038"
SCHEMA = "sebaverse.parser-p2-2.v1"
DEFAULT_MANIFEST = ROOT / "workers/parser/image/manifest.json"
DEFAULT_PROBE = ROOT / "workers/parser/image/probe.py"
DEFAULT_AUTHORED_DIR = ROOT / "workers/parser/image/authored"
COMPONENT_REVIEW = ROOT / "workers/parser/component-review.json"

# Determinism: fixed SOURCE_DATE_EPOCH-style constant (2026-12-06T00:00:00Z) for every tar mtime and config.created.
SOURCE_DATE_EPOCH = 1796515200
CREATED = "2026-12-06T00:00:00Z"
IMAGE_NAME = "docker.io/library/sebaverse-parser-p2-2:candidate"
IMAGE_TAG = "sebaverse-parser-p2-2:candidate"
USER_SPEC = "65532:65532"
ENV_PATH = "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
WHEEL_NAME = "pypdfium2"
WHEEL_VERSION = "5.15.2"
WHEEL_INSTALL_DIR = "usr/local/lib/python3.13/dist-packages"
DIST_INFO = "pypdfium2-5.15.2.dist-info"
# pypdfium2/_lazy.py, _library_scope.py and internal/bases.py import pypdfium2_cfg, so it is installed too.
# pypdfium2_cli (command-line front end) is not installed.
WHEEL_TOP_DIRS = ("pypdfium2", "pypdfium2_raw", "pypdfium2_cfg", DIST_INFO)
FIXTURE_TEXT = b"Sebaverse synthetic fixture"
PROBE_PATH = "opt/parser-probe/probe.py"
FIXTURE_PATH = "opt/parser-probe/fixture.pdf"
# The single allowed absolute symlink (not an edit to the manifest).
ALLOWED_ABSOLUTE_SYMLINKS = {"usr/lib/python3.13/sitecustomize.py": "/etc/python3.13/sitecustomize.py"}
PRUNED_MODULES = ("_dbm", "_sqlite3", "readline", "_curses", "_curses_panel")
# Derived from development/evidence/parser-p2-1-notices-modules-2026-12-06.json closures["union_worker_all+wheel"]
# ["hard+try"].by_kind (builtin + dynload + sysmodules-alias; "missing" is empty). A test re-derives and compares.
P3_MODULES = (
    "_abc", "_ast", "_bisect", "_bz2", "_codecs", "_collections", "_ctypes", "_datetime", "_functools", "_hashlib",
    "_imp", "_io", "_json", "_locale", "_lzma", "_opcode", "_operator", "_random", "_signal", "_socket", "_sre",
    "_stat", "_string", "_struct", "_thread", "_tokenize", "_typing", "_uuid", "_warnings", "_weakref", "array",
    "atexit", "binascii", "builtins", "collections.abc", "errno", "fcntl", "grp", "itertools", "marshal", "math",
    "os.path", "posix", "pwd", "select", "sys", "time", "zlib",
)

# Caps
MAX_DEB_BYTES = 16 * 1024 * 1024
MAX_CONTROL_TAR = 4 * 1024 * 1024
MAX_DATA_TAR = 192 * 1024 * 1024
MAX_MEMBER_BYTES = 64 * 1024 * 1024
MAX_ENTRIES_PER_TAR = 20000
MAX_TOTAL_ENTRIES = 60000
MAX_LAYER_BYTES = 768 * 1024 * 1024
MAX_ARCHIVE_BYTES = 1024 * 1024 * 1024
MAX_WHEEL_BYTES = 32 * 1024 * 1024
MAX_WHEEL_MEMBERS = 2000
MAX_WHEEL_UNCOMPRESSED = 128 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024
MAX_AUTHORED_FILE = 4 * 1024 * 1024
PROBE_TIMEOUT = 60
OUTPUT_CAP = 65536
USER_AGENT = "sebaverse-builder/1.0 (+stdlib urllib)"
PYPI_JSON = "https://pypi.org/pypi/pypdfium2/5.15.2/json"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
DIGEST_RE = re.compile(r"sha256:([0-9a-f]{64})")
CONTAINER_PREFIX = "sebaverse-p2-2-"

MT_MANIFEST = "application/vnd.oci.image.manifest.v1+json"
MT_CONFIG = "application/vnd.oci.image.config.v1+json"
MT_LAYER = "application/vnd.oci.image.layer.v1.tar"
MT_INDEX = "application/vnd.oci.image.index.v1+json"


class BuildError(ValueError):
    """Fail-closed error with a stable machine code."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


def _fail(code: str, message: str):
    raise BuildError(code, message)


def _req(cond, code: str, message: str) -> None:
    if not cond:
        _fail(code, message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _write_json(path: Path, doc: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_json(path: Path, code: str, label: str) -> dict:
    path = Path(path)
    _req(path.is_file() and not path.is_symlink(), code, f"{label} missing or symlink: {path}")
    _req(path.stat().st_size <= MAX_JSON * 16, code, f"{label} oversized")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        _fail(code, f"{label} is not valid JSON: {exc}")
    _req(isinstance(doc, dict), code, f"{label} must be a JSON object")
    return doc


# ---------------------------------------------------------------- manifest

def load_manifest(path: Path) -> dict:
    m = _load_json(path, "E_MANIFEST", "manifest")
    pk = m.get("packages")
    _req(isinstance(pk, list) and pk and len(pk) == m.get("package_count"), "E_MANIFEST", "package list/count mismatch")
    names = [p.get("name") for p in pk]
    _req(len(set(names)) == len(names), "E_MANIFEST", "duplicate package names")
    _req("base-files" in names, "E_MANIFEST", "base-files must be in the manifest")
    for p in pk:
        fn = p.get("filename", "")
        base = fn.rsplit("/", 1)[-1]
        _req(isinstance(fn, str) and fn.startswith("pool/") and base.endswith(".deb") and ".." not in fn,
             "E_MANIFEST", f"bad filename {fn!r}")
        _req(re.fullmatch(r"[A-Za-z0-9.+~_\-]+\.deb", base) is not None, "E_MANIFEST", f"bad basename {base!r}")
        _req(SHA256_RE.fullmatch(str(p.get("sha256", ""))) is not None, "E_MANIFEST", f"bad sha256 for {fn}")
        _req(isinstance(p.get("size"), int) and 0 < p["size"] <= MAX_DEB_BYTES, "E_MANIFEST", f"bad size for {fn}")
        _req(p.get("base_url") in ("https://deb.debian.org/debian/", "https://deb.debian.org/debian-security/"),
             "E_MANIFEST", f"unexpected base_url for {fn}")
        _req(p.get("architecture") in ("amd64", "all"), "E_MANIFEST", f"unexpected architecture for {fn}")
    _req(sum(p["size"] for p in pk) == m.get("total_deb_size"), "E_MANIFEST", "total_deb_size mismatch")
    for pr in m.get("pruned_files", []):
        _req(pr.get("package") in names, "E_MANIFEST", f"pruned file owner not in manifest: {pr}")
        _req(isinstance(pr.get("path"), str) and pr["path"].startswith("/"), "E_MANIFEST", "pruned path must be absolute")
        _req(SHA256_RE.fullmatch(str(pr.get("sha256", ""))) is not None and isinstance(pr.get("size"), int),
             "E_MANIFEST", "pruned entry needs size and sha256")
    w = m.get("wheel", {})
    _req(SHA256_RE.fullmatch(str(w.get("sha256", ""))) is not None and w.get("filename", "").endswith(".whl"),
         "E_MANIFEST", "wheel pin malformed")
    _req(w.get("install_dir") == "/" + WHEEL_INSTALL_DIR, "E_MANIFEST", "unexpected wheel install_dir")
    return m


def deb_basename(spec: dict) -> str:
    return spec["filename"].rsplit("/", 1)[-1]


# ---------------------------------------------------------------- bounded readers

def _decompress(name: str, blob: bytes, cap: int) -> bytes:
    if name.endswith(".xz"):
        d = lzma.LZMADecompressor()
        try:
            out = d.decompress(blob, max_length=cap + 1)
        except lzma.LZMAError as exc:
            _fail("E_DECOMPRESS", f"{name}: {exc}")
        _req(len(out) <= cap, "E_CAP_TAR", f"{name} decompresses beyond cap {cap}")
        _req(d.eof and not d.unused_data, "E_DECOMPRESS", f"{name}: truncated or trailing data")
        return out
    if name.endswith(".gz"):
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            out = d.decompress(blob, cap + 1)
        except zlib.error as exc:
            _fail("E_DECOMPRESS", f"{name}: {exc}")
        _req(len(out) <= cap, "E_CAP_TAR", f"{name} decompresses beyond cap {cap}")
        _req(d.eof and not d.unused_data, "E_DECOMPRESS", f"{name}: truncated or trailing data")
        return out
    if name.endswith(".tar"):
        _req(len(blob) <= cap, "E_CAP_TAR", f"{name} beyond cap")
        return blob
    _fail("E_UNSUPPORTED_COMPRESSION", f"unsupported member compression: {name}")


def ar_members(blob: bytes) -> list[tuple[str, bytes]]:
    _req(blob[:8] == b"!<arch>\n", "E_DEB_FORMAT", "not an ar archive")
    pos, out = 8, []
    while pos < len(blob):
        _req(pos + 60 <= len(blob), "E_DEB_FORMAT", "truncated ar header")
        h = blob[pos:pos + 60]
        _req(h[58:60] == b"`\n", "E_DEB_FORMAT", "bad ar header magic")
        try:
            name = h[:16].decode("ascii", "strict").strip().rstrip("/")
            size = int(h[48:58].decode("ascii").strip())
        except (ValueError, UnicodeDecodeError):
            _fail("E_DEB_FORMAT", "bad ar size")
        start = pos + 60
        _req(0 <= size and start + size <= len(blob), "E_DEB_FORMAT", "truncated ar member")
        out.append((name, blob[start:start + size]))
        pos = start + size + (size & 1)
        _req(len(out) <= 3, "E_DEB_FORMAT", "too many ar members")
    return out


def _norm_member(name: str, label: str) -> str | None:
    """Return the root-relative path ('' never returned); None for the archive root entry."""
    if name in (".", "./", ""):
        return None
    _req(not name.startswith("/"), "E_UNSAFE_PATH", f"{label}: absolute member path {name!r}")
    parts = name.split("/")
    if parts[0] == ".":
        parts = parts[1:]
    if parts and parts[-1] == "":
        parts = parts[:-1]
    _req(parts and all(p not in ("", ".", "..") for p in parts), "E_UNSAFE_PATH", f"{label}: unsafe member path {name!r}")
    _req(all("\x00" not in p and "\n" not in p for p in parts), "E_UNSAFE_PATH", f"{label}: control char in {name!r}")
    return "/".join(parts)


def check_symlink_target(path: str, target: str, label: str) -> None:
    _req(isinstance(target, str) and target != "", "E_SYMLINK", f"{label}: empty symlink target at {path}")
    if target.startswith("/"):
        _req(ALLOWED_ABSOLUTE_SYMLINKS.get(path) == target, "E_SYMLINK_ABSOLUTE",
             f"{label}: absolute symlink not allowlisted: {path} -> {target}")
        return
    joined = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
    _req(not (joined == ".." or joined.startswith("../")), "E_SYMLINK_ESCAPE",
         f"{label}: symlink escapes root: {path} -> {target}")


def _check_member(m: tarfile.TarInfo, path: str, label: str) -> str:
    """Safety policy for one tar member; returns 'file' | 'dir' | 'symlink'."""
    if m.type == tarfile.LNKTYPE:
        _fail("E_HARDLINK", f"{label}: hardlink forbidden: {path}")
    if m.type in (tarfile.REGTYPE, tarfile.AREGTYPE):
        kind = "file"
    elif m.type == tarfile.DIRTYPE:
        kind = "dir"
    elif m.type == tarfile.SYMTYPE:
        kind = "symlink"
    else:
        _fail("E_SPECIAL_FILE", f"{label}: device/fifo/other member type {m.type!r} forbidden: {path}")
    mode = m.mode
    _req(mode & 0o6000 == 0, "E_SETID", f"{label}: setuid/setgid bit on {path} ({oct(mode)})")
    if mode & 0o1000:
        _req(kind == "dir", "E_STICKY_NONDIR", f"{label}: sticky bit on non-directory {path}")
    if kind != "symlink" and mode & 0o002:
        _req(kind == "dir" and mode & 0o1000, "E_WORLD_WRITABLE", f"{label}: world-writable {path} ({oct(mode)})")
    _req(m.uid == 0 and m.gid == 0, "E_NONROOT_OWNER", f"{label}: non-root owner {m.uid}:{m.gid} on {path}")
    if kind == "file":
        _req(0 <= m.size <= MAX_MEMBER_BYTES, "E_CAP_MEMBER", f"{label}: member too large: {path}")
    if kind == "symlink":
        check_symlink_target(path, m.linkname, label)
    return kind


def read_tar_entries(raw: bytes, label: str, max_entries: int = MAX_ENTRIES_PER_TAR, reject_pax: bool = False) -> list[dict]:
    """Parse a tar held in memory; apply the safety policy to each member; never write anything to disk."""
    out: list[dict] = []
    seen: set[str] = set()
    try:
        tf = tarfile.open(fileobj=io.BytesIO(raw), mode="r:")
    except tarfile.TarError as exc:
        _fail("E_TAR_FORMAT", f"{label}: {exc}")
    with tf:
        for idx, m in enumerate(tf):
            _req(idx < max_entries, "E_CAP_ENTRIES", f"{label}: too many entries")
            if reject_pax:
                bad = sorted(k for k in (m.pax_headers or {}) if k.startswith(("SCHILY.xattr.", "LIBARCHIVE.xattr.", "security.")))
                _req(not bad, "E_XATTR", f"{label}: extended attributes forbidden on {m.name}: {bad}")
            path = _norm_member(m.name, label)
            if path is None:
                _req(m.isdir(), "E_UNSAFE_PATH", f"{label}: root entry must be a directory")
                continue
            kind = _check_member(m, path, label)
            _req(path not in seen, "E_DUPLICATE_MEMBER", f"{label}: duplicate member {path}")
            seen.add(path)
            entry = {"path": path, "type": kind, "mode": m.mode & 0o7777, "size": 0, "link": None, "content": None}
            if kind == "file":
                src = tf.extractfile(m)
                _req(src is not None, "E_TAR_FORMAT", f"{label}: cannot read {path}")
                data = src.read(MAX_MEMBER_BYTES + 1)
                _req(len(data) == m.size, "E_TAR_FORMAT", f"{label}: short read {path}")
                entry["content"] = data
                entry["size"] = len(data)
            elif kind == "symlink":
                entry["link"] = m.linkname
            out.append(entry)
    return out


def parse_control(text: str) -> list[tuple[str, str]]:
    """Ordered (field, raw value incl. continuation lines) for a single RFC822-style stanza."""
    fields: list[tuple[str, str]] = []
    lines = text.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    for line in lines:
        _req(line.strip() != "", "E_CONTROL", "blank line inside control stanza")
        if line[0] in " \t":
            _req(fields, "E_CONTROL", "continuation before first field")
            name, value = fields[-1]
            fields[-1] = (name, value + "\n" + line)
            continue
        _req(":" in line, "E_CONTROL", f"malformed control line {line!r}")
        name, value = line.split(":", 1)
        _req(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-]*", name) is not None, "E_CONTROL", f"bad field {name!r}")
        _req(name not in {n for n, _ in fields}, "E_CONTROL", f"duplicate field {name}")
        fields.append((name, value.strip() if "\n" not in value else value))
    return fields


def parse_stanzas(text: str) -> list[list[tuple[str, str]]]:
    blocks, cur = [], []
    for line in text.split("\n"):
        if line.strip() == "":
            if cur:
                blocks.append(parse_control("\n".join(cur)))
                cur = []
        else:
            cur.append(line)
    if cur:
        blocks.append(parse_control("\n".join(cur)))
    return blocks


def read_deb(path: Path, spec: dict) -> dict:
    """Verify a .deb against its manifest pin and parse control + data in memory (nothing executed)."""
    path = Path(path)
    _req(path.is_file() and not path.is_symlink(), "E_INPUT_MISSING", f"missing .deb: {path}")
    _req(path.stat().st_size == spec["size"], "E_INPUT_SIZE", f"size mismatch: {path}")
    blob = path.read_bytes()
    _req(len(blob) == spec["size"] and sha256_bytes(blob) == spec["sha256"], "E_INPUT_HASH", f"sha256 mismatch: {path}")
    members = ar_members(blob)
    names = [n for n, _ in members]
    _req(len(members) == 3 and names[0] == "debian-binary" and names[1].startswith("control.tar")
         and names[2].startswith("data.tar"), "E_DEB_FORMAT", f"unexpected ar layout {names}")
    _req(members[0][1] == b"2.0\n", "E_DEB_FORMAT", "debian-binary must be 2.0")
    control_raw = _decompress(names[1], members[1][1], MAX_CONTROL_TAR)
    control_entries = read_tar_entries(control_raw, f"{spec['name']}:control", max_entries=64)
    cfiles = {e["path"]: e for e in control_entries}
    _req("control" in cfiles and cfiles["control"]["type"] == "file", "E_CONTROL", f"{spec['name']}: no control")
    control_text = cfiles["control"]["content"].decode("utf-8")
    fields = parse_control(control_text)
    fdict = dict(fields)
    _req(fdict.get("Package") == spec["name"] and fdict.get("Version") == spec["version"]
         and fdict.get("Architecture") == spec["architecture"], "E_CONTROL_IDENTITY",
         f"{spec['name']}: control identity differs from manifest")
    md5_text = cfiles["md5sums"]["content"].decode("utf-8") if "md5sums" in cfiles else ""
    conffiles = cfiles["conffiles"]["content"].decode("utf-8").split() if "conffiles" in cfiles else []
    data_raw = _decompress(names[2], members[2][1], MAX_DATA_TAR)
    data = read_tar_entries(data_raw, f"{spec['name']}:data")
    return {
        "name": spec["name"],
        "spec": spec,
        "control_fields": fields,
        "md5sums_text": md5_text,
        "conffiles": conffiles,
        "maintainer_scripts_not_executed": sorted(
            n for n in cfiles if n in {"preinst", "postinst", "prerm", "postrm", "config", "triggers"}),
        "data": data,
        "deb_sha256": spec["sha256"],
    }


def read_wheel(path: Path, pin_sha256: str) -> list[dict]:
    """Read the wheel as a zip in memory; RECORD-verify every installed member. Never imports or loads it."""
    path = Path(path)
    _req(path.is_file() and not path.is_symlink(), "E_INPUT_MISSING", f"missing wheel: {path}")
    _req(path.stat().st_size <= MAX_WHEEL_BYTES, "E_CAP_WHEEL", "wheel oversized")
    blob = path.read_bytes()
    _req(sha256_bytes(blob) == pin_sha256, "E_INPUT_HASH", "wheel sha256 differs from manifest pin")
    try:
        zf = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as exc:
        _fail("E_WHEEL_FORMAT", str(exc))
    with zf:
        infos = zf.infolist()
        _req(len(infos) <= MAX_WHEEL_MEMBERS, "E_CAP_WHEEL", "too many wheel members")
        _req(sum(i.file_size for i in infos) <= MAX_WHEEL_UNCOMPRESSED, "E_CAP_WHEEL", "wheel expands beyond cap")
        names = [i.filename for i in infos]
        _req(len(set(names)) == len(names), "E_WHEEL_FORMAT", "duplicate wheel member")
        record_name = f"{DIST_INFO}/RECORD"
        _req(record_name in names, "E_WHEEL_RECORD", "RECORD missing")
        record: dict[str, tuple[str, int]] = {}
        for line in zf.read(record_name).decode("utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.rsplit(",", 2)
            _req(len(parts) == 3, "E_WHEEL_RECORD", f"malformed RECORD line {line!r}")
            rpath, rhash, rsize = parts
            _req(rpath not in record, "E_WHEEL_RECORD", f"duplicate RECORD path {rpath}")
            if rpath == record_name:
                record[rpath] = ("", -1)
                continue
            _req(rhash.startswith("sha256=") and rsize.isdigit(), "E_WHEEL_RECORD", f"RECORD entry lacks sha256: {rpath}")
            raw = rhash[len("sha256="):]
            digest = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).hex()
            record[rpath] = (digest, int(rsize))
        out: list[dict] = []
        for info in infos:
            name = info.filename
            _req(not name.endswith("/") or info.file_size == 0, "E_WHEEL_FORMAT", f"odd dir entry {name}")
            if name.endswith("/"):
                continue
            norm = _norm_member(name, "wheel")
            _req(norm == name, "E_UNSAFE_PATH", f"wheel member path not canonical: {name!r}")
            _req(name in record, "E_WHEEL_RECORD", f"wheel member not in RECORD: {name}")
            top = name.split("/", 1)[0]
            if top not in WHEEL_TOP_DIRS:
                continue
            mode = (info.external_attr >> 16) & 0o170000
            _req(mode in (0, 0o100000), "E_WHEEL_FORMAT", f"non-regular wheel member: {name}")
            data = zf.read(info)
            if name != record_name:
                digest, size = record[name]
                _req(sha256_bytes(data) == digest and len(data) == size, "E_WHEEL_RECORD",
                     f"wheel member does not match RECORD: {name}")
            out.append({"path": f"{WHEEL_INSTALL_DIR}/{name}", "member": name, "type": "file", "mode": 0o644,
                        "size": len(data), "link": None, "content": data})
        for rpath in record:
            if rpath.split("/", 1)[0] in WHEEL_TOP_DIRS:
                _req(rpath in names, "E_WHEEL_RECORD", f"RECORD lists missing member: {rpath}")
    return sorted(out, key=lambda e: e["path"])


# ---------------------------------------------------------------- authored files

STATUS_COPY_FIELDS = ("Priority", "Section", "Installed-Size", "Maintainer", "Architecture", "Multi-Arch", "Source",
                      "Version", "Provides", "Pre-Depends", "Depends")


def retained_entries(deb: dict, pruned_paths: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """Package data entries minus exact-path pruned files (which must exist with matching size/hash)."""
    by_path = {e["path"]: e for e in deb["data"]}
    pruned_out = []
    for rel, pr in sorted(pruned_paths.items()):
        e = by_path.get(rel)
        _req(e is not None and e["type"] == "file", "E_PRUNE_MISSING", f"pruned file missing from {deb['name']}: /{rel}")
        _req(e["size"] == pr["size"] and sha256_bytes(e["content"]) == pr["sha256"], "E_PRUNE_HASH",
             f"pruned file hash/size differs: /{rel}")
        pruned_out.append({"path": "/" + rel, "package": deb["name"], "size": e["size"], "sha256": pr["sha256"]})
    kept = [e for e in deb["data"] if e["path"] not in pruned_paths]
    return kept, pruned_out


def dpkg_list_text(kept: list[dict]) -> bytes:
    return ("/.\n" + "".join(f"/{e['path']}\n" for e in kept)).encode("utf-8")


def dpkg_md5sums_text(deb: dict, kept: list[dict]) -> bytes:
    """Control md5sums minus pruned files, cross-checked against recomputed md5 of retained data."""
    kept_files = {e["path"]: e for e in kept if e["type"] == "file"}
    all_paths = {e["path"] for e in deb["data"]}
    lines_out, listed = [], set()
    for line in deb["md5sums_text"].splitlines():
        if not line.strip():
            continue
        m = re.fullmatch(r"([0-9a-f]{32}) [ *]?(.+)", line)
        _req(m is not None, "E_MD5SUMS", f"{deb['name']}: malformed md5sums line {line!r}")
        rel = m.group(2).lstrip("/")
        _req(rel in all_paths, "E_MD5SUMS", f"{deb['name']}: md5sums lists path absent from data: {rel}")
        if rel not in kept_files:
            continue  # pruned
        got = hashlib.md5(kept_files[rel]["content"], usedforsecurity=False).hexdigest()
        _req(got == m.group(1), "E_MD5SUMS", f"{deb['name']}: md5 mismatch for {rel}")
        listed.add(rel)
        lines_out.append(line)
    conff = {c.lstrip("/") for c in deb["conffiles"]}
    missing = sorted(set(kept_files) - listed - conff)
    _req(not missing, "E_MD5SUMS_INCOMPLETE", f"{deb['name']}: retained files without md5sum or conffile: {missing[:5]}")
    return ("\n".join(lines_out) + "\n").encode("utf-8") if lines_out else b""


def status_stanza(deb: dict, kept: list[dict], pruned_count: int, version_override: str | None = None) -> str:
    fields = dict(deb["control_fields"])
    lines = [f"Package: {deb['name']}", "Status: install ok installed"]
    for name in STATUS_COPY_FIELDS:
        if name in fields:
            value = fields[name]
            if name == "Version" and version_override is not None:
                value = version_override
            lines.append(f"{name}: {value}")
    if deb["conffiles"]:
        kept_files = {e["path"]: e for e in kept if e["type"] == "file"}
        conf_lines = []
        for c in deb["conffiles"]:
            e = kept_files.get(c.lstrip("/"))
            _req(e is not None, "E_CONFFILES", f"{deb['name']}: conffile missing from data: {c}")
            conf_lines.append(f" {c} {hashlib.md5(e['content'], usedforsecurity=False).hexdigest()}")
        lines.append("Conffiles:\n" + "\n".join(conf_lines))
    _req("Description" in fields, "E_CONTROL", f"{deb['name']}: no Description")
    lines.append(f"Description: {fields['Description']}")
    lines.append("X-Sebaverse-Builder-Authored: yes")
    if pruned_count:
        lines.append(f"X-Sebaverse-Pruned-Files: {pruned_count}")
    return "\n".join(lines) + "\n"


FAKE_STANZA = (
    "Package: sebaverse-negative-control-fake\nStatus: install ok installed\nPriority: optional\nSection: misc\n"
    "Installed-Size: 1\nMaintainer: Sebaverse negative control <noreply@invalid>\nArchitecture: amd64\n"
    "Version: 0.0.0-0\nDescription: negative control N2 stanza (no files)\nX-Sebaverse-Builder-Authored: yes\n"
)
WRONG_VERSION = "3.0.0-0+sebaverse.negative"
STATUS_VARIANTS = {
    None: None,
    "N1": ("omit", "libuuid1"),
    "N2": ("extra", None),
    "N3": ("wrong-version", "libssl3t64"),
}


def authored_static_files(probe_path: Path, authored_dir: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {
        "etc/passwd": b"root:x:0:0:root:/root:/usr/sbin/nologin\nparser:x:65532:65532:parser:/nonexistent:/usr/sbin/nologin\n",
        "etc/group": b"root:x:0:\nparser:x:65532:\n",
    }
    probe_path = Path(probe_path)
    _req(probe_path.is_file() and not probe_path.is_symlink(), "E_AUTHORED", f"probe missing: {probe_path}")
    files[PROBE_PATH] = probe_path.read_bytes()
    files[FIXTURE_PATH] = _authored_pdf(FIXTURE_TEXT)
    authored_dir = Path(authored_dir)
    if authored_dir.exists():
        _req(authored_dir.is_dir() and not authored_dir.is_symlink(), "E_AUTHORED", "authored dir invalid")
        for p in sorted(authored_dir.rglob("*")):
            rel = p.relative_to(authored_dir).as_posix()
            if p.is_symlink():
                _fail("E_AUTHORED", f"authored symlink forbidden: {rel}")
            if p.is_dir():
                continue
            _req(p.is_file(), "E_AUTHORED", f"authored non-regular file: {rel}")
            _req(_norm_member(rel, "authored") == rel and not rel.startswith("var/lib/dpkg"), "E_AUTHORED",
                 f"bad authored path {rel}")
            _req(p.stat().st_size <= MAX_AUTHORED_FILE, "E_AUTHORED", f"authored file too large: {rel}")
            _req(rel not in files, "E_AUTHORED", f"authored path collides with generated file: {rel}")
            files[rel] = p.read_bytes()
    return files


def dpkg_authored_files(debs: list[dict], pruned_by_pkg: dict[str, dict], variant: str | None = None) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    stanzas = []
    action = STATUS_VARIANTS[variant]
    for deb in debs:
        kept, pruned = retained_entries(deb, pruned_by_pkg.get(deb["name"], {}))
        files[f"var/lib/dpkg/info/{deb['name']}.list"] = dpkg_list_text(kept)
        md5 = dpkg_md5sums_text(deb, kept)
        if md5:
            files[f"var/lib/dpkg/info/{deb['name']}.md5sums"] = md5
        if action and action[0] == "omit" and deb["name"] == action[1]:
            continue
        override = WRONG_VERSION if action and action[0] == "wrong-version" and deb["name"] == action[1] else None
        stanzas.append(status_stanza(deb, kept, len(pruned), override))
    if action and action[0] == "extra":
        stanzas.append(FAKE_STANZA)
    files["var/lib/dpkg/status"] = "\n".join(stanzas).encode("utf-8")
    return files


# ---------------------------------------------------------------- planner

def _ancestors(path: str) -> list[str]:
    parts = path.split("/")
    return ["/".join(parts[:i]) for i in range(1, len(parts))]


class _FS:
    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.needed_dirs: set[str] = set()

    def add(self, entry: dict, category: str, owner: str | None = None) -> None:
        path = entry["path"]
        for anc in _ancestors(path):
            node = self.nodes.get(anc)
            _req(node is None or node["type"] == "dir", "E_PARENT_NOT_DIR",
                 f"{path}: parent {anc} is a {node['type'] if node else ''} (symlink/regular file parent forbidden)")
        existing = self.nodes.get(path)
        if existing is not None:
            if existing["type"] == "dir" and entry["type"] == "dir":
                _req(existing["mode"] == entry["mode"], "E_DIR_MODE_CONFLICT",
                     f"directory {path} has conflicting modes {oct(existing['mode'])} vs {oct(entry['mode'])}")
                if owner and owner not in existing["owners"]:
                    existing["owners"].append(owner)
                return
            _req(existing["type"] == entry["type"], "E_TYPE_CONFLICT",
                 f"{path}: type conflict {existing['type']} vs {entry['type']}")
            _fail("E_DUPLICATE_PATH", f"{path} provided twice ({existing['category']} and {category})")
        if entry["type"] != "dir":
            _req(path not in self.needed_dirs, "E_TYPE_CONFLICT", f"{path}: non-directory where a directory is needed")
        self.needed_dirs.update(_ancestors(path))
        content = entry.get("content")
        self.nodes[path] = {
            "path": path, "type": entry["type"], "mode": entry["mode"], "size": entry.get("size", 0) or 0,
            "sha256": sha256_bytes(content) if entry["type"] == "file" else None,
            "link": entry.get("link"), "content": content, "category": category,
            "owners": [owner] if owner else [],
        }

    def finish(self) -> None:
        for d in sorted(self.needed_dirs):
            if d not in self.nodes:
                self.nodes[d] = {"path": d, "type": "dir", "mode": 0o755, "size": 0, "sha256": None, "link": None,
                                 "content": None, "category": "implicit-dir", "owners": []}
        _req(len(self.nodes) <= MAX_TOTAL_ENTRIES, "E_CAP_ENTRIES", "final filesystem exceeds entry cap")


def _entry_fields(n: dict) -> dict:
    return {"path": "/" + n["path"], "type": n["type"], "mode": n["mode"], "size": n["size"] if n["type"] == "file" else 0,
            "sha256": n["sha256"], "link": n["link"]}


def fs_digest(entries: list[dict]) -> str:
    return sha256_bytes(canonical(sorted(entries, key=lambda e: e["path"])))


def plan(manifest_path: Path, debs_dir: Path, wheel_path: Path, *, variant: str | None = None,
         probe_path: Path = DEFAULT_PROBE, authored_dir: Path = DEFAULT_AUTHORED_DIR) -> dict:
    """Compute the full final filesystem (data only). Returns a dict with 'nodes' (incl. content) and a JSON 'report'."""
    manifest_path = Path(manifest_path)
    manifest = load_manifest(manifest_path)
    _req(variant in STATUS_VARIANTS, "E_VARIANT", f"unknown variant {variant}")
    specs = sorted(manifest["packages"], key=lambda p: (p["name"] != "base-files",))  # base-files first, stable
    pruned_by_pkg: dict[str, dict] = {}
    for pr in manifest.get("pruned_files", []):
        pruned_by_pkg.setdefault(pr["package"], {})[pr["path"].lstrip("/")] = pr
    debs = [read_deb(Path(debs_dir) / deb_basename(s), s) for s in specs]
    wheel = read_wheel(wheel_path, manifest["wheel"]["sha256"])
    fs = _FS()
    pruned_all: list[dict] = []
    package_counts: dict[str, int] = {}
    for deb in debs:
        kept, pruned = retained_entries(deb, pruned_by_pkg.get(deb["name"], {}))
        pruned_all.extend(pruned)
        for e in kept:
            fs.add(e, "package/" + deb["name"], owner=deb["name"])
        package_counts[deb["name"]] = len(kept)
    for e in wheel:
        fs.add(e, "wheel")
    authored = authored_static_files(probe_path, authored_dir)
    authored.update(dpkg_authored_files(debs, pruned_by_pkg, variant))
    for rel, data in sorted(authored.items()):
        fs.add({"path": rel, "type": "file", "mode": 0o644, "size": len(data), "content": data, "link": None}, "authored")
    fs.finish()
    nodes = fs.nodes
    entries = [_entry_fields(n) for n in nodes.values()]
    categorized = sorted(
        [{**_entry_fields(n), "category": n["category"].split("/")[0], "owners": sorted(n["owners"])} for n in nodes.values()],
        key=lambda e: e["path"])
    counts: dict[str, int] = {}
    for n in nodes.values():
        key = n["category"].split("/")[0]
        counts[key] = counts.get(key, 0) + 1
    report = {
        "schema": SCHEMA,
        "authority": AUTHORITY,
        "variant": variant,
        "source_date_epoch": SOURCE_DATE_EPOCH,
        "inputs": {
            "manifest_sha256": sha256_file(manifest_path),
            "debs": {s["name"]: s["sha256"] for s in specs},
            "wheel_sha256": manifest["wheel"]["sha256"],
            "probe_sha256": sha256_file(probe_path),
            "builder_sha256": sha256_file(Path(__file__)),
        },
        "counts": {"total": len(nodes), "by_category": dict(sorted(counts.items())),
                   "package_entries": dict(sorted(package_counts.items()))},
        "authored_files": {"/" + k: sha256_bytes(v) for k, v in sorted(authored.items())},
        "wheel_files": {"/" + e["path"]: sha256_bytes(e["content"]) for e in wheel},
        "pruned_files": sorted(pruned_all, key=lambda p: p["path"]),
        "maintainer_scripts_not_executed": {d["name"]: d["maintainer_scripts_not_executed"] for d in debs},
        "allowed_absolute_symlinks": {"/" + k: v for k, v in ALLOWED_ABSOLUTE_SYMLINKS.items()},
        "plan_digest": fs_digest(entries),
        "plan_category_digest": sha256_bytes(canonical(categorized)),
        "entries": categorized,
    }
    return {"nodes": nodes, "report": report, "manifest": manifest, "debs": debs, "wheel": wheel}


# ---------------------------------------------------------------- layer + OCI writers

def _tarinfo(name: str, kind: str, mode: int, size: int = 0, link: str | None = None) -> tarfile.TarInfo:
    ti = tarfile.TarInfo(name)
    ti.mtime = SOURCE_DATE_EPOCH
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    ti.mode = mode
    if kind == "file":
        ti.type = tarfile.REGTYPE
        ti.size = size
    elif kind == "dir":
        ti.type = tarfile.DIRTYPE
    else:
        ti.type = tarfile.SYMTYPE
        ti.linkname = link
    return ti


def write_layer(nodes: dict[str, dict]) -> bytes:
    """Deterministic uncompressed layer tar: sorted by path components, fixed mtime, uid/gid 0, no names."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for path in sorted(nodes, key=lambda p: p.split("/")):
            n = nodes[path]
            ti = _tarinfo(path, n["type"], n["mode"], n["size"] if n["type"] == "file" else 0, n["link"])
            tf.addfile(ti, io.BytesIO(n["content"]) if n["type"] == "file" else None)
    data = buf.getvalue()
    _req(len(data) <= MAX_LAYER_BYTES, "E_CAP_LAYER", "layer exceeds cap")
    return data


def image_config(diff_id: str) -> dict:
    return {
        "architecture": "amd64",
        "os": "linux",
        "created": CREATED,
        "config": {"User": USER_SPEC, "Env": [ENV_PATH]},
        "rootfs": {"type": "layers", "diff_ids": [diff_id]},
        "history": [{"created": CREATED, "created_by": "sebaverse parser_debian.py build-context (B1b data-only, no scripts)"}],
    }


def write_oci_archive(layer: bytes, out_path: Path) -> dict:
    diff_id = "sha256:" + sha256_bytes(layer)
    config = canonical(image_config(diff_id))
    config_digest = "sha256:" + sha256_bytes(config)
    manifest = canonical({
        "schemaVersion": 2,
        "mediaType": MT_MANIFEST,
        "config": {"mediaType": MT_CONFIG, "digest": config_digest, "size": len(config)},
        "layers": [{"mediaType": MT_LAYER, "digest": diff_id, "size": len(layer)}],
    })
    manifest_digest = "sha256:" + sha256_bytes(manifest)
    index = canonical({
        "schemaVersion": 2,
        "mediaType": MT_INDEX,
        "manifests": [{
            "mediaType": MT_MANIFEST, "digest": manifest_digest, "size": len(manifest),
            "platform": {"architecture": "amd64", "os": "linux"},
            "annotations": {"io.containerd.image.name": IMAGE_NAME, "org.opencontainers.image.ref.name": "candidate"},
        }],
    })
    docker_manifest = canonical([{
        "Config": "blobs/sha256/" + config_digest[7:],
        "RepoTags": [IMAGE_TAG],
        "Layers": ["blobs/sha256/" + diff_id[7:]],
    }])
    members = [
        ("oci-layout", canonical({"imageLayoutVersion": "1.0.0"})),
        ("index.json", index),
        ("manifest.json", docker_manifest),
    ]
    blobs = sorted({config_digest[7:]: config, manifest_digest[7:]: manifest, diff_id[7:]: layer}.items())
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out_path, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name, data in members[:3]:
            tf.addfile(_tarinfo(name, "file", 0o644, len(data)), io.BytesIO(data))
        tf.addfile(_tarinfo("blobs", "dir", 0o755))
        tf.addfile(_tarinfo("blobs/sha256", "dir", 0o755))
        for hexd, data in blobs:
            tf.addfile(_tarinfo("blobs/sha256/" + hexd, "file", 0o644, len(data)), io.BytesIO(data))
    return {"diff_id": diff_id, "config_digest": config_digest, "image_digest": manifest_digest,
            "index_digest": "sha256:" + sha256_bytes(index), "archive_sha256": sha256_file(out_path)}


def listing_from_layer(layer: bytes, label: str = "layer") -> tuple[list[dict], dict[str, dict]]:
    """Independent listing of a layer tar using the same member safety policy."""
    entries = read_tar_entries(layer, label, max_entries=MAX_TOTAL_ENTRIES, reject_pax=True)
    fs: dict[str, dict] = {}
    for e in entries:
        e = dict(e)
        e["sha256"] = sha256_bytes(e["content"]) if e["type"] == "file" else None
        fs[e["path"]] = e
    for path in fs:
        for anc in _ancestors(path):
            _req(anc in fs and fs[anc]["type"] == "dir", "E_PARENT_NOT_DIR", f"{label}: {path} parent {anc} not a directory")
    listing = [{"path": "/" + e["path"], "type": e["type"], "mode": e["mode"], "size": e["size"] if e["type"] == "file" else 0,
                "sha256": e["sha256"], "link": e["link"]} for e in fs.values()]
    return listing, fs


def _build_one(manifest: Path, debs_dir: Path, wheel: Path, out_dir: Path, variant: str | None, *, probe_path: Path,
               authored_dir: Path, archive_name: str, write_rootfs: bool) -> dict:
    p = plan(manifest, debs_dir, wheel, variant=variant, probe_path=probe_path, authored_dir=authored_dir)
    layer = write_layer(p["nodes"])
    listing, _ = listing_from_layer(layer, "written-layer")
    recomputed = fs_digest(listing)
    _req(recomputed == p["report"]["plan_digest"], "E_PLAN_DIGEST", "written layer listing differs from plan")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rootfs_sha = sha256_bytes(layer)
    if write_rootfs:
        (out_dir / "rootfs.tar").write_bytes(layer)
    ident = write_oci_archive(layer, out_dir / archive_name)
    _req("sha256:" + rootfs_sha == ident["diff_id"], "E_PLAN_DIGEST", "diff_id differs from rootfs sha256")
    return {"plan": p, "identity": ident, "rootfs_sha256": rootfs_sha, "listing_digest": recomputed}


def build_context(manifest: Path, debs_dir: Path, wheel: Path, out_dir: Path, *, probe_path: Path = DEFAULT_PROBE,
                  authored_dir: Path = DEFAULT_AUTHORED_DIR) -> dict:
    r = _build_one(manifest, debs_dir, wheel, out_dir, None, probe_path=probe_path, authored_dir=authored_dir,
                   archive_name="image.oci.tar", write_rootfs=True)
    rep = r["plan"]["report"]
    receipt = {
        "schema": SCHEMA, "authority": AUTHORITY, "command": "build-context",
        "image_executed": False, "maintainer_scripts_executed": False,
        "inputs": rep["inputs"], "source_date_epoch": SOURCE_DATE_EPOCH,
        "rootfs_tar_sha256": r["rootfs_sha256"], "diff_id": r["identity"]["diff_id"],
        "config_digest": r["identity"]["config_digest"], "image_digest": r["identity"]["image_digest"],
        "index_digest": r["identity"]["index_digest"], "oci_archive_sha256": r["identity"]["archive_sha256"],
        "plan_digest": rep["plan_digest"], "listing_digest_from_written_tar": r["listing_digest"],
        "plan_category_digest": rep["plan_category_digest"], "counts": rep["counts"],
        "pruned_files": rep["pruned_files"],
    }
    _write_json(Path(out_dir) / "build-receipt.json", receipt)
    _write_json(Path(out_dir) / "plan.json", rep)
    return receipt


def build_negative(manifest: Path, debs_dir: Path, wheel: Path, out_dir: Path, *, probe_path: Path = DEFAULT_PROBE,
                   authored_dir: Path = DEFAULT_AUTHORED_DIR) -> dict:
    """Negative-control archives (never run): N1 status omits libuuid1, N2 extra stanza, N3 wrong libssl3t64 version."""
    out = {}
    for variant in ("N1", "N2", "N3"):
        r = _build_one(manifest, debs_dir, wheel, out_dir, variant, probe_path=probe_path, authored_dir=authored_dir,
                       archive_name=f"{variant.lower()}.oci.tar", write_rootfs=False)
        out[variant] = {"archive": f"{variant.lower()}.oci.tar", "variant": STATUS_VARIANTS[variant][0],
                        "target": STATUS_VARIANTS[variant][1], **r["identity"], "plan_digest": r["plan"]["report"]["plan_digest"]}
    receipt = {"schema": SCHEMA, "authority": AUTHORITY, "command": "build-negative", "never_run": True, "variants": out}
    _write_json(Path(out_dir) / "negative-receipt.json", receipt)
    return receipt


def compare_builds(a_dir: Path, b_dir: Path, out: Path) -> dict:
    a = _load_json(Path(a_dir) / "build-receipt.json", "E_REPRO", "build A receipt")
    b = _load_json(Path(b_dir) / "build-receipt.json", "E_REPRO", "build B receipt")
    checks = {
        "rootfs_tar_sha256_equal": a.get("rootfs_tar_sha256") == b.get("rootfs_tar_sha256")
        and sha256_file(Path(a_dir) / "rootfs.tar") == sha256_file(Path(b_dir) / "rootfs.tar") == a.get("rootfs_tar_sha256"),
        "diff_id_equal": a.get("diff_id") == b.get("diff_id"),
        "image_digest_equal": a.get("image_digest") == b.get("image_digest"),
        "oci_archive_sha256_equal": sha256_file(Path(a_dir) / "image.oci.tar") == sha256_file(Path(b_dir) / "image.oci.tar"),
        "plan_digest_equal": a.get("plan_digest") == b.get("plan_digest"),
    }
    doc = {"schema": SCHEMA, "authority": AUTHORITY, "command": "compare-builds", "checks": checks,
           "image_digest": a.get("image_digest"), "diff_id": a.get("diff_id"),
           "rootfs_tar_sha256": a.get("rootfs_tar_sha256"), "reproducible": all(checks.values())}
    _write_json(out, doc)
    return doc


# ---------------------------------------------------------------- OCI archive parsing (independent)

def read_oci_archive(path: Path, want_layer: bool = True) -> dict:
    path = Path(path)
    _req(path.is_file() and not path.is_symlink(), "E_ARCHIVE", f"archive missing: {path}")
    _req(path.stat().st_size <= MAX_ARCHIVE_BYTES, "E_ARCHIVE", "archive oversized")
    archive_sha = sha256_file(path)
    small: dict[str, bytes] = {}
    sizes: dict[str, int] = {}
    layer_bytes: dict[str, bytes] = {}
    with tarfile.open(path, "r:") as tf:
        names = set()
        for idx, m in enumerate(tf):
            _req(idx < 64, "E_ARCHIVE", "too many archive members")
            name = m.name
            _req(name not in names, "E_ARCHIVE", f"duplicate member {name}")
            names.add(name)
            _req(not name.startswith("/") and ".." not in PurePosixPath(name).parts, "E_ARCHIVE", f"unsafe member {name}")
            if m.isdir():
                _req(name.rstrip("/") in ("blobs", "blobs/sha256"), "E_ARCHIVE", f"unexpected dir {name}")
                continue
            _req(m.type in (tarfile.REGTYPE, tarfile.AREGTYPE), "E_ARCHIVE", f"non-regular member {name}")
            bm = re.fullmatch(r"blobs/sha256/([0-9a-f]{64})", name)
            _req(bm is not None or name in ("oci-layout", "index.json", "manifest.json"), "E_ARCHIVE", f"unexpected member {name}")
            src = tf.extractfile(m)
            data = src.read(MAX_LAYER_BYTES + 1)
            _req(len(data) == m.size, "E_ARCHIVE", f"short member {name}")
            if bm:
                _req(sha256_bytes(data) == bm.group(1), "E_ARCHIVE", f"blob digest mismatch {name}")
            sizes[name] = len(data)
            if len(data) <= MAX_JSON:
                small[name] = data
            if want_layer and bm:
                layer_bytes[name] = data
    _req("oci-layout" in small and json.loads(small["oci-layout"]) == {"imageLayoutVersion": "1.0.0"},
         "E_ARCHIVE", "bad oci-layout")
    index_raw = small.get("index.json")
    _req(index_raw is not None, "E_ARCHIVE", "index.json missing")
    index = json.loads(index_raw)
    mans = index.get("manifests")
    _req(index.get("schemaVersion") == 2 and isinstance(mans, list) and len(mans) == 1, "E_ARCHIVE", "need exactly one manifest")
    desc = mans[0]
    _req(desc.get("platform") == {"architecture": "amd64", "os": "linux"} and desc.get("mediaType") == MT_MANIFEST,
         "E_ARCHIVE", "manifest descriptor platform/mediaType")

    def blob(d: dict) -> bytes:
        dm = DIGEST_RE.fullmatch(str(d.get("digest", "")))
        _req(dm is not None, "E_ARCHIVE", "malformed digest")
        name = "blobs/sha256/" + dm.group(1)
        _req(sizes.get(name) == d.get("size"), "E_ARCHIVE", f"descriptor size mismatch {name}")
        _req(name in small, "E_ARCHIVE", f"json blob missing/oversized {name}")
        return small[name]

    manifest_raw = blob(desc)
    manifest = json.loads(manifest_raw)
    _req(manifest.get("schemaVersion") == 2 and manifest.get("mediaType") == MT_MANIFEST, "E_ARCHIVE", "bad image manifest")
    _req(manifest.get("config", {}).get("mediaType") == MT_CONFIG, "E_ARCHIVE", "bad config media type")
    config_raw = blob(manifest["config"])
    config = json.loads(config_raw)
    layers = manifest.get("layers")
    _req(isinstance(layers, list) and len(layers) == 1, "E_CONFIG_LAYERS", "image must have exactly one layer")
    _req(layers[0].get("mediaType") == MT_LAYER, "E_CONFIG_LAYERS", "layer must be an uncompressed OCI tar")
    lm = DIGEST_RE.fullmatch(str(layers[0].get("digest", "")))
    _req(lm is not None and sizes.get("blobs/sha256/" + lm.group(1)) == layers[0].get("size"), "E_ARCHIVE", "layer descriptor")
    referenced = {"blobs/sha256/" + desc["digest"][7:], "blobs/sha256/" + manifest["config"]["digest"][7:],
                  "blobs/sha256/" + lm.group(1)}
    _req({n for n in sizes if n.startswith("blobs/")} == referenced, "E_ARCHIVE", "unreferenced or missing blobs")
    if "manifest.json" in small:
        dm_doc = json.loads(small["manifest.json"])
        _req(isinstance(dm_doc, list) and len(dm_doc) == 1
             and dm_doc[0].get("Config") == "blobs/sha256/" + manifest["config"]["digest"][7:]
             and dm_doc[0].get("Layers") == ["blobs/sha256/" + lm.group(1)], "E_ARCHIVE", "docker manifest.json inconsistent")
    return {
        "archive_sha256": archive_sha,
        "image_digest": desc["digest"],
        "index_digest": "sha256:" + sha256_bytes(index_raw),
        "config_digest": manifest["config"]["digest"],
        "layer_digest": layers[0]["digest"],
        "config": config,
        "layer": layer_bytes.get("blobs/sha256/" + lm.group(1)) if want_layer else None,
    }


def archive_identity(path: Path) -> dict:
    a = read_oci_archive(path, want_layer=False)
    return {k: a[k] for k in ("archive_sha256", "image_digest", "index_digest", "config_digest", "layer_digest")} | {
        "diff_ids": a["config"].get("rootfs", {}).get("diff_ids")}


# ---------------------------------------------------------------- inspect

def _status_packages(raw: bytes) -> list[dict]:
    out = []
    for st in parse_stanzas(raw.decode("utf-8")):
        d = dict(st)
        out.append({"name": d.get("Package"), "version": d.get("Version"), "architecture": d.get("Architecture"),
                    "status": d.get("Status")})
    return out


def inspect_archive(archive: Path, manifest_path: Path, debs_dir: Path, wheel_path: Path, *,
                    probe_path: Path = DEFAULT_PROBE, authored_dir: Path = DEFAULT_AUTHORED_DIR) -> dict:
    """Static, independent inspection of the finished archive. Collects every failure with a distinct code."""
    errors: list[tuple[str, str]] = []

    def bad(code, msg):
        if len(errors) < 500:
            errors.append((code, msg))

    a = read_oci_archive(archive, want_layer=True)
    cfg = a["config"]
    if cfg.get("architecture") != "amd64" or cfg.get("os") != "linux":
        bad("E_CONFIG_PLATFORM", "config platform must be linux/amd64")
    c = cfg.get("config", {})
    if c.get("User") != USER_SPEC:
        bad("E_CONFIG_USER", f"config User must be {USER_SPEC}, got {c.get('User')!r}")
    if set(c) - {"User", "Env"}:
        bad("E_CONFIG_KEYS", f"unexpected config keys {sorted(set(c) - {'User', 'Env'})}")
    if c.get("Env") != [ENV_PATH]:
        bad("E_CONFIG_ENV", "Env must be exactly PATH")
    layer = a["layer"]
    diff_ids = cfg.get("rootfs", {}).get("diff_ids")
    if diff_ids != ["sha256:" + sha256_bytes(layer)] or cfg.get("rootfs", {}).get("type") != "layers":
        bad("E_CONFIG_DIFFID", "config diff_ids must equal sha256 of the single uncompressed layer")
    _, layer_fs = listing_from_layer(layer, "image-layer")  # raises on setid/devices/unsafe members

    manifest = load_manifest(manifest_path)
    specs = sorted(manifest["packages"], key=lambda p: (p["name"] != "base-files",))
    pruned_by_pkg: dict[str, dict] = {}
    for pr in manifest.get("pruned_files", []):
        pruned_by_pkg.setdefault(pr["package"], {})[pr["path"].lstrip("/")] = pr
    debs = [read_deb(Path(debs_dir) / deb_basename(s), s) for s in specs]
    wheel = read_wheel(wheel_path, manifest["wheel"]["sha256"])

    accounted: dict[str, str] = {}

    def account(path: str, cat: str):
        prev = accounted.get(path)
        if prev is not None and prev != cat:
            bad("E_DOUBLE_ACCOUNTED", f"/{path} accounted as {prev} and {cat}")
        accounted.setdefault(path, cat)

    # (a) package-owned files
    package_report: dict[str, dict] = {}
    owners_in_layer: set[str] = set()
    pruned_absent = []
    for deb in debs:
        kept, pruned = retained_entries(deb, pruned_by_pkg.get(deb["name"], {}))
        mism = 0
        present = 0
        hashes = []
        for e in kept:
            got = layer_fs.get(e["path"])
            if got is None:
                bad("E_PACKAGE_FILE_MISSING", f"{deb['name']}: /{e['path']} missing from layer")
                mism += 1
                continue
            present += 1
            want_sha = sha256_bytes(e["content"]) if e["type"] == "file" else None
            if (got["type"], got["mode"], got["sha256"], got["link"]) != (e["type"], e["mode"], want_sha, e["link"]):
                bad("E_PACKAGE_FILE_MISMATCH", f"{deb['name']}: /{e['path']} differs from verified deb data")
                mism += 1
            if e["type"] != "dir":
                owners_in_layer.add(deb["name"])
            account(e["path"], "package")
            hashes.append([e["path"], e["type"], want_sha or e["link"]])
        md5_path = f"var/lib/dpkg/info/{deb['name']}.md5sums"
        md5_ok = True
        md5_entry = layer_fs.get(md5_path)
        if md5_entry is not None:
            for line in md5_entry["content"].decode("utf-8", "replace").splitlines():
                mm = re.fullmatch(r"([0-9a-f]{32}) [ *]?(.+)", line)
                tgt = layer_fs.get(mm.group(2).lstrip("/")) if mm else None
                if not mm or tgt is None or tgt["type"] != "file" or \
                        hashlib.md5(tgt["content"], usedforsecurity=False).hexdigest() != mm.group(1):
                    md5_ok = False
        if not md5_ok:
            bad("E_MD5SUMS", f"{deb['name']}: md5sums in layer do not match layer content")
        list_entry = layer_fs.get(f"var/lib/dpkg/info/{deb['name']}.list")
        if list_entry is None or list_entry["content"] != dpkg_list_text(kept):
            bad("E_DPKG_LIST", f"{deb['name']}: .list missing or differs from retained deb data")
        for p in pruned:
            if p["path"].lstrip("/") in layer_fs:
                bad("E_PRUNED_PRESENT", f"pruned file present in layer: {p['path']}")
            else:
                pruned_absent.append(p)
        package_report[deb["name"]] = {"retained_entries": len(kept), "present": present, "mismatches": mism,
                                       "md5sums_verified": md5_ok, "pruned": len(pruned),
                                       "entries_digest": sha256_bytes(canonical(hashes))}

    # (c) authored dpkg status
    status_entry = layer_fs.get("var/lib/dpkg/status")
    status_pkgs: list[dict] = []
    if status_entry is None or status_entry["type"] != "file":
        bad("E_STATUS_MISSING", "var/lib/dpkg/status missing")
    else:
        try:
            status_pkgs = _status_packages(status_entry["content"])
        except BuildError as exc:
            bad("E_STATUS_MALFORMED", str(exc))
        names = [p["name"] for p in status_pkgs]
        if len(set(names)) != len(names):
            bad("E_STATUS_DUPLICATE", "duplicate stanza")
        by_name = {p["name"]: p for p in status_pkgs}
        for s in manifest["packages"]:
            got = by_name.get(s["name"])
            if got is None:
                bad("E_STATUS_OMITTED_PACKAGE", f"status omits manifest package {s['name']}")
                continue
            if got["version"] != s["version"]:
                bad("E_STATUS_VERSION_MISMATCH", f"{s['name']}: status version {got['version']} != {s['version']}")
            if got["architecture"] != s["architecture"]:
                bad("E_STATUS_ARCH_MISMATCH", f"{s['name']}: status architecture {got['architecture']}")
            if got["status"] != "install ok installed":
                bad("E_STATUS_STATE", f"{s['name']}: status {got['status']!r}")
        extra = sorted(set(by_name) - {s["name"] for s in manifest["packages"]})
        if extra:
            bad("E_STATUS_EXTRA_PACKAGE", f"status lists unexpected packages {extra}")
        for owner in sorted(owners_in_layer - set(by_name)):
            bad("E_STATUS_OWNER_WITHOUT_STANZA", f"{owner} owns files in the layer but has no status stanza")

    # (b) authored + wheel accounting
    authored = authored_static_files(probe_path, authored_dir)
    authored.update(dpkg_authored_files(debs, pruned_by_pkg, None))
    for rel, data in sorted(authored.items()):
        got = layer_fs.get(rel)
        if got is None:
            bad("E_AUTHORED_MISSING", f"/{rel} missing")
        elif got["type"] != "file" or got["sha256"] != sha256_bytes(data) or got["mode"] != 0o644:
            bad("E_AUTHORED_HASH_MISMATCH", f"/{rel} differs from the explicit authored sha256 list")
        account(rel, "authored")
    for e in wheel:
        got = layer_fs.get(e["path"])
        if got is None:
            bad("E_WHEEL_FILE_MISSING", f"/{e['path']} missing")
        elif got["type"] != "file" or got["sha256"] != sha256_bytes(e["content"]) or got["mode"] != 0o644:
            bad("E_WHEEL_FILE_MISMATCH", f"/{e['path']} differs from RECORD-verified wheel member")
        account(e["path"], "wheel")
    children = {anc for p in layer_fs for anc in _ancestors(p)}
    for path, e in layer_fs.items():
        if path in accounted:
            continue
        if e["type"] == "dir" and e["mode"] == 0o755 and path in children:
            accounted[path] = "implicit-dir"
        else:
            bad("E_UNACCOUNTED_PATH", f"/{path} ({e['type']}) is not accounted in any category")
    cats: dict[str, list] = {}
    for path in sorted(accounted):
        if path in layer_fs:
            e = layer_fs[path]
            cats.setdefault(accounted[path], []).append([path, e["type"], e["sha256"] or e["link"]])
    codes = sorted({c for c, _ in errors})
    return {
        "schema": SCHEMA, "authority": AUTHORITY, "command": "inspect", "image_executed": False,
        "image_digest": a["image_digest"], "config_digest": a["config_digest"], "index_digest": a["index_digest"],
        "archive_sha256": a["archive_sha256"], "diff_id": "sha256:" + sha256_bytes(layer), "user": c.get("User"),
        "layer_count": 1, "layer_entries": len(layer_fs),
        "categories": {k: {"count": len(v), "digest": sha256_bytes(canonical(v))} for k, v in sorted(cats.items())},
        "packages": package_report,
        "status_packages": status_pkgs,
        "pruned_accounted_absent": sorted(pruned_absent, key=lambda p: p["path"]),
        "inputs": {"manifest_sha256": sha256_file(manifest_path), "wheel_sha256": manifest["wheel"]["sha256"],
                   "debs": {s["name"]: s["sha256"] for s in specs}, "inspector_sha256": sha256_file(Path(__file__))},
        "error_codes": codes,
        "errors": [{"code": c2, "message": m2} for c2, m2 in errors[:200]],
        "verdict": "pass" if not errors else "fail",
    }


# ---------------------------------------------------------------- syft-check

def syft_check(sbom_path: Path, manifest_path: Path, archive: Path) -> dict:
    errors: list[tuple[str, str]] = []
    ident = archive_identity(archive)
    manifest = load_manifest(manifest_path)
    sbom = _load_json(sbom_path, "E_SYFT_INPUT", "Syft SBOM")
    arts = sbom.get("artifacts")
    if not isinstance(arts, list):
        errors.append(("E_SYFT_INPUT", "artifacts must be a list"))
        arts = []
    src_meta = (sbom.get("source") or {}).get("metadata") or {}
    bound = []
    if src_meta.get("manifestDigest") == ident["image_digest"]:
        bound.append("source.metadata.manifestDigest")
    if src_meta.get("imageID") == ident["config_digest"]:
        bound.append("source.metadata.imageID")
    if not bound:
        errors.append(("E_SYFT_DIGEST_UNBOUND", "SBOM source does not carry the archive's manifest or config digest"))
    debs: dict[str, list[tuple[str, str]]] = {}
    py: list[tuple[str, str]] = []
    binaries = []
    for art in arts:
        if not isinstance(art, dict):
            errors.append(("E_SYFT_INPUT", "malformed artifact"))
            continue
        typ = art.get("type")
        name, version = str(art.get("name")), str(art.get("version"))
        if typ == "deb":
            arch = (art.get("metadata") or {}).get("architecture")
            debs.setdefault(name, []).append((version, str(arch)))
        elif typ == "python":
            py.append((name, version))
        elif typ == "binary":
            binaries.append({"name": name, "version": version})
        else:
            errors.append(("E_SYFT_TYPE_UNEXPECTED", f"unexpected artifact type {typ!r} ({name})"))
    expected = {p["name"]: (p["version"], p["architecture"]) for p in manifest["packages"]}
    for name in sorted(set(expected) - set(debs)):
        errors.append(("E_SYFT_DEB_MISSING", f"deb {name} missing from SBOM"))
    for name in sorted(set(debs) - set(expected)):
        errors.append(("E_SYFT_DEB_EXTRA", f"unexpected deb {name} in SBOM"))
    for name in sorted(set(debs) & set(expected)):
        got = debs[name]
        if len(got) != 1:
            errors.append(("E_SYFT_DEB_DUPLICATE", f"deb {name} reported {len(got)} times"))
        if any(v != expected[name][0] for v, _ in got):
            errors.append(("E_SYFT_DEB_VERSION", f"deb {name} version {[v for v, _ in got]} != {expected[name][0]}"))
        if any(a2 != expected[name][1] for _, a2 in got):
            errors.append(("E_SYFT_DEB_ARCH", f"deb {name} architecture {[a2 for _, a2 in got]} != {expected[name][1]}"))
    want_py = [(WHEEL_NAME, WHEEL_VERSION)]
    py_names = {n for n, _ in py}
    if WHEEL_NAME not in py_names:
        errors.append(("E_SYFT_PY_MISSING", "python pypdfium2 missing from SBOM"))
    if py_names - {WHEEL_NAME}:
        errors.append(("E_SYFT_PY_EXTRA", f"unexpected python artifacts {sorted(py_names - {WHEEL_NAME})}"))
    if WHEEL_NAME in py_names and sorted(p for p in py if p[0] == WHEEL_NAME) != want_py:
        errors.append(("E_SYFT_PY_VERSION", f"python pypdfium2 entries {[p for p in py if p[0] == WHEEL_NAME]}"))
    codes = sorted({c for c, _ in errors})
    return {
        "schema": SCHEMA, "authority": AUTHORITY, "command": "syft-check",
        "image_digest": ident["image_digest"], "archive_sha256": ident["archive_sha256"], "bound_by": bound,
        "sbom_sha256": sha256_file(sbom_path), "deb_count": sum(len(v) for v in debs.values()),
        "python": sorted(py), "binary_artifacts_recorded_not_gated": binaries,
        "error_codes": codes, "errors": [{"code": c2, "message": m2} for c2, m2 in errors[:200]],
        "verdict": "pass" if not errors else "fail",
    }


# ---------------------------------------------------------------- components

def components_check(archive: Path, review_path: Path = COMPONENT_REVIEW, repo_root: Path = ROOT) -> dict:
    a = read_oci_archive(archive, want_layer=True)
    _, fs = listing_from_layer(a["layer"], "image-layer")
    review = _load_json(review_path, "E_COMPONENTS_INPUT", "component-review.json")
    root = review.get("wheel_notice_root", "")
    recorded = review.get("wheel_notice_files_sha256") or {}
    base = f"{WHEEL_INSTALL_DIR}/{root}"
    layer_hashes = {e["sha256"] for e in fs.values() if e["type"] == "file"}
    results, incomplete = [], []
    for comp in review.get("component_inventory", []):
        for np in comp.get("notice_paths", []):
            rec = {"component": comp.get("name"), "notice_path": np}
            if np.startswith("BUILD_LICENSES/"):
                e = fs.get(base + np)
                rec["layer_path"] = "/" + base + np
                rec["present"] = e is not None and e["type"] == "file"
                rec["sha256"] = e["sha256"] if rec["present"] else None
                rec["recorded_sha256"] = recorded.get(np)
                rec["ok"] = rec["present"] and (np not in recorded or recorded[np] == rec["sha256"])
            else:
                src = Path(repo_root) / np
                want = sha256_file(src) if src.is_file() else None
                rec["repo_sha256"] = want
                rec["present"] = want is not None and want in layer_hashes
                rec["ok"] = rec["present"]
                rec["note"] = "repository notice; must be shipped in the image as an authored file with the same sha256"
            results.append(rec)
            if not rec["ok"]:
                incomplete.append(rec)
    recorded_results = []
    for np, want in sorted(recorded.items()):
        e = fs.get(base + np)
        ok = e is not None and e["type"] == "file" and e["sha256"] == want
        recorded_results.append({"notice_path": np, "ok": ok})
        if not ok:
            incomplete.append({"notice_path": np, "reason": "recorded wheel notice missing or hash differs"})
    return {
        "schema": SCHEMA, "authority": AUTHORITY, "command": "components",
        "image_digest": a["image_digest"], "archive_sha256": a["archive_sha256"],
        "review_sha256": sha256_file(review_path), "components": results,
        "recorded_wheel_notices": recorded_results, "incomplete": incomplete,
        "verdict": "pass" if not incomplete and results else "fail",
    }


# ---------------------------------------------------------------- scan summary + gate

def _grype_source_target(cves: Path):
    """Grype's own record of what it scanned, if present (None when absent; the gate then relies on the ordered chain)."""
    try:
        src = (json.loads(Path(cves).read_text(encoding="utf-8")).get("source") or {})
    except (OSError, ValueError):
        return None
    tgt = src.get("target")
    return tgt if isinstance(tgt, dict) else None


def summarize_scan(sbom: Path, cves: Path, archive: Path, out: Path, inspection: Path, manifest_path: Path,
                   kev_bytes: bytes | None = None, kev_fetched_at: str | None = None,
                   now: datetime | None = None, kev_pin=None) -> dict:
    """Wrap scanner_alpine.summarize_scan UNCHANGED (its standard critical/high/unknown/KEV thresholds) for this image."""
    ident = archive_identity(archive)
    insp = _load_json(inspection, "E_SCAN_INPUT", "inspection")
    insp_ok = insp.get("verdict") == "pass" and insp.get("image_digest") == ident["image_digest"]
    sbom_doc = _load_json(sbom, "E_SCAN_INPUT", "SBOM")
    src_meta = (sbom_doc.get("source") or {}).get("metadata") or {}
    sbom_bound = src_meta.get("manifestDigest") == ident["image_digest"] or src_meta.get("imageID") == ident["config_digest"]
    adapter = Path(out).with_name("scan-inspection-adapter.json")
    _write_json(adapter, {
        "note": "Compatibility keys for the unchanged scanner_alpine.summarize_scan; both mirror the parser inspection "
                "verdict for this exact image digest (no APK layer exists in this image).",
        "apk_layer_verified": bool(insp_ok and sbom_bound),
        "merged_permissions_verified": bool(insp_ok and sbom_bound),
        "image_digest": ident["image_digest"],
    })
    summary = scanner_alpine.summarize_scan(sbom, cves, out, kev_bytes=kev_bytes, kev_fetched_at=kev_fetched_at, now=now,
                                            inspection_path=adapter,
                                            manifest=load_manifest(manifest_path), embedded_path=None,
                                            kev_pin=kev_pin)
    summary.update({
        "summarizer": "tools/proofs/scanner_alpine.py summarize_scan (unchanged thresholds)",
        "summarizer_sha256": sha256_file(Path(scanner_alpine.__file__)),
        "wrapper_authority": AUTHORITY,
        "authority": AUTHORITY,
        "scanner_summary_authority_field_original": "AUTH-034 (scanner_alpine constant, not this run's authority)",
        "qualification_note": "Not a qualification. This summary reports vulnerability-match counts for the parser candidate "
                              "image only; wording inherited from scanner_alpine about the scanner image does not apply.",
        "image_digest": ident["image_digest"], "archive_sha256": ident["archive_sha256"],
        "sbom_bound_to_archive": sbom_bound, "inspection_sha256": sha256_file(inspection),
        "sbom_sha256": sha256_file(sbom), "cves_sha256": sha256_file(cves),
        "grype_source_target": _grype_source_target(cves),
    })
    _write_json(out, summary)
    return summary


def _kev_problem(summary: dict, scan_summary: Path, now: datetime | None, kev_pin=None) -> str | None:
    """None when the summary's KEV provenance verifies against the saved kev.json and the required
    reviewed KEV pin, and its kev_matches is recomputed from the scanned findings' ids; otherwise the
    reason (fail closed; a missing pin reports kev_pin_missing)."""
    try:
        kev_pin = kp.load_kev_pin(kev_pin)
        cves_path = Path(str(summary.get("cves_path")))
        if not cves_path.is_file():
            cves_path = Path(scan_summary).with_name(cves_path.name)
        raw = cves_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != summary.get("cves_sha256"):
            return "KEV check: Grype report differs from the one the scan summary was computed from"
        matches = json.loads(raw).get("matches")
        if not isinstance(matches, list):
            return "KEV check: Grype report matches must be a list"
        kp.require_kev_for_gate(summary, Path(scan_summary).with_name(kp.RAW_NAME),
                                scanned_id_groups=scanner_alpine.match_id_groups(matches),
                                max_age_days=scanner_alpine.KEV_MAX_AGE_DAYS, pin=kev_pin, now=now)
    except (ValueError, OSError, AttributeError, TypeError, RecursionError) as exc:
        return f"KEV provenance not verified: {exc}"
    return None


def scan_gate(archive: Path, inspection: Path, syft: Path, components: Path, scan_summary: Path,
              now: datetime | None = None, kev_pin=None) -> dict:
    """Fail closed unless I, C, K, G all pass and all carry the archive's image digest.
    `kev_pin` (path, mapping or KevPin) is required for the KEV check; without it the gate refuses."""
    ident = archive_identity(archive)
    problems: list[str] = []
    docs = {}
    for label, path in (("inspection", inspection), ("syft_check", syft), ("components", components),
                        ("scan_summary", scan_summary)):
        try:
            docs[label] = _load_json(path, "E_GATE_INPUT", label)
        except BuildError as exc:
            problems.append(str(exc))
            docs[label] = {}
    digests_match = all(d.get("image_digest") == ident["image_digest"] and d.get("archive_sha256") == ident["archive_sha256"]
                        for d in docs.values())
    if not digests_match:
        problems.append("an input is missing, stale or bound to a different image digest/archive")
    g = docs["scan_summary"]
    sbom_chain = bool(docs["syft_check"].get("sbom_sha256")) and docs["syft_check"].get("sbom_sha256") == g.get("sbom_sha256")
    if not sbom_chain:
        problems.append("syft-check SBOM hash differs from the SBOM the scan summary was computed from")
    gsrc = g.get("grype_source_target")
    grype_bound = (isinstance(gsrc, dict) and (gsrc.get("manifestDigest") == ident["image_digest"]
                                                                or gsrc.get("imageID") == ident["config_digest"]))
    if not grype_bound:
        problems.append("Grype report source target is bound to a different image")
    sev = g.get("by_severity") if isinstance(g.get("by_severity"), dict) else {}
    scan_pass = (
        g.get("security_clearance_verdict") == "CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV"
        and g.get("pipeline_verdict") == "VERIFIED_PASS"
        and sev.get("critical") == 0 and sev.get("high") == 0 and sev.get("unknown") == 0
        and g.get("kev_matches") == 0 and g.get("ignored_matches") == 0
        and g.get("sbom_bound_to_archive") is True
        and sbom_chain and grype_bound
    )
    kev_problem = _kev_problem(g, scan_summary, now, kev_pin)
    if kev_problem:
        problems.append(kev_problem)
    flags = {
        "kev_provenance_verified": kev_problem is None,
        "inspection_pass": docs["inspection"].get("verdict") == "pass" and docs["inspection"].get("error_codes") == [],
        "syft_check_pass": docs["syft_check"].get("verdict") == "pass" and docs["syft_check"].get("error_codes") == [],
        "components_pass": docs["components"].get("verdict") == "pass" and docs["components"].get("incomplete") == [],
        "scan_pass": scan_pass,
        "digests_match": digests_match,
    }
    for k, v in flags.items():
        if not v:
            problems.append(f"{k} is false")
    gate = {
        "schema": SCHEMA, "authority": AUTHORITY, "command": "scan-gate",
        "image_digest": ident["image_digest"], "config_digest": ident["config_digest"],
        "archive_sha256": ident["archive_sha256"], "diff_ids": ident["diff_ids"],
        **flags,
        "input_sha256": {k: (sha256_file(p) if Path(p).is_file() else None) for k, p in
                         (("inspection", inspection), ("syft_check", syft), ("components", components),
                          ("scan_summary", scan_summary))},
        "threshold_source": "scanner_alpine.summarize_scan (unchanged); the gate defines no threshold of its own",
        "problems": problems,
        "verdict": "pass" if all(flags.values()) and not problems else "fail",
    }
    return gate


def _valid_gate(gate_path: Path, archive: Path) -> dict:
    gate = _load_json(gate_path, "E_GATE_INVALID", "gate.json")
    ident = archive_identity(archive)
    ok = (
        gate.get("schema") == SCHEMA and gate.get("verdict") == "pass" and gate.get("problems") == []
        and all(gate.get(k) is True for k in ("inspection_pass", "syft_check_pass", "components_pass", "scan_pass",
                                              "digests_match", "kev_provenance_verified"))
        and gate.get("image_digest") == ident["image_digest"] and gate.get("archive_sha256") == ident["archive_sha256"]
        and gate.get("config_digest") == ident["config_digest"] and gate.get("diff_ids") == ident["diff_ids"]
    )
    _req(ok, "E_GATE_INVALID", "gate.json missing, failing, or bound to a different archive/image")
    return {"gate": gate, "identity": ident}


# ---------------------------------------------------------------- docker (no container creation outside run_candidate)

_DOCKER_CLI_ALLOWED = {"load", "image", "rm", "ps", "version"}


def _docker_cli(cmd, **kw):
    """subprocess.run for non-executing docker commands only (load / image inspect / rm / ps / version)."""
    if not (isinstance(cmd, list) and len(cmd) >= 2 and cmd[0] == "docker" and cmd[1] in _DOCKER_CLI_ALLOWED):
        raise PermissionError(f"_docker_cli refuses {cmd[:2] if isinstance(cmd, list) else cmd!r}")
    if cmd[1] == "image" and (len(cmd) < 3 or cmd[2] != "inspect"):
        raise PermissionError("_docker_cli only allows 'docker image inspect'")
    return subprocess.run(cmd, **kw)


def docker_identity(image: str, ident: dict, cli=_docker_cli) -> dict:
    """Compare docker's view of `image` to the archive identity. Documented comparison:
    - RootFS.Layers must equal the archive config's rootfs.diff_ids exactly;
    - Architecture/Os must be amd64/linux and Config.User 65532:65532;
    - Id must equal either the archive config digest (classic graph-driver store: image ID = config digest) or the
      archive image manifest digest (containerd image store: ID = target manifest digest). Anything else fails closed.
    """
    proc = cli(["docker", "image", "inspect", image], capture_output=True, text=True, timeout=60)
    _req(proc.returncode == 0, "E_DOCKER_INSPECT", "docker image inspect failed")
    try:
        doc = json.loads(_text(proc.stdout))
    except ValueError:
        _fail("E_DOCKER_INSPECT", "docker image inspect output not JSON")
    _req(isinstance(doc, list) and len(doc) == 1 and isinstance(doc[0], dict), "E_DOCKER_INSPECT", "unexpected inspect shape")
    d = doc[0]
    image_id = d.get("Id")
    layers = (d.get("RootFS") or {}).get("Layers")
    matched = "config_digest" if image_id == ident["config_digest"] else (
        "image_manifest_digest" if image_id == ident["image_digest"] else None)
    checks = {
        "rootfs_layers_equal_diff_ids": layers == ident["diff_ids"],
        "platform": d.get("Architecture") == "amd64" and d.get("Os") == "linux",
        "user": (d.get("Config") or {}).get("User") == USER_SPEC,
        "id_tied_to_archive": matched is not None,
    }
    return {"image_id": image_id, "id_matched": matched, "rootfs_layers": layers, "repo_tags": d.get("RepoTags"),
            "checks": checks, "identity_match": all(checks.values())}


def load_verify(archive: Path, gate_path: Path, cli=_docker_cli) -> dict:
    v = _valid_gate(gate_path, archive)
    proc = cli(["docker", "load", "-i", str(archive)], capture_output=True, text=True, timeout=300)
    _req(proc.returncode == 0, "E_DOCKER_LOAD", "docker load failed")
    out = _text(proc.stdout)
    m = re.search(r"Loaded image(?: ID)?: (\S+)", out)
    _req(m is not None, "E_DOCKER_LOAD", "docker load output not understood")
    ref = m.group(1)
    ident = docker_identity(ref, v["identity"], cli=cli)
    return {"schema": SCHEMA, "authority": AUTHORITY, "command": "load-verify", "container_created": False,
            "loaded_reference": ref, "load_stdout": out[:4096], **ident,
            "image_digest": v["identity"]["image_digest"], "archive_sha256": v["identity"]["archive_sha256"],
            "verdict": "pass" if ident["identity_match"] else "fail"}


# ---------------------------------------------------------------- run_candidate (the ONLY container execution path)

DOCKER_RUN_RESTRICTIONS = (
    "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
    "--user", USER_SPEC, "--pids-limit", "64", "--memory", "512m", "--memory-swap", "512m", "--cpus", "1",
    "--ulimit", "nofile=64:64", "--ulimit", "core=0", "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
)
PROBE_ENV = ("-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONHASHSEED=0")


def p3_code() -> str:
    return (
        "import importlib, json\n"
        f"mods = {list(P3_MODULES)!r}\n"
        f"pruned = {list(PRUNED_MODULES)!r}\n"
        "failed = []\n"
        "for m in mods:\n"
        "    try:\n"
        "        importlib.import_module(m)\n"
        "    except Exception as exc:\n"
        "        failed.append([m, type(exc).__name__])\n"
        "importable = []\n"
        "for m in pruned:\n"
        "    try:\n"
        "        importlib.import_module(m)\n"
        "        importable.append(m)\n"
        "    except ImportError:\n"
        "        pass\n"
        "ok = not failed and not importable\n"
        "print(json.dumps({'probe': 'P3', 'ok': ok, 'imported': len(mods) - len(failed), 'failed': failed, "
        "'pruned_importable': importable}, sort_keys=True))\n"
        "raise SystemExit(0 if ok else 1)\n"
    )


def probes() -> list[dict]:
    return [
        {"id": "P1", "entrypoint": "/lib64/ld-linux-x86-64.so.2", "args": ["--list", "/usr/bin/python3.13"]},
        {"id": "P2", "entrypoint": "/usr/bin/python3.13", "args": ["--version"]},
        {"id": "P3", "entrypoint": "/usr/bin/python3.13", "args": ["-I", "-c", p3_code()]},
        {"id": "P4", "entrypoint": "/usr/bin/python3.13", "args": ["-I", "/" + PROBE_PATH]},
    ]


def _last_json(text: str) -> dict | None:
    for line in reversed(text.strip().splitlines()):
        try:
            v = json.loads(line)
            return v if isinstance(v, dict) else None
        except ValueError:
            continue
    return None


def probe_ok(pid: str, res: dict) -> bool:
    if res.get("exit_code") != 0 or res.get("timed_out") or res.get("truncated"):
        return False
    out = res.get("stdout", "")
    if pid == "P1":
        return "libc.so.6 =>" in out and "not found" not in out + res.get("stderr", "")
    if pid == "P2":
        return (out + res.get("stderr", "")).strip().startswith("Python 3.13.5")
    doc = _last_json(out)
    if pid == "P3":
        return bool(doc and doc.get("probe") == "P3" and doc.get("ok") is True and doc.get("failed") == []
                    and doc.get("pruned_importable") == [])
    if pid == "P4":
        return bool(doc and doc.get("probe") == "P4" and doc.get("ok") is True and doc.get("pages") == 1
                    and doc.get("text_contains_fixture") is True)
    return False


def _probe_argv(image: str, name: str, probe: dict) -> list[str]:
    return ["docker", "run", "--rm", "--pull", "never", "--name", name, *DOCKER_RUN_RESTRICTIONS, "--entrypoint", probe["entrypoint"],
            *PROBE_ENV, image, *probe["args"]]


class _RunAuthorization:
    """Created only inside run_candidate after gate + identity verification."""

    __slots__ = ("image_digest",)

    def __init__(self, image_digest: str):
        self.image_digest = image_digest


def _capped_exec(argv: list[str], auth: _RunAuthorization, timeout: float = PROBE_TIMEOUT, cap: int = OUTPUT_CAP) -> dict:
    """Run one restricted `docker run` with timeout and per-stream output cap (kill beyond cap)."""
    if not isinstance(auth, _RunAuthorization) or argv[:2] != ["docker", "run"]:
        raise PermissionError("_capped_exec requires a run authorization and a docker run argv")
    start = time.monotonic()
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    bufs = {"stdout": bytearray(), "stderr": bytearray()}
    over = {"stdout": False, "stderr": False}

    def pump(stream, key):
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            room = cap - len(bufs[key])
            if room > 0:
                bufs[key] += chunk[:room]
            if len(chunk) > room:
                over[key] = True
                try:
                    proc.kill()
                except OSError:
                    pass

    threads = [threading.Thread(target=pump, args=(proc.stdout, "stdout"), daemon=True),
               threading.Thread(target=pump, args=(proc.stderr, "stderr"), daemon=True)]
    for t in threads:
        t.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        proc.wait(timeout=30)
    for t in threads:
        t.join(timeout=10)
    return {"exit_code": None if timed_out else proc.returncode, "timed_out": timed_out,
            "truncated": over["stdout"] or over["stderr"],
            "stdout": bytes(bufs["stdout"]).decode("utf-8", "replace"),
            "stderr": bytes(bufs["stderr"]).decode("utf-8", "replace"),
            "duration_seconds": round(time.monotonic() - start, 3)}


def run_candidate(image: str, gate_path: Path, archive: Path, out_dir: Path, *, executor=None, cli=_docker_cli,
                  sleep=None, monotonic=None) -> dict:
    """THE ONLY function that may run the candidate. Refuses (executor never called) unless a passing gate.json binds
    the same image digest and docker's loaded identity matches the archive. P1..P4 in order; stop at first failure."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    v = _valid_gate(gate_path, archive)  # raises E_GATE_INVALID
    ident = docker_identity(image, v["identity"], cli=cli)
    _req(ident["identity_match"], "E_IDENTITY_MISMATCH", "loaded image identity does not match the gated archive")
    _req(image == ident["image_id"], "E_IDENTITY_MISMATCH", "run-candidate --image must be the verified image ID")
    auth = _RunAuthorization(v["identity"]["image_digest"])
    execute = executor or _capped_exec
    results: list[dict] = []
    names: list[str] = []
    remaining: list[str] = ["unchecked"]
    error = None
    try:
        for probe in probes():
            name = f"{CONTAINER_PREFIX}{probe['id'].lower()}-{uuid.uuid4().hex[:8]}"
            names.append(name)
            argv = _probe_argv(image, name, probe)
            try:
                res = execute(argv, auth)
            except BaseException:
                _force_remove(cli, name)
                raise
            if res.get("timed_out") or res.get("truncated"):
                _settle(cli, [name], f"name=^/{name}$", sleep=sleep, monotonic=monotonic)
            else:
                _force_remove(cli, name)
            ok = probe_ok(probe["id"], res)
            results.append({"probe": probe["id"], "container_name": name, "argv": argv, "exit_code": res.get("exit_code"),
                            "timed_out": res.get("timed_out"), "truncated": res.get("truncated"),
                            "stdout": str(res.get("stdout", ""))[:OUTPUT_CAP], "stderr": str(res.get("stderr", ""))[:OUTPUT_CAP],
                            "duration_seconds": res.get("duration_seconds"), "ok": ok})
            if not ok:
                break
        _settle(cli, names, f"name=^/{CONTAINER_PREFIX}", sleep=sleep, monotonic=monotonic)
        remaining = docker_ps_all(cli)
    except BaseException as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        passed = (error is None and len(results) == 4 and all(r["ok"] for r in results) and remaining == [])
        receipt = {
            "schema": SCHEMA, "authority": AUTHORITY, "command": "run-candidate",
            "image": image, "image_digest": v["identity"]["image_digest"],
            "archive_sha256": v["identity"]["archive_sha256"], "gate_sha256": sha256_file(gate_path),
            "identity": ident, "probes": results, "stopped_at_first_failure": True, "retries": 0,
            "containers_remaining_after_run": remaining, "error": error,
            "all_probes_passed": passed,
            "qualification_note": "Bounded candidate-run evidence on one authored synthetic PDF only; not parser "
                                  "qualification, fidelity evidence or activation.",
        }
        _write_json(out_dir / "run-receipt.json", receipt)
    return receipt


# ---------------------------------------------------------------- fetch-verify

def _default_opener(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - https enforced by caller


def https_get(url: str, max_bytes: int, timeout: float = 60, opener=None) -> bytes:
    _req(isinstance(url, str) and url.startswith("https://"), "E_FETCH", f"https only: {url!r}")
    opener = opener or _default_opener
    with opener(url, timeout) as resp:
        data = resp.read(max_bytes + 1)
    _req(len(data) <= max_bytes, "E_FETCH", f"response exceeds cap {max_bytes}: {url}")
    return data


def fetch_verify(manifest_path: Path, out_dir: Path, opener=None) -> dict:
    manifest = load_manifest(manifest_path)
    out_dir = Path(out_dir)
    debs_dir = out_dir / "debs"
    debs_dir.mkdir(parents=True, exist_ok=True)
    got = []
    for spec in manifest["packages"]:
        url = spec["base_url"] + spec["filename"]
        data = https_get(url, spec["size"], 60, opener)
        _req(len(data) == spec["size"], "E_INPUT_SIZE", f"size mismatch: {url}")
        _req(sha256_bytes(data) == spec["sha256"], "E_INPUT_HASH", f"sha256 mismatch: {url}")
        tmp = debs_dir / (deb_basename(spec) + ".partial")
        tmp.write_bytes(data)
        os.replace(tmp, debs_dir / deb_basename(spec))
        got.append({"name": spec["name"], "url": url, "size": len(data), "sha256": spec["sha256"]})
    w = manifest["wheel"]
    meta = json.loads(https_get(PYPI_JSON, MAX_JSON, 60, opener))
    urls = meta.get("urls") if isinstance(meta, dict) else None
    _req(isinstance(urls, list), "E_FETCH", "PyPI JSON lacks urls[]")
    match = [u for u in urls if isinstance(u, dict) and u.get("filename") == w["filename"]
             and (u.get("digests") or {}).get("sha256") == w["sha256"]]
    _req(len(match) == 1, "E_WHEEL_UNRESOLVED", "PyPI urls[] has no single entry matching the pinned filename and sha256")
    wurl = match[0].get("url", "")
    _req(wurl.startswith("https://files.pythonhosted.org/"), "E_FETCH", f"unexpected wheel host: {wurl}")
    wdata = https_get(wurl, MAX_WHEEL_BYTES, 120, opener)
    _req(sha256_bytes(wdata) == w["sha256"], "E_INPUT_HASH", "wheel sha256 mismatch")
    tmp = out_dir / (w["filename"] + ".partial")
    tmp.write_bytes(wdata)
    os.replace(tmp, out_dir / w["filename"])
    receipt = {"schema": SCHEMA, "authority": AUTHORITY, "command": "fetch-verify",
               "created_at_utc": datetime.now(timezone.utc).isoformat(),
               "manifest_sha256": sha256_file(manifest_path), "debs": got,
               "wheel": {"filename": w["filename"], "url": wurl, "sha256": w["sha256"], "size": len(wdata)},
               "nothing_executed": True}
    _write_json(out_dir / "fetch-receipt.json", receipt)
    return receipt


# ---------------------------------------------------------------- CLI

def _expect(doc: dict, expect_code: str | None) -> int:
    if expect_code is None:
        return 0 if doc.get("verdict") == "pass" else 3
    return 0 if doc.get("verdict") == "fail" and expect_code in doc.get("error_codes", []) else 4


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AUTH-038 P2-2 B1b parser image builder, inspector and gated runner.")
    sub = ap.add_subparsers(dest="command", required=True)

    def common(p, archive=False):
        p.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
        p.add_argument("--debs-dir", type=Path, required=True)
        p.add_argument("--wheel", type=Path, required=True)
        if archive:
            p.add_argument("--archive", type=Path, required=True)

    p = sub.add_parser("fetch-verify")
    p.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    p.add_argument("--out-dir", type=Path, required=True)
    p = sub.add_parser("plan")
    common(p)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("build-context")
    common(p)
    p.add_argument("--out-dir", type=Path, required=True)
    p = sub.add_parser("build-negative")
    common(p)
    p.add_argument("--out-dir", type=Path, required=True)
    p = sub.add_parser("compare-builds")
    p.add_argument("--a", type=Path, required=True)
    p.add_argument("--b", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("inspect")
    common(p, archive=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--expect-fail-code", default=None)
    p = sub.add_parser("syft-check")
    p.add_argument("--sbom", type=Path, required=True)
    p.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--expect-fail-code", default=None)
    p = sub.add_parser("components")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("summarize-scan")
    p.add_argument("--sbom", type=Path, required=True)
    p.add_argument("--cves", type=Path, required=True)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--inspection", type=Path, required=True)
    p.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--kev-pin", type=Path, default=None, help="Reviewed KEV pin; required (refuses with kev_pin_missing).")
    p.add_argument("--kev-json", type=Path, default=None,
                   help="Committed KEV catalog bytes that hash to the pin; required (kev_bytes_missing); never downloaded.")
    p = sub.add_parser("scan-gate")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--inspection", type=Path, required=True)
    p.add_argument("--syft-check", type=Path, required=True)
    p.add_argument("--components", type=Path, required=True)
    p.add_argument("--scan-summary", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--kev-pin", type=Path, default=None, help="Reviewed KEV pin; required (gate fails with kev_pin_missing).")
    p = sub.add_parser("load-verify")
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--gate", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("run-candidate")
    p.add_argument("--image", required=True)
    p.add_argument("--gate", type=Path, required=True)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    cmd = args.command
    if cmd == "fetch-verify":
        doc = fetch_verify(args.manifest, args.out_dir)
        rc = 0
    elif cmd == "plan":
        doc = plan(args.manifest, args.debs_dir, args.wheel)["report"]
        _write_json(args.out, doc)
        doc = {k: doc[k] for k in ("plan_digest", "plan_category_digest", "counts", "pruned_files")}
        rc = 0
    elif cmd == "build-context":
        doc, rc = build_context(args.manifest, args.debs_dir, args.wheel, args.out_dir), 0
    elif cmd == "build-negative":
        doc, rc = build_negative(args.manifest, args.debs_dir, args.wheel, args.out_dir), 0
    elif cmd == "compare-builds":
        doc = compare_builds(args.a, args.b, args.out)
        rc = 0 if doc["reproducible"] else 3
    elif cmd == "inspect":
        try:
            doc = inspect_archive(args.archive, args.manifest, args.debs_dir, args.wheel)
        except BuildError as exc:
            doc = {"schema": SCHEMA, "command": "inspect", "verdict": "fail", "error_codes": [exc.code],
                   "errors": [{"code": exc.code, "message": str(exc)}], "image_digest": None}
        _write_json(args.out, doc)
        rc = _expect(doc, args.expect_fail_code)
        doc = {k: doc.get(k) for k in ("verdict", "error_codes", "image_digest", "categories")}
    elif cmd == "syft-check":
        try:
            doc = syft_check(args.sbom, args.manifest, args.archive)
        except BuildError as exc:
            doc = {"schema": SCHEMA, "command": "syft-check", "verdict": "fail", "error_codes": [exc.code],
                   "errors": [{"code": exc.code, "message": str(exc)}], "image_digest": None}
        _write_json(args.out, doc)
        rc = _expect(doc, args.expect_fail_code)
    elif cmd == "components":
        doc = components_check(args.archive)
        _write_json(args.out, doc)
        rc = 0 if doc["verdict"] == "pass" else 3
    elif cmd == "summarize-scan":
        doc = summarize_scan(args.sbom, args.cves, args.archive, args.out, args.inspection, args.manifest,
                             kev_bytes=args.kev_json, kev_pin=args.kev_pin)
        rc = 0
    elif cmd == "scan-gate":
        doc = scan_gate(args.archive, args.inspection, args.syft_check, args.components, args.scan_summary,
                        kev_pin=args.kev_pin)
        _write_json(args.out, doc)
        rc = 0 if doc["verdict"] == "pass" else 3
    elif cmd == "load-verify":
        doc = load_verify(args.archive, args.gate)
        _write_json(args.out, doc)
        rc = 0 if doc["verdict"] == "pass" else 3
    else:  # run-candidate
        doc = run_candidate(args.image, args.gate, args.archive, args.out_dir)
        rc = 0 if doc["all_probes_passed"] else 3
    print(json.dumps(doc, indent=2, sort_keys=True)[:20000])
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
