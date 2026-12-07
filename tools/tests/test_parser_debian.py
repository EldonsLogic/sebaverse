"""AUTH-038 P2-2 offline unit tests for tools/proofs/parser_debian.py.

All .deb files and wheels are synthetic and generated in memory. No network (sockets are patched to fail), no docker,
no container, nothing from a real .deb or wheel is executed. Only manifest.json and the P2-1 manifest are read for the
separate manifest-consistency test.
"""

from __future__ import annotations

import ast
import base64
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import io
import json
import lzma
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "tools/proofs/parser_debian.py"
WORKFLOW = ROOT / ".github/workflows/parser-p2-2-run.yml"
MANIFEST = ROOT / "workers/parser/image/manifest.json"
P21_MANIFEST = ROOT / "development/evidence/parser-p2-1-manifest-2026-12-06.json"
NOTICES_MODULES = ROOT / "development/evidence/parser-p2-1-notices-modules-2026-12-06.json"

KEV_URL = "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json"

_kev_fx_spec = importlib.util.spec_from_file_location("kev_pin_fixture", ROOT / "tools" / "tests" / "kev_pin_fixture.py")
kev_fx = importlib.util.module_from_spec(_kev_fx_spec)
_kev_fx_spec.loader.exec_module(kev_fx)


def synthetic_kev(extra=(), n=600, released_days_ago=1, fetched_days_ago=0):
    """Offline synthetic KEV catalog (>= min_count ids) as (bytes, fetched_at) kwargs for summarize_scan."""
    now = datetime.now(timezone.utc)
    ids = [f"CVE-2025-{1000 + i}" for i in range(n)] + list(extra)
    doc = {"catalogVersion": "2026.12.05", "dateReleased": (now - timedelta(days=released_days_ago)).isoformat(),
           "count": len(ids), "vulnerabilities": [{"cveID": i} for i in ids]}
    raw = json.dumps(doc).encode()
    pin = kev_fx.synthetic_pin(raw, now=now)
    pinned = next(s["fetched_at"] for s in pin["sources"] if s["final_url"].startswith("https://raw.githubusercontent.com/"))
    # A1: pinned bytes carry the pin's own retrieval time; any other value is refused (kev_fetched_at_mismatch).
    fetched = pinned if not fetched_days_ago else (now - timedelta(days=fetched_days_ago)).isoformat()
    return {"kev_bytes": raw, "kev_fetched_at": fetched, "kev_pin": pin}


def _no_network(*_a, **_k):
    raise OSError("network disabled in tests")


def load_helper():
    spec = importlib.util.spec_from_file_location("parser_debian_under_test", HELPER)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(subprocess, "Popen") as popen, mock.patch.object(subprocess, "run") as run:
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        popen.assert_not_called()
        run.assert_not_called()
    return module


P = load_helper()


# ---------------------------------------------------------------- synthetic builders

def _ti(name, kind="file", mode=0o644, data=b"", link="", uid=0, gid=0, ttype=None):
    ti = tarfile.TarInfo(name)
    ti.mode, ti.uid, ti.gid, ti.mtime = mode, uid, gid, 1
    ti.uname = ti.gname = "root"
    if ttype is not None:
        ti.type = ttype
    elif kind == "file":
        ti.type, ti.size = tarfile.REGTYPE, len(data)
    elif kind == "dir":
        ti.type = tarfile.DIRTYPE
    elif kind == "symlink":
        ti.type, ti.linkname = tarfile.SYMTYPE, link
    elif kind == "hardlink":
        ti.type, ti.linkname = tarfile.LNKTYPE, link
    return ti


def make_tar(members) -> bytes:
    """members: list of dicts(name, kind, mode, data, link, uid, gid, ttype)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tf:
        for m in members:
            data = m.get("data", b"")
            ti = _ti(m["name"], m.get("kind", "file"), m.get("mode", 0o644 if m.get("kind", "file") == "file" else 0o755),
                     data, m.get("link", ""), m.get("uid", 0), m.get("gid", 0), m.get("ttype"))
            tf.addfile(ti, io.BytesIO(data) if ti.type in (tarfile.REGTYPE, tarfile.AREGTYPE) else None)
    return buf.getvalue()


def make_ar(members) -> bytes:
    out = bytearray(b"!<arch>\n")
    for name, data in members:
        hdr = f"{name:<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}".encode("ascii") + b"`\n"
        out += hdr + data + (b"\n" if len(data) % 2 else b"")
    return bytes(out)


def make_deb(name, version, arch, data_members, *, conffiles=(), md5_skip=(), md5_extra=(), description="synthetic"):
    files = [m for m in data_members if m.get("kind", "file") == "file"]
    md5 = "".join(
        f"{hashlib.md5(m.get('data', b'')).hexdigest()}  {m['name'].lstrip('./')}\n"
        for m in files if m["name"].lstrip("./") not in md5_skip and "/" + m["name"].lstrip("./") not in conffiles)
    md5 += "".join(md5_extra)
    control = (f"Package: {name}\nSource: src-{name}\nVersion: {version}\nArchitecture: {arch}\n"
               f"Maintainer: Synthetic <noreply@invalid>\nInstalled-Size: 1\nSection: libs\nPriority: optional\n"
               f"Multi-Arch: same\nDepends: libc6\nDescription: {description}\n more text\n .\n end\n")
    ctrl = [{"name": "./", "kind": "dir"}, {"name": "./control", "data": control.encode()},
            {"name": "./md5sums", "data": md5.encode()},
            {"name": "./postinst", "data": b"#!/bin/sh\nexit 1\n", "mode": 0o755}]
    if conffiles:
        ctrl.append({"name": "./conffiles", "data": ("\n".join(conffiles) + "\n").encode()})
    return make_ar([
        ("debian-binary", b"2.0\n"),
        ("control.tar.xz", lzma.compress(make_tar(ctrl))),
        ("data.tar.xz", lzma.compress(make_tar([{"name": "./", "kind": "dir"}] + data_members))),
    ])


PRUNED_DATA = b"\x7fELF pruned synthetic module"


def default_packages():
    return {
        "base-files": ("1.0", "amd64", [
            {"name": "./usr", "kind": "dir"}, {"name": "./usr/bin", "kind": "dir"}, {"name": "./usr/lib", "kind": "dir"},
            {"name": "./usr/lib64", "kind": "dir"}, {"name": "./usr/sbin", "kind": "dir"},
            {"name": "./etc", "kind": "dir"}, {"name": "./etc/debian_version", "data": b"13.8\n"},
            {"name": "./tmp", "kind": "dir", "mode": 0o1777}, {"name": "./var", "kind": "dir"},
            {"name": "./var/tmp", "kind": "dir", "mode": 0o1777},
            {"name": "./usr/lib/os-release", "data": b"ID=debian\n"},
            {"name": "./etc/os-release", "kind": "symlink", "link": "../usr/lib/os-release"},
            {"name": "./bin", "kind": "symlink", "link": "usr/bin"}, {"name": "./lib", "kind": "symlink", "link": "usr/lib"},
            {"name": "./lib64", "kind": "symlink", "link": "usr/lib64"}, {"name": "./sbin", "kind": "symlink", "link": "usr/sbin"},
        ], ("/etc/debian_version",)),
        "libuuid1": ("2.41-1", "amd64", [
            {"name": "./usr", "kind": "dir"}, {"name": "./usr/lib", "kind": "dir"},
            {"name": "./usr/lib/libuuid.so.1.3.0", "data": b"uuid"},
            {"name": "./usr/lib/libuuid.so.1", "kind": "symlink", "link": "libuuid.so.1.3.0"},
        ], ()),
        "libssl3t64": ("3.5.10-1", "amd64", [
            {"name": "./usr", "kind": "dir"}, {"name": "./usr/lib", "kind": "dir"},
            {"name": "./usr/lib/libssl.so.3", "data": b"ssl"},
        ], ()),
        "libpython3.13-minimal": ("3.13.5-2", "amd64", [
            {"name": "./usr", "kind": "dir"}, {"name": "./usr/lib", "kind": "dir"},
            {"name": "./usr/lib/python3.13", "kind": "dir"}, {"name": "./usr/lib/python3.13/os.py", "data": b"# os\n"},
            {"name": "./usr/lib/python3.13/sitecustomize.py", "kind": "symlink", "link": "/etc/python3.13/sitecustomize.py"},
            {"name": "./etc", "kind": "dir"}, {"name": "./etc/python3.13", "kind": "dir"},
            {"name": "./etc/python3.13/sitecustomize.py", "data": b"# site\n"},
        ], ("/etc/python3.13/sitecustomize.py",)),
        "libpython3.13-stdlib": ("3.13.5-2", "amd64", [
            {"name": "./usr", "kind": "dir"}, {"name": "./usr/lib", "kind": "dir"},
            {"name": "./usr/lib/python3.13", "kind": "dir"}, {"name": "./usr/lib/python3.13/lib-dynload", "kind": "dir"},
            {"name": "./usr/lib/python3.13/lib-dynload/_dbm.so", "data": PRUNED_DATA},
            {"name": "./usr/lib/python3.13/lib-dynload/_json.so", "data": b"json"},
        ], ()),
    }


def make_wheel(*, tamper=None, extra_unrecorded=False):
    members = {
        "pypdfium2/__init__.py": b"from pypdfium2_cfg import x\n",
        "pypdfium2_raw/libpdfium.so": b"\x7fELF fake pdfium",
        "pypdfium2_cfg/__init__.py": b"x = 1\n",
        "pypdfium2_cli/__main__.py": b"# cli, not installed\n",
        "pypdfium2-5.15.2.dist-info/METADATA": b"Name: pypdfium2\nVersion: 5.15.2\n",
        "pypdfium2-5.15.2.dist-info/licenses/BUILD_LICENSES/zlib.txt": b"zlib notice\n",
    }
    record = ""
    for name, data in members.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record += f"{name},sha256={digest},{len(data)}\n"
    record += "pypdfium2-5.15.2.dist-info/RECORD,,\n"
    if tamper:
        members[tamper] = members[tamper] + b"tampered"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.external_attr = (0o100755 if name.endswith(".so") else 0o100644) << 16
            zf.writestr(info, data)
        zf.writestr(zipfile.ZipInfo("pypdfium2-5.15.2.dist-info/RECORD", (2020, 1, 1, 0, 0, 0)), record)
        if extra_unrecorded:
            zf.writestr(zipfile.ZipInfo("pypdfium2/evil.py", (2020, 1, 1, 0, 0, 0)), b"x")
    return buf.getvalue()


class Env:
    """A synthetic manifest + debs dir + wheel + probe + authored dir in a temp directory."""

    def __init__(self, tmp: Path, packages=None, wheel=None, pruned=True, authored=None):
        self.tmp = tmp
        self.debs = tmp / "debs"
        self.debs.mkdir(parents=True, exist_ok=True)
        pk = packages or default_packages()
        specs = []
        for name, (version, arch, data, conff) in pk.items():
            blob = make_deb(name, version, arch, data, conffiles=conff)
            fn = f"pool/main/x/{name}/{name}_{version}_{arch}.deb"
            (self.debs / fn.rsplit("/", 1)[1]).write_bytes(blob)
            specs.append({"name": name, "version": version, "architecture": arch, "filename": fn,
                          "base_url": "https://deb.debian.org/debian/", "size": len(blob),
                          "sha256": hashlib.sha256(blob).hexdigest(), "suite": "trixie"})
        self.wheel_bytes = wheel if wheel is not None else make_wheel()
        self.wheel = tmp / "pypdfium2-5.15.2-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
        self.wheel.write_bytes(self.wheel_bytes)
        manifest = {
            "packages": specs, "package_count": len(specs), "total_deb_size": sum(s["size"] for s in specs),
            "pruned_files": [{"path": "/usr/lib/python3.13/lib-dynload/_dbm.so", "package": "libpython3.13-stdlib",
                              "size": len(PRUNED_DATA), "sha256": hashlib.sha256(PRUNED_DATA).hexdigest()}] if pruned else [],
            "wheel": {"filename": self.wheel.name, "sha256": hashlib.sha256(self.wheel_bytes).hexdigest(),
                      "install_dir": "/usr/local/lib/python3.13/dist-packages"},
        }
        self.manifest_doc = manifest
        self.manifest = tmp / "manifest.json"
        self.write_manifest()
        self.probe = tmp / "probe.py"
        self.probe.write_text("print('probe')\n")
        self.authored = tmp / "authored"
        for rel, data in (authored or {"usr/share/doc/sebaverse-notices/NOTICES.md": b"notices\n"}).items():
            (self.authored / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.authored / rel).write_bytes(data)

    def write_manifest(self):
        self.manifest.write_text(json.dumps(self.manifest_doc))

    def kw(self):
        return {"probe_path": self.probe, "authored_dir": self.authored}

    def plan(self, variant=None):
        return P.plan(self.manifest, self.debs, self.wheel, variant=variant, **self.kw())


class NetGuard(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(socket, "socket", _no_network)
        patcher.start()
        self.addCleanup(patcher.stop)
        cpatch = mock.patch.object(socket, "create_connection", _no_network)
        cpatch.start()
        self.addCleanup(cpatch.stop)
        self.tmp = Path(tempfile.mkdtemp(prefix="p22-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def assertCode(self, code, fn, *a, **k):
        with self.assertRaises(P.BuildError) as cm:
            fn(*a, **k)
        self.assertEqual(cm.exception.code, code, str(cm.exception))


# ---------------------------------------------------------------- extractor safety

class ExtractorSafety(NetGuard):
    def entries(self, members):
        return P.read_tar_entries(make_tar([{"name": "./", "kind": "dir"}] + members), "t")

    def test_accepts_ordinary_members(self):
        es = self.entries([{"name": "./usr", "kind": "dir"}, {"name": "./usr/a", "data": b"x"},
                           {"name": "./usr/l", "kind": "symlink", "link": "a"}, {"name": "./tmp", "kind": "dir", "mode": 0o1777}])
        self.assertEqual([e["path"] for e in es], ["usr", "usr/a", "usr/l", "tmp"])

    def test_absolute_path(self):
        self.assertCode("E_UNSAFE_PATH", self.entries, [{"name": "/etc/x", "data": b"x"}])

    def test_dotdot_path(self):
        self.assertCode("E_UNSAFE_PATH", self.entries, [{"name": "./usr/../../x", "data": b"x"}])

    def test_hardlink(self):
        self.assertCode("E_HARDLINK", self.entries, [{"name": "./a", "data": b"x"}, {"name": "./b", "kind": "hardlink", "link": "a"}])

    def test_device_fifo_other(self):
        for t in (tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.FIFOTYPE, tarfile.CONTTYPE):
            with self.subTest(t=t):
                self.assertCode("E_SPECIAL_FILE", self.entries, [{"name": "./dev0", "ttype": t, "kind": "other"}])

    def test_setuid_setgid(self):
        self.assertCode("E_SETID", self.entries, [{"name": "./su", "data": b"x", "mode": 0o4755}])
        self.assertCode("E_SETID", self.entries, [{"name": "./sg", "data": b"x", "mode": 0o2755}])
        self.assertCode("E_SETID", self.entries, [{"name": "./d", "kind": "dir", "mode": 0o2755}])

    def test_sticky_on_nondir(self):
        self.assertCode("E_STICKY_NONDIR", self.entries, [{"name": "./f", "data": b"x", "mode": 0o1644}])

    def test_world_writable(self):
        self.assertCode("E_WORLD_WRITABLE", self.entries, [{"name": "./f", "data": b"x", "mode": 0o666}])
        self.assertCode("E_WORLD_WRITABLE", self.entries, [{"name": "./d", "kind": "dir", "mode": 0o777}])

    def test_nonroot_owner(self):
        self.assertCode("E_NONROOT_OWNER", self.entries, [{"name": "./f", "data": b"x", "uid": 1000}])
        self.assertCode("E_NONROOT_OWNER", self.entries, [{"name": "./f", "data": b"x", "gid": 5}])

    def test_absolute_symlink_not_allowlisted(self):
        self.assertCode("E_SYMLINK_ABSOLUTE", self.entries, [{"name": "./l", "kind": "symlink", "link": "/etc/passwd"}])

    def test_allowlisted_absolute_symlink(self):
        es = self.entries([{"name": "./usr/lib/python3.13/sitecustomize.py", "kind": "symlink",
                            "link": "/etc/python3.13/sitecustomize.py"}])
        self.assertEqual(es[0]["link"], "/etc/python3.13/sitecustomize.py")

    def test_symlink_escape(self):
        self.assertCode("E_SYMLINK_ESCAPE", self.entries, [{"name": "./usr/l", "kind": "symlink", "link": "../../etc"}])

    def test_duplicate_member_in_one_tar(self):
        self.assertCode("E_DUPLICATE_MEMBER", self.entries, [{"name": "./a", "data": b"1"}, {"name": "./a", "data": b"2"}])

    def test_member_cap(self):
        with mock.patch.object(P, "MAX_MEMBER_BYTES", 3):
            self.assertCode("E_CAP_MEMBER", self.entries, [{"name": "./a", "data": b"1234"}])

    def test_entry_cap(self):
        raw = make_tar([{"name": f"./f{i}", "data": b"x"} for i in range(5)])
        self.assertCode("E_CAP_ENTRIES", P.read_tar_entries, raw, "t", 3)

    def test_decompress_cap_and_zstd(self):
        self.assertCode("E_CAP_TAR", P._decompress, "data.tar.xz", lzma.compress(b"0" * 1000), 100)
        self.assertCode("E_UNSUPPORTED_COMPRESSION", P._decompress, "data.tar.zst", b"x", 100)

    def test_parent_symlink_and_regular_file_across_packages(self):
        pk = default_packages()
        pk["libssl3t64"][2].append({"name": "./bin/ssl-tool", "data": b"x"})  # parent bin is a base-files symlink
        env = Env(self.tmp / "a", packages=pk)
        self.assertCode("E_PARENT_NOT_DIR", env.plan)
        pk = default_packages()
        pk["libssl3t64"][2].append({"name": "./usr/lib/os-release/x", "data": b"x"})  # parent is a regular file
        env = Env(self.tmp / "b", packages=pk)
        self.assertCode("E_PARENT_NOT_DIR", env.plan)

    def test_same_file_from_two_packages(self):
        pk = default_packages()
        pk["libssl3t64"][2].append({"name": "./usr/lib/libuuid.so.1.3.0", "data": b"uuid"})
        self.assertCode("E_DUPLICATE_PATH", Env(self.tmp, packages=pk).plan)

    def test_symlink_dir_type_conflict(self):
        pk = default_packages()
        pk["libssl3t64"][2].append({"name": "./usr/lib/libuuid.so.1", "kind": "dir"})
        self.assertCode("E_TYPE_CONFLICT", Env(self.tmp, packages=pk).plan)

    def test_dir_mode_conflict(self):
        pk = default_packages()
        pk["libssl3t64"][2][1] = {"name": "./usr/lib", "kind": "dir", "mode": 0o750}
        self.assertCode("E_DIR_MODE_CONFLICT", Env(self.tmp, packages=pk).plan)

    def test_sticky_dirs_from_base_files_allowed(self):
        nodes = Env(self.tmp).plan()["nodes"]
        self.assertEqual(nodes["tmp"]["mode"], 0o1777)
        self.assertEqual(nodes["bin"]["type"], "symlink")

    def test_deb_hash_and_size_pins(self):
        env = Env(self.tmp)
        env.manifest_doc["packages"][1]["sha256"] = "0" * 64
        env.write_manifest()
        self.assertCode("E_INPUT_HASH", env.plan)

    def test_control_identity_must_match_manifest(self):
        env = Env(self.tmp)
        env.manifest_doc["packages"][1]["version"] = "9.9"
        env.write_manifest()
        self.assertCode("E_CONTROL_IDENTITY", env.plan)


# ---------------------------------------------------------------- pruning, ownership, status

class PlanBehaviour(NetGuard):
    def test_pruning_applied_and_recorded(self):
        p = Env(self.tmp).plan()
        self.assertNotIn("usr/lib/python3.13/lib-dynload/_dbm.so", p["nodes"])
        self.assertIn("usr/lib/python3.13/lib-dynload/_json.so", p["nodes"])
        self.assertEqual([x["path"] for x in p["report"]["pruned_files"]], ["/usr/lib/python3.13/lib-dynload/_dbm.so"])
        status = p["nodes"]["var/lib/dpkg/status"]["content"].decode()
        self.assertIn("Package: libpython3.13-stdlib", status)
        self.assertIn("X-Sebaverse-Pruned-Files: 1", status)
        lst = p["nodes"]["var/lib/dpkg/info/libpython3.13-stdlib.list"]["content"].decode()
        self.assertNotIn("_dbm.so", lst)
        md5 = p["nodes"]["var/lib/dpkg/info/libpython3.13-stdlib.md5sums"]["content"].decode()
        self.assertNotIn("_dbm.so", md5)
        self.assertIn(hashlib.md5(b"json").hexdigest(), md5)

    def test_prune_missing_path_errors(self):
        env = Env(self.tmp)
        env.manifest_doc["pruned_files"][0]["path"] = "/usr/lib/python3.13/lib-dynload/_nope.so"
        env.write_manifest()
        self.assertCode("E_PRUNE_MISSING", env.plan)

    def test_prune_wrong_hash_errors(self):
        env = Env(self.tmp)
        env.manifest_doc["pruned_files"][0]["sha256"] = "1" * 64
        env.write_manifest()
        self.assertCode("E_PRUNE_HASH", env.plan)

    def test_status_list_md5sums_generation(self):
        p = Env(self.tmp).plan()
        nodes = p["nodes"]
        stanzas = P.parse_stanzas(nodes["var/lib/dpkg/status"]["content"].decode())
        self.assertEqual([dict(s)["Package"] for s in stanzas],
                         ["base-files", "libuuid1", "libssl3t64", "libpython3.13-minimal", "libpython3.13-stdlib"])
        for s in stanzas:
            d = dict(s)
            self.assertEqual(d["Status"], "install ok installed")
            self.assertEqual(d["X-Sebaverse-Builder-Authored"], "yes")
            self.assertTrue(d["Source"].startswith("src-"))
            self.assertIn("\n more text", d["Description"])
        base = dict(stanzas[0])
        self.assertIn("/etc/debian_version " + hashlib.md5(b"13.8\n").hexdigest(), base["Conffiles"])
        lst = nodes["var/lib/dpkg/info/libuuid1.list"]["content"].decode().splitlines()
        self.assertEqual(lst, ["/.", "/usr", "/usr/lib", "/usr/lib/libuuid.so.1.3.0", "/usr/lib/libuuid.so.1"])
        self.assertEqual(nodes["etc/passwd"]["content"].count(b"65532:65532"), 1)
        self.assertNotIn("etc/ssl", nodes)
        cats = p["report"]["counts"]["by_category"]
        self.assertEqual(set(cats), {"package", "wheel", "authored", "implicit-dir"})

    def test_md5sums_mismatch_and_incomplete(self):
        deb = {"name": "x", "data": [{"path": "a", "type": "file", "content": b"A"}], "conffiles": [],
               "md5sums_text": f"{'0' * 32}  a\n"}
        self.assertCode("E_MD5SUMS", P.dpkg_md5sums_text, deb, deb["data"])
        deb["md5sums_text"] = ""
        self.assertCode("E_MD5SUMS_INCOMPLETE", P.dpkg_md5sums_text, deb, deb["data"])

    def test_authored_collision_with_package_rejected(self):
        env = Env(self.tmp, authored={"etc/debian_version": b"x"})
        self.assertCode("E_DUPLICATE_PATH", env.plan)

    def test_authored_dir_absent_tolerated(self):
        env = Env(self.tmp)
        shutil.rmtree(env.authored)
        self.assertIn("var/lib/dpkg/status", env.plan()["nodes"])

    def test_plan_is_reproducible(self):
        env = Env(self.tmp)
        self.assertEqual(env.plan()["report"]["plan_digest"], env.plan()["report"]["plan_digest"])


# ---------------------------------------------------------------- wheel

class WheelChecks(NetGuard):
    def test_record_verified_members_installed_and_cli_excluded(self):
        p = Env(self.tmp).plan()
        base = "usr/local/lib/python3.13/dist-packages/"
        for rel in ("pypdfium2/__init__.py", "pypdfium2_raw/libpdfium.so", "pypdfium2_cfg/__init__.py",
                    "pypdfium2-5.15.2.dist-info/RECORD"):
            self.assertEqual(p["nodes"][base + rel]["category"], "wheel")
            self.assertEqual(p["nodes"][base + rel]["mode"], 0o644)
        self.assertNotIn(base + "pypdfium2_cli/__main__.py", p["nodes"])

    def test_record_mismatch_rejects(self):
        env = Env(self.tmp, wheel=make_wheel(tamper="pypdfium2_raw/libpdfium.so"))
        self.assertCode("E_WHEEL_RECORD", env.plan)

    def test_member_missing_from_record_rejects(self):
        env = Env(self.tmp, wheel=make_wheel(extra_unrecorded=True))
        self.assertCode("E_WHEEL_RECORD", env.plan)

    def test_wheel_pin_mismatch_rejects(self):
        env = Env(self.tmp)
        env.manifest_doc["wheel"]["sha256"] = "2" * 64
        env.write_manifest()
        self.assertCode("E_INPUT_HASH", env.plan)


# ---------------------------------------------------------------- build, determinism, inspection

class BuildAndInspect(NetGuard):
    def build(self, env, name="a"):
        return P.build_context(env.manifest, env.debs, env.wheel, self.tmp / name, **env.kw())

    def test_build_twice_identical_bytes(self):
        env = Env(self.tmp / "env")
        a, b = self.build(env, "a"), self.build(env, "b")
        self.assertEqual((self.tmp / "a/rootfs.tar").read_bytes(), (self.tmp / "b/rootfs.tar").read_bytes())
        self.assertEqual((self.tmp / "a/image.oci.tar").read_bytes(), (self.tmp / "b/image.oci.tar").read_bytes())
        self.assertEqual(a["image_digest"], b["image_digest"])
        self.assertEqual(a["plan_digest"], a["listing_digest_from_written_tar"])
        self.assertEqual("sha256:" + a["rootfs_tar_sha256"], a["diff_id"])
        cmp = P.compare_builds(self.tmp / "a", self.tmp / "b", self.tmp / "cmp.json")
        self.assertTrue(cmp["reproducible"])

    def test_layer_tar_is_deterministic_and_rooted(self):
        env = Env(self.tmp / "env")
        self.build(env)
        with tarfile.open(self.tmp / "a/rootfs.tar") as tf:
            ms = tf.getmembers()
        self.assertTrue(all(m.mtime == P.SOURCE_DATE_EPOCH and m.uid == 0 and m.gid == 0 and m.uname == "" for m in ms))
        names = [m.name for m in ms]
        self.assertEqual(names, sorted(names, key=lambda n: n.split("/")))

    def test_oci_config(self):
        env = Env(self.tmp / "env")
        self.build(env)
        a = P.read_oci_archive(self.tmp / "a/image.oci.tar")
        cfg = a["config"]
        self.assertEqual(cfg["config"], {"User": "65532:65532", "Env": [P.ENV_PATH]})
        self.assertEqual((cfg["architecture"], cfg["os"], cfg["created"]), ("amd64", "linux", P.CREATED))
        self.assertEqual(cfg["rootfs"]["diff_ids"], ["sha256:" + hashlib.sha256(a["layer"]).hexdigest()])

    def test_build_refuses_unverified_input(self):
        env = Env(self.tmp / "env")
        env.wheel.write_bytes(env.wheel_bytes + b"x")
        self.assertCode("E_INPUT_HASH", self.build, env)

    def test_inspect_passes_real_build_with_separate_categories(self):
        env = Env(self.tmp / "env")
        r = self.build(env)
        doc = P.inspect_archive(self.tmp / "a/image.oci.tar", env.manifest, env.debs, env.wheel, **env.kw())
        self.assertEqual(doc["verdict"], "pass", doc["errors"])
        self.assertEqual(doc["image_digest"], r["image_digest"])
        self.assertEqual(set(doc["categories"]), {"package", "authored", "wheel", "implicit-dir"})
        self.assertEqual([p["path"] for p in doc["pruned_accounted_absent"]], ["/usr/lib/python3.13/lib-dynload/_dbm.so"])
        self.assertEqual(len(doc["status_packages"]), 5)

    def _negative(self, variant, code):
        env = Env(self.tmp / "env")
        P.build_negative(env.manifest, env.debs, env.wheel, self.tmp / "neg", **env.kw())
        doc = P.inspect_archive(self.tmp / f"neg/{variant.lower()}.oci.tar", env.manifest, env.debs, env.wheel, **env.kw())
        self.assertEqual(doc["verdict"], "fail")
        self.assertIn(code, doc["error_codes"])
        self.assertEqual(P._expect(doc, code), 0)
        return doc

    def test_negative_n1_omitted_package_rejects(self):
        doc = self._negative("N1", "E_STATUS_OMITTED_PACKAGE")
        self.assertIn("E_STATUS_OWNER_WITHOUT_STANZA", doc["error_codes"])

    def test_negative_n2_extra_stanza_rejects(self):
        self._negative("N2", "E_STATUS_EXTRA_PACKAGE")

    def test_negative_n3_wrong_version_rejects(self):
        self._negative("N3", "E_STATUS_VERSION_MISMATCH")

    def test_inspect_rejects_unaccounted_path(self):
        env = Env(self.tmp / "env")
        p = env.plan()
        p["nodes"]["etc/unexpected"] = {"path": "etc/unexpected", "type": "file", "mode": 0o644, "size": 1,
                                        "sha256": None, "link": None, "content": b"x", "category": "x", "owners": []}
        P.write_oci_archive(P.write_layer(p["nodes"]), self.tmp / "x.oci.tar")
        doc = P.inspect_archive(self.tmp / "x.oci.tar", env.manifest, env.debs, env.wheel, **env.kw())
        self.assertIn("E_UNACCOUNTED_PATH", doc["error_codes"])

    def test_inspect_rejects_pruned_file_present_and_wrong_user(self):
        env = Env(self.tmp / "env")
        p = env.plan()
        p["nodes"]["usr/lib/python3.13/lib-dynload/_dbm.so"] = {
            "path": "usr/lib/python3.13/lib-dynload/_dbm.so", "type": "file", "mode": 0o644, "size": len(PRUNED_DATA),
            "sha256": None, "link": None, "content": PRUNED_DATA, "category": "x", "owners": []}
        with mock.patch.object(P, "USER_SPEC", "0:0"):
            P.write_oci_archive(P.write_layer(p["nodes"]), self.tmp / "x.oci.tar")
        doc = P.inspect_archive(self.tmp / "x.oci.tar", env.manifest, env.debs, env.wheel, **env.kw())
        self.assertIn("E_PRUNED_PRESENT", doc["error_codes"])
        self.assertIn("E_CONFIG_USER", doc["error_codes"])

    def test_inspect_rejects_setuid_in_layer(self):
        env = Env(self.tmp / "env")
        p = env.plan()
        p["nodes"]["usr/lib/libssl.so.3"]["mode"] = 0o4755
        P.write_oci_archive(P.write_layer(p["nodes"]), self.tmp / "x.oci.tar")
        self.assertCode("E_SETID", P.inspect_archive, self.tmp / "x.oci.tar", env.manifest, env.debs, env.wheel, **env.kw())


# ---------------------------------------------------------------- syft-check, components, gate

def sbom_for(manifest_doc, ident, *, drop=None, extra=None, version=None, arch=None, py=None, other_type=None):
    arts = []
    for p in manifest_doc["packages"]:
        if p["name"] == drop:
            continue
        v = version[1] if version and version[0] == p["name"] else p["version"]
        a = arch[1] if arch and arch[0] == p["name"] else p["architecture"]
        arts.append({"type": "deb", "name": p["name"], "version": v, "metadata": {"architecture": a}})
    if extra:
        arts.append({"type": "deb", "name": extra, "version": "0", "metadata": {"architecture": "amd64"}})
    for n, v in (py if py is not None else [("pypdfium2", "5.15.2")]):
        arts.append({"type": "python", "name": n, "version": v})
    arts.append({"type": "binary", "name": "python", "version": "3.13.5"})
    if other_type:
        arts.append({"type": other_type, "name": "x", "version": "1"})
    return {"artifacts": arts, "source": {"type": "image", "metadata": {"manifestDigest": ident["image_digest"]}}}


class SyftComponentsGate(NetGuard):
    def setUp(self):
        super().setUp()
        self.env = Env(self.tmp / "env")
        self.receipt = P.build_context(self.env.manifest, self.env.debs, self.env.wheel, self.tmp / "a", **self.env.kw())
        self.archive = self.tmp / "a/image.oci.tar"
        self.ident = P.archive_identity(self.archive)

    def syft(self, **kw):
        path = self.tmp / "sbom.json"
        path.write_text(json.dumps(sbom_for(self.env.manifest_doc, self.ident, **kw)))
        return P.syft_check(path, self.env.manifest, self.archive)

    def test_syft_accepts_exact_set(self):
        doc = self.syft()
        self.assertEqual(doc["verdict"], "pass", doc["errors"])
        self.assertEqual(doc["binary_artifacts_recorded_not_gated"], [{"name": "python", "version": "3.13.5"}])

    def test_syft_distinct_rejections(self):
        cases = [
            ({"drop": "libuuid1"}, "E_SYFT_DEB_MISSING"),
            ({"extra": "sebaverse-negative-control-fake"}, "E_SYFT_DEB_EXTRA"),
            ({"version": ("libssl3t64", "3.0.0")}, "E_SYFT_DEB_VERSION"),
            ({"arch": ("libssl3t64", "arm64")}, "E_SYFT_DEB_ARCH"),
            ({"py": []}, "E_SYFT_PY_MISSING"),
            ({"py": [("pypdfium2", "5.15.2"), ("numpy", "2")]}, "E_SYFT_PY_EXTRA"),
            ({"py": [("pypdfium2", "5.0.0")]}, "E_SYFT_PY_VERSION"),
            ({"other_type": "npm"}, "E_SYFT_TYPE_UNEXPECTED"),
        ]
        for kw, code in cases:
            with self.subTest(code=code):
                doc = self.syft(**kw)
                self.assertEqual(doc["verdict"], "fail")
                self.assertIn(code, doc["error_codes"])

    def test_syft_unbound_digest_rejects(self):
        doc = sbom_for(self.env.manifest_doc, self.ident)
        doc["source"]["metadata"]["manifestDigest"] = "sha256:" + "0" * 64
        path = self.tmp / "sbom.json"
        path.write_text(json.dumps(doc))
        self.assertIn("E_SYFT_DIGEST_UNBOUND", P.syft_check(path, self.env.manifest, self.archive)["error_codes"])

    def test_components_complete_and_incomplete(self):
        review = {"wheel_notice_root": "pypdfium2-5.15.2.dist-info/licenses/",
                  "wheel_notice_files_sha256": {"BUILD_LICENSES/zlib.txt": hashlib.sha256(b"zlib notice\n").hexdigest()},
                  "component_inventory": [{"name": "zlib", "notice_paths": ["BUILD_LICENSES/zlib.txt"]}]}
        rp = self.tmp / "review.json"
        rp.write_text(json.dumps(review))
        doc = P.components_check(self.archive, rp, self.tmp)
        self.assertEqual(doc["verdict"], "pass", doc["incomplete"])
        self.assertEqual(doc["image_digest"], self.ident["image_digest"])
        review["component_inventory"].append({"name": "ICU", "notice_paths": ["BUILD_LICENSES/icu.txt"]})
        rp.write_text(json.dumps(review))
        self.assertEqual(P.components_check(self.archive, rp, self.tmp)["verdict"], "fail")
        review["component_inventory"] = [{"name": "abi", "notice_paths": ["notices/abi.txt"]}]
        (self.tmp / "notices").mkdir()
        (self.tmp / "notices/abi.txt").write_bytes(b"not shipped")
        rp.write_text(json.dumps(review))
        self.assertEqual(P.components_check(self.archive, rp, self.tmp)["verdict"], "fail")

    def write_inputs(self, **over):
        base = {"image_digest": self.ident["image_digest"], "archive_sha256": self.ident["archive_sha256"]}
        docs = {
            "inspection": {**base, "verdict": "pass", "error_codes": []},
            "syft": {**base, "verdict": "pass", "error_codes": [], "sbom_sha256": "a" * 64},
            "components": {**base, "verdict": "pass", "incomplete": []},
            "scan": {**base, "security_clearance_verdict": "CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV",
                     "pipeline_verdict": "VERIFIED_PASS", "by_severity": {"critical": 0, "high": 0, "unknown": 0},
                     "kev_matches": 0, "ignored_matches": 0, "sbom_bound_to_archive": True,
                     "sbom_sha256": "a" * 64},
        }
        # KEV artifacts exactly as summarize_scan saves them: kev.json + a provenance record bound to a Grype report.
        kev = synthetic_kev()
        prov = P.kp.parse_kev_bytes(kev["kev_bytes"], source_url=KEV_URL, fetched_at=kev["kev_fetched_at"])
        (self.tmp / "kev.json").write_bytes(kev["kev_bytes"])
        self.kev_pin_path = kev_fx.write_pin(self.tmp / "synthetic-kev-pin.json", kev["kev_pin"])
        (self.tmp / "cves.json").write_text(json.dumps({"matches": [{"vulnerability": {"id": "CVE-2026-0001"}}]}))
        docs["scan"].update({"kev_provenance": prov.to_record(), "cves_path": str(self.tmp / "cves.json"),
                             "cves_sha256": P.sha256_file(self.tmp / "cves.json"),
                             "grype_source_target": {"manifestDigest": self.ident["image_digest"]}})
        for key, patch in over.items():
            if patch is None:
                docs[key] = None
            else:
                docs[key].update(patch)
        paths = {}
        for key, doc in docs.items():
            paths[key] = self.tmp / f"{key}.json"
            if doc is None:
                paths[key].unlink(missing_ok=True)
            else:
                paths[key].write_text(json.dumps(doc))
        return paths

    def gate(self, **over):
        p = self.write_inputs(**over)
        return P.scan_gate(self.archive, p["inspection"], p["syft"], p["components"], p["scan"], kev_pin=self.kev_pin_path)

    def test_gate_passes_only_when_all_pass(self):
        self.assertEqual(self.gate()["verdict"], "pass")

    def test_gate_fails_closed(self):
        cases = {
            "missing inspection": {"inspection": None},
            "failed inspection": {"inspection": {"verdict": "fail"}},
            "failed syft": {"syft": {"verdict": "fail", "error_codes": ["E_SYFT_DEB_MISSING"]}},
            "incomplete components": {"components": {"verdict": "fail", "incomplete": [{}]}},
            "missing scan": {"scan": None},
            "scan high": {"scan": {"by_severity": {"critical": 0, "high": 1, "unknown": 0}}},
            "scan kev": {"scan": {"kev_matches": 1}},
            "kev claimed 0 but absent provenance": {"scan": {"kev_provenance": None}},
            "scan not cleared": {"scan": {"security_clearance_verdict": "NOT_CLEARED_BLOCKED_HIGH"}},
            "mismatched digest": {"syft": {"image_digest": "sha256:" + "0" * 64}},
            "stale archive": {"components": {"archive_sha256": "0" * 64}},
            "sbom hash differs between syft-check and scan": {"scan": {"sbom_sha256": "b" * 64}},
            "syft-check lacks sbom hash": {"syft": {"sbom_sha256": ""}},
            "grype binding absent": {"scan": {"grype_source_target": None}},
            "grype scanned another image": {"scan": {"grype_source_target": {"manifestDigest": "sha256:" + "1" * 64}}},
        }
        for label, over in cases.items():
            with self.subTest(label=label):
                self.assertEqual(self.gate(**over)["verdict"], "fail")

    def _gate_problems(self, mutate):
        p = self.write_inputs()
        mutate(p)
        gate = P.scan_gate(self.archive, p["inspection"], p["syft"], p["components"], p["scan"], kev_pin=self.kev_pin_path)
        self.assertEqual(gate["verdict"], "fail")
        self.assertIs(gate["kev_provenance_verified"], False)
        return " ".join(gate["problems"])

    def _edit_scan(self, p, **patch):
        doc = json.loads(p["scan"].read_text())
        doc.update(patch)
        p["scan"].write_text(json.dumps(doc))

    def test_gate_refuses_unverifiable_kev(self):
        def drop_block(p):
            doc = json.loads(p["scan"].read_text())
            del doc["kev_provenance"]
            p["scan"].write_text(json.dumps(doc))

        def tamper(p):
            raw = (self.tmp / "kev.json").read_bytes()
            (self.tmp / "kev.json").write_bytes(raw.replace(b"CVE-2025-1000", b"CVE-2025-1001", 1))

        def swap_hit_in(p):  # catalog replaced by one that really lists the scanned id; claimed 0 stays
            kev = synthetic_kev(("CVE-2026-0001",))
            prov = P.kp.parse_kev_bytes(kev["kev_bytes"], source_url=KEV_URL,
                                        fetched_at=kev["kev_fetched_at"])
            (self.tmp / "kev.json").write_bytes(kev["kev_bytes"])
            kev_fx.write_pin(self.kev_pin_path, kev["kev_pin"])
            self._edit_scan(p, kev_provenance=prov.to_record())

        def stale(p):
            kev = synthetic_kev(released_days_ago=40, fetched_days_ago=40)
            prov = P.kp.parse_kev_bytes(kev["kev_bytes"], source_url=KEV_URL,
                                        fetched_at=kev["kev_fetched_at"])
            (self.tmp / "kev.json").write_bytes(kev["kev_bytes"])
            kev_fx.write_pin(self.kev_pin_path, kev["kev_pin"])
            self._edit_scan(p, kev_provenance=prov.to_record())

        def off_allowlist(p):
            self._edit_scan(p, kev_provenance={**json.loads(p["scan"].read_text())["kev_provenance"],
                                               "source_url": "https://example.invalid/kev.json"})

        cases = {
            "no provenance block": (drop_block, "no kev_provenance"),
            "missing saved artifact": (lambda p: (self.tmp / "kev.json").unlink(), "saved KEV file"),
            "tampered kev.json": (tamper, "sha256 mismatch"),
            "claimed 0 with a real hit": (swap_hit_in, "kev_matches 0 != 1"),
            "stale catalog": (stale, "stale"),
            "off-allowlist url": (off_allowlist, "allowlist"),
            "grype report swapped": (lambda p: (self.tmp / "cves.json").write_text('{"matches": []}'), "Grype report differs"),
            "grype report missing": (lambda p: (self.tmp / "cves.json").unlink(), "KEV provenance not verified"),
        }
        for label, (mutate, expect) in cases.items():
            with self.subTest(label=label):
                self.assertIn(expect, self._gate_problems(mutate))

    def test_gate_refuses_summary_with_nonzero_kev_matches_even_if_consistent(self):
        def real_hit(p):
            kev = synthetic_kev(("CVE-2026-0001",))
            prov = P.kp.parse_kev_bytes(kev["kev_bytes"], source_url=KEV_URL,
                                        fetched_at=kev["kev_fetched_at"])
            (self.tmp / "kev.json").write_bytes(kev["kev_bytes"])
            kev_fx.write_pin(self.kev_pin_path, kev["kev_pin"])
            self._edit_scan(p, kev_provenance=prov.to_record(), kev_matches=1)
        p = self.write_inputs()
        real_hit(p)
        gate = P.scan_gate(self.archive, p["inspection"], p["syft"], p["components"], p["scan"], kev_pin=self.kev_pin_path)
        self.assertEqual(gate["verdict"], "fail")  # provenance verifies, but the unchanged kev=0 threshold blocks
        self.assertIs(gate["kev_provenance_verified"], True)
        self.assertIs(gate["scan_pass"], False)

    def test_gate_refuses_deeply_nested_json_without_crashing(self):
        deep = "[" * 200000 + "]" * 200000
        def deep_cves(p):
            (self.tmp / "cves.json").write_text(deep)
            self._edit_scan(p, cves_sha256=P.sha256_file(self.tmp / "cves.json"))

        self.assertIn("KEV provenance not verified", self._gate_problems(deep_cves))
        self.assertIn("KEV provenance not verified", self._gate_problems(
            lambda p: (self.tmp / "kev.json").write_text(deep)))

    def test_gate_refuses_without_or_with_mismatched_kev_pin(self):
        p = self.write_inputs()
        for pin, reason in ((None, "kev_pin_missing"), (self.tmp / "absent-pin.json", "kev_pin_missing")):
            with self.subTest(reason=reason, pin=str(pin)):
                gate = P.scan_gate(self.archive, p["inspection"], p["syft"], p["components"], p["scan"], kev_pin=pin)
                self.assertEqual(gate["verdict"], "fail")
                self.assertIs(gate["kev_provenance_verified"], False)
                self.assertIn(reason, " ".join(gate["problems"]))
        other = synthetic_kev(("CVE-2026-0001",))
        kev_fx.write_pin(self.kev_pin_path, other["kev_pin"])
        gate = P.scan_gate(self.archive, p["inspection"], p["syft"], p["components"], p["scan"], kev_pin=self.kev_pin_path)
        self.assertEqual(gate["verdict"], "fail")
        self.assertIn("kev_digest_mismatch", " ".join(gate["problems"]))

    def test_scan_gate_cli_without_kev_pin_fails(self):
        p = self.write_inputs()
        out = self.tmp / "gate-cli.json"
        rc = P.main(["scan-gate", "--archive", str(self.archive), "--inspection", str(p["inspection"]),
                     "--syft-check", str(p["syft"]), "--components", str(p["components"]),
                     "--scan-summary", str(p["scan"]), "--out", str(out)])
        self.assertNotEqual(rc, 0)
        gate = json.loads(out.read_text())
        self.assertEqual(gate["verdict"], "fail")
        self.assertIn("kev_pin_missing", " ".join(gate["problems"]))

    def test_valid_gate_requires_kev_flag(self):
        p = self.write_inputs()
        gate = P.scan_gate(self.archive, p["inspection"], p["syft"], p["components"], p["scan"], kev_pin=self.kev_pin_path)
        self.assertEqual(gate["verdict"], "pass")
        gp = self.tmp / "gate.json"
        gp.write_text(json.dumps(gate))
        P._valid_gate(gp, self.archive)
        del gate["kev_provenance_verified"]
        gp.write_text(json.dumps(gate))
        with self.assertRaises(P.BuildError):
            P._valid_gate(gp, self.archive)

    def test_gate_accepts_grype_target_bound_to_this_image(self):
        over = {"scan": {"grype_source_target": {"manifestDigest": self.ident["image_digest"]}}}
        self.assertEqual(self.gate(**over)["verdict"], "pass")

    def test_summarize_scan_reuses_unchanged_thresholds(self):
        insp = self.tmp / "insp.json"
        insp.write_text(json.dumps({"verdict": "pass", "image_digest": self.ident["image_digest"]}))
        sbom = self.tmp / "sbom.json"
        sbom.write_text(json.dumps(sbom_for(self.env.manifest_doc, self.ident)))
        cves = self.tmp / "cves.json"
        cves.write_text(json.dumps({"descriptor": {"name": "grype"}, "matches": [
            {"vulnerability": {"id": "CVE-1", "severity": "High"}, "artifact": {"name": "libssl3t64"}}]}))
        with mock.patch.object(P.scanner_alpine, "summarize_scan", wraps=P.scanner_alpine.summarize_scan) as spy:
            doc = P.summarize_scan(sbom, cves, self.archive, self.tmp / "s1/sum.json", insp, self.env.manifest, **synthetic_kev())
        spy.assert_called_once()
        self.assertEqual(doc["kev_provenance"]["count"], 600)
        self.assertTrue((self.tmp / "s1/kev.json").is_file())
        self.assertEqual(doc["security_clearance_verdict"], "NOT_CLEARED_BLOCKED_HIGH")
        self.assertEqual(doc["image_digest"], self.ident["image_digest"])
        cves.write_text(json.dumps({"descriptor": {"name": "grype"}, "matches": []}))
        doc = P.summarize_scan(sbom, cves, self.archive, self.tmp / "s2/sum.json", insp, self.env.manifest, **synthetic_kev())
        self.assertEqual(doc["security_clearance_verdict"], "CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV")

    def test_summarize_scan_cli_uses_committed_kev_json_and_never_downloads(self):
        insp = self.tmp / "insp.json"
        insp.write_text(json.dumps({"verdict": "pass", "image_digest": self.ident["image_digest"]}))
        sbom = self.tmp / "sbom.json"
        sbom.write_text(json.dumps(sbom_for(self.env.manifest_doc, self.ident)))
        cves = self.tmp / "cves.json"
        cves.write_text(json.dumps({"descriptor": {"name": "grype"}, "matches": []}))
        kev = synthetic_kev()
        pin = self.tmp / "pin.json"
        pin.write_text(json.dumps(kev["kev_pin"]))
        kev_file = self.tmp / "committed-kev.json"
        kev_file.write_bytes(kev["kev_bytes"])
        base = ["summarize-scan", "--sbom", str(sbom), "--cves", str(cves), "--archive", str(self.archive),
                "--inspection", str(insp), "--manifest", str(self.env.manifest), "--kev-pin", str(pin)]
        import urllib.request
        with mock.patch.object(socket, "socket", _no_network), \
             mock.patch.object(socket, "create_connection", _no_network), \
             mock.patch.object(urllib.request, "urlopen", _no_network):
            with self.assertRaisesRegex(ValueError, "kev_bytes_missing"):
                P.main(base + ["--out", str(self.tmp / "c1/sum.json")])
            self.assertFalse((self.tmp / "c1/sum.json").exists())
            rc = P.main(base + ["--out", str(self.tmp / "c2/sum.json"), "--kev-json", str(kev_file)])
        self.assertEqual(rc, 0)
        self.assertEqual((self.tmp / "c2/kev.json").read_bytes(), kev["kev_bytes"])


# ---------------------------------------------------------------- docker identity + run_candidate

class FakeCLI:
    def __init__(self, ident, *, image_id=None, layers=None, user="65532:65532"):
        self.calls = []
        self.ident = ident
        self.image_id = image_id or ident["image_digest"]
        self.layers = layers if layers is not None else ident["diff_ids"]
        self.user = user

    def __call__(self, cmd, **kw):
        self.calls.append(list(cmd))
        if cmd[:2] in (["docker", "run"], ["docker", "create"], ["docker", "exec"], ["docker", "start"]):
            raise AssertionError("container execution through the CLI runner is forbidden")
        if cmd[:3] == ["docker", "image", "inspect"]:
            out = json.dumps([{"Id": self.image_id, "RootFS": {"Layers": self.layers}, "Architecture": "amd64",
                               "Os": "linux", "Config": {"User": self.user}, "RepoTags": [P.IMAGE_TAG]}])
            return subprocess.CompletedProcess(cmd, 0, out, "")
        if cmd[:2] == ["docker", "load"]:
            return subprocess.CompletedProcess(cmd, 0, f"Loaded image: {P.IMAGE_TAG}\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")


class FakeExec:
    def __init__(self, fail_at=None):
        self.calls = []
        self.fail_at = fail_at

    def __call__(self, argv, auth):
        assert isinstance(auth, P._RunAuthorization)
        self.calls.append(argv)
        pid = re.search(r"sebaverse-p2-2-(p\d)-", argv[argv.index("--name") + 1]).group(1).upper()
        if pid == self.fail_at:
            return {"exit_code": 1, "timed_out": False, "truncated": False, "stdout": "", "stderr": "boom"}
        out = {"P1": "\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x1)\n", "P2": "Python 3.13.5\n",
               "P3": json.dumps({"probe": "P3", "ok": True, "failed": [], "pruned_importable": []}),
               "P4": json.dumps({"probe": "P4", "ok": True, "pages": 1, "text_contains_fixture": True})}[pid]
        return {"exit_code": 0, "timed_out": False, "truncated": False, "stdout": out, "stderr": ""}


class Clock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += s


class RunCandidate(SyftComponentsGate):
    def passing_gate(self):
        p = self.write_inputs()
        gate = P.scan_gate(self.archive, p["inspection"], p["syft"], p["components"], p["scan"], kev_pin=self.kev_pin_path)
        path = self.tmp / "gate.json"
        path.write_text(json.dumps(gate))
        return path

    def _run(self, gate, cli, ex, image=None):
        c = Clock()
        return P.run_candidate(image or cli.image_id, gate, self.archive, self.tmp / "out", executor=ex, cli=cli,
                               sleep=c.sleep, monotonic=c.monotonic)

    def test_refuses_without_gate(self):
        cli, ex = FakeCLI(self.ident), FakeExec()
        self.assertCode("E_GATE_INVALID", self._run, self.tmp / "absent-gate.json", cli, ex)
        self.assertEqual(ex.calls, [])

    def test_refuses_failing_or_foreign_gate(self):
        gate = self.passing_gate()
        doc = json.loads(gate.read_text())
        for patch in ({"verdict": "fail"}, {"scan_pass": False}, {"image_digest": "sha256:" + "1" * 64},
                      {"archive_sha256": "1" * 64}, {"problems": ["x"]}):
            with self.subTest(patch=patch):
                gate.write_text(json.dumps({**doc, **patch}))
                cli, ex = FakeCLI(self.ident), FakeExec()
                self.assertCode("E_GATE_INVALID", self._run, gate, cli, ex)
                self.assertEqual(ex.calls, [])

    def test_refuses_identity_mismatch(self):
        gate = self.passing_gate()
        for cli in (FakeCLI(self.ident, image_id="sha256:" + "9" * 64), FakeCLI(self.ident, layers=["sha256:" + "8" * 64]),
                    FakeCLI(self.ident, user="0:0")):
            ex = FakeExec()
            self.assertCode("E_IDENTITY_MISMATCH", self._run, gate, cli, ex)
            self.assertEqual(ex.calls, [])

    def test_runs_p1_to_p4_in_order_with_restricted_argv(self):
        gate = self.passing_gate()
        cli, ex = FakeCLI(self.ident), FakeExec()
        rec = self._run(gate, cli, ex)
        self.assertTrue(rec["all_probes_passed"], rec)
        self.assertEqual([r["probe"] for r in rec["probes"]], ["P1", "P2", "P3", "P4"])
        entry = [a[a.index("--entrypoint") + 1] for a in ex.calls]
        self.assertEqual(entry, ["/lib64/ld-linux-x86-64.so.2"] + ["/usr/bin/python3.13"] * 3)
        for argv in ex.calls:
            joined = " ".join(argv)
            for flag in ("--rm", "--network none", "--read-only", "--cap-drop ALL", "--security-opt no-new-privileges",
                         "--user 65532:65532", "--pids-limit 64", "--memory 512m", "--memory-swap 512m", "--cpus 1",
                         "--ulimit nofile=64:64", "--ulimit core=0", "--tmpfs /tmp:rw,noexec,nosuid,size=16m",
                         "-e PYTHONDONTWRITEBYTECODE=1", "-e PYTHONHASHSEED=0"):
                self.assertIn(flag, joined)
            self.assertNotIn("-v", argv)
            self.assertEqual(argv[argv.index(self.ident["image_digest"]) - 1], "PYTHONHASHSEED=0")
        p3 = ex.calls[2][-1]
        for mod in P.PRUNED_MODULES:
            self.assertIn(repr(mod), p3)
        self.assertEqual(ex.calls[3][-2:], ["-I", "/opt/parser-probe/probe.py"])
        self.assertIn(["docker", "ps", "-aq"], cli.calls)

    def test_stops_at_first_failure_no_retry(self):
        gate = self.passing_gate()
        cli, ex = FakeCLI(self.ident), FakeExec(fail_at="P2")
        rec = self._run(gate, cli, ex)
        self.assertFalse(rec["all_probes_passed"])
        self.assertEqual(len(ex.calls), 2)
        self.assertEqual(rec["retries"], 0)

    def test_load_verify_identity(self):
        gate = self.passing_gate()
        cli = FakeCLI(self.ident)
        doc = P.load_verify(self.archive, gate, cli=cli)
        self.assertEqual(doc["verdict"], "pass")
        self.assertEqual(doc["id_matched"], "image_manifest_digest")
        cli2 = FakeCLI(self.ident, image_id=self.ident["config_digest"])
        self.assertEqual(P.load_verify(self.archive, gate, cli=cli2)["id_matched"], "config_digest")
        cli3 = FakeCLI(self.ident, image_id="sha256:" + "7" * 64)
        self.assertEqual(P.load_verify(self.archive, gate, cli=cli3)["verdict"], "fail")
        self.assertFalse(any(c[1] in ("run", "create", "exec", "start") for c in cli.calls + cli2.calls + cli3.calls))

    def test_docker_cli_refuses_execution(self):
        for cmd in (["docker", "run", "x"], ["docker", "create", "x"], ["docker", "exec", "x"], ["docker", "start", "x"],
                    ["docker", "image", "rm", "x"], ["sh", "-c", "x"]):
            with self.subTest(cmd=cmd), mock.patch.object(subprocess, "run") as run:
                with self.assertRaises(PermissionError):
                    P._docker_cli(cmd)
                run.assert_not_called()

    def test_capped_exec_requires_authorization(self):
        with mock.patch.object(subprocess, "Popen") as popen:
            with self.assertRaises(PermissionError):
                P._capped_exec(["docker", "run", "x"], object())
            with self.assertRaises(PermissionError):
                P._capped_exec(["docker", "create", "x"], P._RunAuthorization("d"))
            popen.assert_not_called()

    def test_capped_exec_output_cap_and_timeout(self):
        class FakeProc:
            def __init__(self, out, err, hang=False):
                self.stdout, self.stderr = io.BytesIO(out), io.BytesIO(err)
                self.killed, self.hang, self.returncode = False, hang, 0

            def kill(self):
                self.killed = True

            def wait(self, timeout=None):
                if self.hang and not self.killed:
                    raise subprocess.TimeoutExpired("docker", timeout)
                self.returncode = -9 if self.killed else 0
                return self.returncode

        auth = P._RunAuthorization("d")
        big = FakeProc(b"A" * (P.OUTPUT_CAP + 10), b"")
        with mock.patch.object(subprocess, "Popen", return_value=big):
            res = P._capped_exec(["docker", "run", "x"], auth)
        self.assertTrue(res["truncated"] and big.killed)
        self.assertEqual(len(res["stdout"]), P.OUTPUT_CAP)
        hung = FakeProc(b"", b"", hang=True)
        with mock.patch.object(subprocess, "Popen", return_value=hung):
            res = P._capped_exec(["docker", "run", "x"], auth, timeout=0.01)
        self.assertTrue(res["timed_out"])
        self.assertIsNone(res["exit_code"])
        ok = FakeProc(b"Python 3.13.5\n", b"")
        with mock.patch.object(subprocess, "Popen", return_value=ok) as popen:
            res = P._capped_exec(["docker", "run", "x"], auth)
        self.assertEqual((res["exit_code"], res["truncated"], res["stdout"]), (0, False, "Python 3.13.5\n"))
        self.assertEqual(popen.call_args.kwargs["stdin"], subprocess.DEVNULL)


# ---------------------------------------------------------------- fetch-verify (fake opener only)

class FetchVerify(NetGuard):
    def test_fetch_with_fake_opener(self):
        env = Env(self.tmp / "env")
        blobs = {s["base_url"] + s["filename"]: (env.debs / s["filename"].rsplit("/", 1)[1]).read_bytes()
                 for s in env.manifest_doc["packages"]}
        wurl = "https://files.pythonhosted.org/packages/xx/" + env.wheel.name
        meta = {"urls": [{"filename": env.wheel.name, "url": "https://files.pythonhosted.org/other",
                          "digests": {"sha256": "0" * 64}},
                         {"filename": env.wheel.name, "url": wurl, "digests": {"sha256": env.manifest_doc["wheel"]["sha256"]}}]}
        blobs[P.PYPI_JSON] = json.dumps(meta).encode()
        blobs[wurl] = env.wheel_bytes
        seen = []

        def opener(url, timeout):
            seen.append(url)
            return io.BytesIO(blobs[url])

        rec = P.fetch_verify(env.manifest, self.tmp / "out", opener=opener)
        self.assertEqual(len(rec["debs"]), len(env.manifest_doc["packages"]))
        self.assertTrue((self.tmp / "out" / env.wheel.name).is_file())
        self.assertTrue(all(u.startswith("https://") for u in seen))
        # tampered deb: nothing written for it
        bad_url = next(iter(k for k in blobs if k.endswith(".deb")))
        blobs[bad_url] = b"x" * len(blobs[bad_url])
        shutil.rmtree(self.tmp / "out")
        self.assertCode("E_INPUT_HASH", P.fetch_verify, env.manifest, self.tmp / "out", opener=opener)
        self.assertFalse((self.tmp / "out/debs" / bad_url.rsplit("/", 1)[1]).exists())

    def test_wheel_unresolved_and_oversize(self):
        env = Env(self.tmp / "env")
        blobs = {s["base_url"] + s["filename"]: (env.debs / s["filename"].rsplit("/", 1)[1]).read_bytes()
                 for s in env.manifest_doc["packages"]}
        blobs[P.PYPI_JSON] = json.dumps({"urls": [{"filename": env.wheel.name, "url": "https://files.pythonhosted.org/x",
                                                   "digests": {"sha256": "0" * 64}}]}).encode()
        self.assertCode("E_WHEEL_UNRESOLVED", P.fetch_verify, env.manifest, self.tmp / "out",
                        opener=lambda u, t: io.BytesIO(blobs[u]))
        self.assertCode("E_FETCH", P.https_get, "https://x/y", 3, 1, lambda u, t: io.BytesIO(b"1234"))
        self.assertCode("E_FETCH", P.https_get, "http://x/y", 3, 1, lambda u, t: io.BytesIO(b"1"))


# ---------------------------------------------------------------- static guards: AST + workflow

class StaticGuards(unittest.TestCase):
    def setUp(self):
        self.tree = ast.parse(HELPER.read_text(encoding="utf-8"))
        self.funcs = {n.name: n for n in ast.walk(self.tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def _enclosing(self):
        parents = {}
        for fn in self.funcs.values():
            for node in ast.walk(fn):
                parents.setdefault(id(node), fn.name)
        return parents

    def test_subprocess_only_in_docker_helpers(self):
        enclosing = self._enclosing()
        users = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "subprocess" \
                    and node.attr in {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}:
                users.add(enclosing.get(id(node), "<module>"))
        self.assertEqual(users, {"_docker_cli", "_capped_exec"})
        self.assertNotIn("os.system", HELPER.read_text())
        self.assertNotIn("os.exec", HELPER.read_text())

    def test_capped_exec_and_probe_argv_only_reachable_from_run_candidate(self):
        enclosing = self._enclosing()
        refs: dict[str, set] = {"_capped_exec": set(), "_probe_argv": set(), "_RunAuthorization": set()}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and node.id in refs:
                refs[node.id].add(enclosing.get(id(node), "<module>"))
        self.assertEqual(refs["_capped_exec"], {"run_candidate"})
        self.assertEqual(refs["_probe_argv"], {"run_candidate"})
        self.assertEqual(refs["_RunAuthorization"] - {"_capped_exec"}, {"run_candidate"})

    def test_docker_run_literal_only_in_probe_argv_and_guard(self):
        enclosing = self._enclosing()
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.List) and len(node.elts) >= 2 and all(isinstance(e, ast.Constant) for e in node.elts[:2]):
                first, second = node.elts[0].value, node.elts[1].value
                if first == "docker" and second in {"run", "create", "exec", "start"}:
                    found.add((enclosing.get(id(node), "<module>"), second))
        self.assertEqual(found, {("_probe_argv", "run"), ("_capped_exec", "run")})


class WorkflowOrder(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")
        self.steps = []
        cur = None
        for line in self.text.splitlines():
            m = re.match(r"^      - (?:name: (.*)|uses: (.*))$", line)
            if m:
                cur = {"name": m.group(1) or m.group(2), "body": []}
                self.steps.append(cur)
            elif cur is not None:
                cur["body"].append(line)
        for s in self.steps:
            s["text"] = s["name"] + "\n" + "\n".join(s["body"])

    def index(self, needle):
        hits = [i for i, s in enumerate(self.steps) if needle in s["text"]]
        self.assertTrue(hits, needle)
        return hits[0]

    def test_trigger_only_reserved_branch(self):
        head = self.text.split("permissions:")[0]
        self.assertEqual(head.count("- "), 1)
        self.assertIn("push:\n    branches:\n      - codex/parser-p2-2-authorized-20261206\n", head)
        for bad in ("pull_request", "workflow_dispatch", "schedule", "tags:", "workflow_run"):
            self.assertNotIn(bad, self.text)
        self.assertIn("permissions:\n  contents: read\n", self.text)
        self.assertIn("runs-on: ubuntu-24.04", self.text)
        self.assertIn("timeout-minutes: 30", self.text)
        self.assertIn("concurrency:", self.text)

    def test_pinned_actions_match_scanner_workflows(self):
        a3 = (ROOT / ".github/workflows/scanner-a3-run.yml").read_text()
        for use in re.findall(r"uses: (\S+)", self.text):
            self.assertRegex(use, r"@[0-9a-f]{40}$")
            self.assertIn(use, a3)

    def test_step_order(self):
        order = [
            "test_parser_debian.py", "parser_debian.py fetch-verify", "--out-dir \"$P22/build-a\"",
            "--out-dir \"$P22/build-b\"", "compare-builds", "build-negative", "Static inspection of the real archive",
            "--expect-fail-code E_STATUS_OMITTED_PACKAGE", "containerd-snapshotter", "bootstrap.py",
            "syft \"oci-archive:$P22/build-a", "parser_debian.py syft-check --sbom \"$P22/evidence/image-sbom.json\"",
            "E_SYFT_DEB_MISSING", "parser_debian.py components", "grype", "parser_debian.py scan-gate",
            "parser_debian.py load-verify", "parser_debian.py run-candidate", "upload-artifact", "docker ps -aq)\"\n          echo",
        ]
        idx = [self.index(n) for n in order]
        self.assertEqual(idx, sorted(idx), list(zip(order, idx)))
        self.assertLess(self.index("test_parser_debian.py"), self.index("fetch-verify"))
        self.assertIn("test_scanner_alpine.py", self.steps[self.index("test_parser_debian.py")]["text"])
        neg = self.steps[self.index("E_STATUS_OMITTED_PACKAGE")]["text"]
        self.assertIn("E_STATUS_EXTRA_PACKAGE", neg)
        self.assertIn("E_STATUS_VERSION_MISMATCH", neg)
        syn = self.steps[self.index("E_SYFT_DEB_MISSING")]["text"]
        self.assertIn("E_SYFT_DEB_EXTRA", syn)
        self.assertIn("E_SYFT_DEB_VERSION", syn)
        self.assertEqual(self.text.count("build-context"), 2)

    def test_nothing_runs_image_before_scan_gate(self):
        gate = self.index("parser_debian.py scan-gate")
        for s in self.steps[:gate]:
            for bad in ("docker run", "docker create", "docker exec", "docker start", "docker load", "run-candidate",
                        "load-verify", "docker buildx", "docker build"):
                self.assertNotIn(bad, s["text"], s["name"])
        for s in self.steps:
            self.assertNotIn("docker run", s["text"])
            self.assertNotIn("docker build", s["text"])
        self.assertLess(gate, self.index("parser_debian.py load-verify"))
        self.assertLess(self.index("parser_debian.py load-verify"), self.index("parser_debian.py run-candidate"))

    def test_no_retry_and_always_evidence(self):
        for bad in ("retry", "continue-on-error", "nick-fields", "max_attempts"):
            self.assertNotIn(bad, self.text.lower())
        up = self.steps[self.index("upload-artifact")]
        self.assertIn("if: always()", up["text"])
        last = self.steps[-1]
        self.assertIn("if: always()", last["text"])
        self.assertIn("test -z", last["text"])


# ---------------------------------------------------------------- manifest consistency (separate)

class ManifestConsistency(unittest.TestCase):
    def test_manifest_against_p2_1_and_direct_candidate(self):
        m = json.loads(MANIFEST.read_text())
        P.load_manifest(MANIFEST)
        p21 = json.loads(P21_MANIFEST.read_text())
        names = [p["name"] for p in m["packages"]]
        self.assertEqual(len(names), 15)
        self.assertEqual(len(set(names)), 15)
        self.assertEqual(sum(p["size"] for p in m["packages"]), m["total_deb_size"])
        v2 = {p["name"]: p for p in p21["packages"]}
        self.assertEqual(len(v2), 25)
        same = [n for n in names if n in v2 and v2[n]["sha256"] == next(p for p in m["packages"] if p["name"] == n)["sha256"]]
        self.assertEqual(len(same), 14)
        self.assertEqual(set(names) - set(same), {"base-files"})
        kept = set(names) - {"base-files"}
        self.assertEqual(kept | set(m["dropped_from_v2"]), set(v2))
        self.assertFalse(kept & set(m["dropped_from_v2"]))
        self.assertEqual(len(m["pruned_files"]), 5)
        self.assertTrue(all(p["package"] == "libpython3.13-stdlib" for p in m["pruned_files"]))
        direct = json.loads((ROOT / "workers/parser/direct-candidate.json").read_text())
        self.assertEqual(m["wheel"]["sha256"], direct["sha256"])
        self.assertEqual(m["wheel"]["filename"], direct["wheel"])

    def test_pruned_module_names_match_manifest(self):
        m = json.loads(MANIFEST.read_text())
        mods = {p["path"].rsplit("/", 1)[1].split(".", 1)[0] for p in m["pruned_files"]}
        self.assertEqual(mods, set(P.PRUNED_MODULES))

    def test_p3_modules_derived_from_p2_1_needed_set(self):
        d = json.loads(NOTICES_MODULES.read_text())
        h = d["closures"]["union_worker_all+wheel"]["hard+try"]
        self.assertEqual(h["missing"], {})
        bk = h["by_kind"]
        want = sorted(set(bk["builtin"]) | set(bk["dynload"]) | set(bk["sysmodules-alias"]))
        self.assertEqual(list(P.P3_MODULES), want)
        self.assertFalse(set(P.P3_MODULES) & set(P.PRUNED_MODULES))

    def test_allowed_absolute_symlink_constant(self):
        self.assertEqual(P.ALLOWED_ABSOLUTE_SYMLINKS,
                         {"usr/lib/python3.13/sitecustomize.py": "/etc/python3.13/sitecustomize.py"})
        self.assertNotIn("allowed_absolute_symlinks", MANIFEST.read_text())



class LayerXattrAndArgv(unittest.TestCase):
    def _tar(self, pax):
        import io as _io, tarfile as _tf
        buf = _io.BytesIO()
        with _tf.open(fileobj=buf, mode="w", format=_tf.PAX_FORMAT) as tf:
            ti = _tf.TarInfo("usr/bin/x")
            ti.size = 1
            ti.mode = 0o755
            ti.pax_headers = pax
            tf.addfile(ti, _io.BytesIO(b"x"))
        return buf.getvalue()

    def test_layer_inspection_rejects_xattrs_but_deb_parsing_allows_plain_pax(self):
        raw = self._tar({"SCHILY.xattr.security.capability": "AAAA"})
        with self.assertRaises(P.BuildError) as ctx:
            P.read_tar_entries(raw, "layer", reject_pax=True)
        self.assertEqual(ctx.exception.code, "E_XATTR")
        self.assertEqual(len(P.read_tar_entries(self._tar({}), "layer", reject_pax=True)), 1)

    def test_probe_argv_never_pulls(self):
        argv = P._probe_argv("sha256:" + "0" * 64, "n", {"entrypoint": "/usr/bin/python3.13", "args": ["--version"]})
        i = argv.index("--pull")
        self.assertEqual(argv[i + 1], "never")

if __name__ == "__main__":
    unittest.main()
