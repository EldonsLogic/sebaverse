"""Data-only inventory and symbol comparison, run from repository root."""
import base64
from collections import defaultdict
import hashlib
import io
import json
from pathlib import Path
import posixpath
import runpy
import struct
import tarfile
import zlib

WORK = Path("work/krb5-repair-20261216")
CI = Path("work/haiku55-ci-failure-49803339409/work/f2-security")
OLD_OCI = Path("work/ci-43690950105/postgres-derived.oci.tar")
parse_dynamic = runpy.run_path("work/p2-2-obl/elfp.py")["parse"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def normalized(path):
    return "/" + path.removeprefix("./").lstrip("/")


def apk_bytes(path):
    raw = path.read_bytes()
    streams = []
    while raw:
        decoder = zlib.decompressobj(31)
        streams.append(decoder.decompress(raw, 32 * 1024 * 1024))
        assert decoder.eof and not decoder.unconsumed_tail
        raw = decoder.unused_data
    assert len(streams) == 3
    with tarfile.open(fileobj=io.BytesIO(streams[-1])) as tar:
        files, links = {}, {}
        for entry in tar:
            name = normalized(entry.name)
            if entry.isfile():
                files[name] = tar.extractfile(entry).read()
            if entry.issym():
                links[name] = normalized(posixpath.normpath(
                    posixpath.join(posixpath.dirname(name), entry.linkname)
                ))
    return files, links


def elf(data):
    assert struct.unpack_from("<H", data, 18)[0] == 62
    dynamic = parse_dynamic(data)
    del dynamic["dynsyms"]
    start = struct.unpack_from("<Q", data, 0x28)[0]
    width, count = struct.unpack_from("<HH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, start + width * i)
                for i in range(count)]

    def string(sh, offset):
        start = sh[4] + offset
        return data[start:data.index(b"\0", start, sh[4] + sh[5])].decode("ascii")

    versions = {}
    for sh in sections:
        offset = sh[4]
        if sh[1] == 0x6FFFFFFD:
            for _ in range(sh[7]):
                _, _, idx, _, _, aux, nxt = struct.unpack_from("<HHHHIII", data, offset)
                name_offset = struct.unpack_from("<I", data, offset + aux)[0]
                versions[idx] = (None, string(sections[sh[6]], name_offset))
                offset += nxt
        elif sh[1] == 0x6FFFFFFE:
            for _ in range(sh[7]):
                _, count, library, aux, nxt = struct.unpack_from("<HHIII", data, offset)
                auxiliary = offset + aux
                for _ in range(count):
                    _, _, idx, name_offset, aux_next = struct.unpack_from(
                        "<IHHII", data, auxiliary)
                    versions[idx] = (string(sections[sh[6]], library),
                                     string(sections[sh[6]], name_offset))
                    auxiliary += aux_next
                offset += nxt

    exports, imports = {}, set()
    for ix, sh in enumerate(sections):
        if sh[1] != 11:
            continue
        table = next((x for x in sections if x[1] == 0x6FFFFFFF and x[6] == ix), None)
        assert sh[9] == 24
        for i in range(sh[5] // sh[9]):
            nm, info, other, section, _, size = struct.unpack_from(
                "<IBBHQQ", data, sh[4] + i * 24)
            if not nm or info >> 4 not in {1, 2, 10}:
                continue
            name = string(sections[sh[6]], nm)
            ver = struct.unpack_from("<H", data, table[4] + i * 2)[0] if table else 1
            owner, version = versions.get(ver & 0x7FFF, (None, None))
            if section == 0:
                if info >> 4 != 2:
                    imports.add((name, owner, version))
            elif other & 3 in {0, 3} and ver & 0x7FFF:
                kind = info & 15
                exports[(name, version, bool(ver & 0x8000))] = (
                    kind, info >> 4, other & 3, size if kind in {1, 5, 6} else None)
    return dynamic, exports, imports


def digest_from_sbom(row):
    return next((d["value"] for d in row.get("digests", []) if d["algorithm"] == "sha256"), None)


def sbom_manifest(sbom, receipt):
    manifest_bytes = base64.b64decode(sbom["source"]["metadata"]["manifest"], validate=True)
    assert receipt["platform_manifest_digest"] == "sha256:" + digest(manifest_bytes)
    assert receipt["config_digest"] == json.loads(manifest_bytes)["config"]["digest"]
    parent = read_json(CI / "postgres-parent-manifest.json")
    layers = json.loads(manifest_bytes)["layers"]
    assert layers[:len(parent["layers"])] == parent["layers"]
    config = json.loads(base64.b64decode(sbom["source"]["metadata"]["config"], validate=True))
    parent_diffs = set(config["rootfs"]["diff_ids"][:len(parent["layers"])])
    return parent_diffs


def retained_elf_bytes(current_rows):
    candidates = {}
    matched = {}
    with tarfile.open(OLD_OCI) as outer:
        index = json.load(outer.extractfile("index.json"))
        ref = index["manifests"][0]["digest"]
        platform = json.load(outer.extractfile("blobs/" + ref.replace(":", "/")))
        for layer in platform["layers"]:
            ref = layer["digest"]
            with tarfile.open(fileobj=outer.extractfile("blobs/" + ref.replace(":", "/")), mode="r|gz") as tar:
                for entry in tar:
                    path = normalized(entry.name)
                    if not entry.isfile() or path not in current_rows:
                        continue
                    stream = tar.extractfile(entry)
                    prefix = stream.read(4)
                    if prefix != b"\x7fELF":
                        continue
                    data = prefix + stream.read()
                    candidates[path] = digest(data)
                    if candidates[path] == digest_from_sbom(current_rows[path]):
                        matched[path] = (data, str(OLD_OCI), ref)
    for package in sorted(Path("work/e1a-data/apks").glob("*.apk")):
        if package.name.split("-")[0] not in {"musl", "libssl3", "libcrypto3"}:
            continue
        for path, data in apk_bytes(package)[0].items():
            if path in current_rows and data[:4] == b"\x7fELF" and digest(data) == digest_from_sbom(current_rows[path]):
                matched.setdefault(path, (data, str(package), None))
    return matched


spec = read_json(WORK / "package-spec.json")
apk = WORK / spec["filename"]
assert digest(apk.read_bytes()) == spec["sha256"]
package_files, package_links = apk_bytes(apk)
package_elf = {path: elf(data) for path, data in package_files.items() if data[:4] == b"\x7fELF"}
by_soname = {rec[0]["soname"]: path for path, rec in package_elf.items() if rec[0]["soname"]}
assert len(by_soname) == sum(bool(rec[0]["soname"]) for rec in package_elf.values())
assert all(package_links["/usr/lib/" + soname] == path for soname, path in by_soname.items() if posixpath.dirname(path) == "/usr/lib")
sbom = read_json(CI / "image-sbom.json")
receipt = read_json(CI / "postgres-derived-build.json")
parent_diffs = sbom_manifest(sbom, receipt)
current_rows = {row["location"]["path"]: row for row in sbom["files"]}
artifacts = {p["name"]: p for p in sbom["artifacts"] if p["type"] == "apk"}
prior = artifacts["krb5-libs"]
prior_provides = prior["metadata"]["provides"]
prior_sonames = {s.removeprefix("so:").split("=")[0] for s in prior_provides}
external = {name for info, _, _ in package_elf.values() for name in info["needed"]} - by_soname.keys()
providers = {}
for need in sorted(external | {"krb5-conf"}):
    matching = [p for p in artifacts.values() if p["name"] == need or any(
        s.split("=")[0] == "so:" + need for s in p["metadata"]["provides"])]
    assert len(matching) == 1, (need, matching)
    p = matching[0]
    relevant = [f["path"] for f in p["metadata"]["files"] if need in f["path"]]
    if p["name"] == "musl":
        relevant.append("/lib/ld-musl-x86_64.so.1")
    if need == "krb5-conf":
        relevant.append("/etc/krb5.conf")
    assert relevant
    providers[need] = {
        "package": p["name"], "version": p["version"],
        "files": {path: {
            "sha256": digest_from_sbom(current_rows[path]) if path in current_rows else None,
            "in_parent_layer": current_rows[path]["location"]["layerID"] in parent_diffs if path in current_rows else None,
        } for path in relevant},
    }

retained = retained_elf_bytes(current_rows)
old_files = {f["path"] for f in prior["metadata"]["files"] if f["path"] in current_rows
             and current_rows[f["path"]]["metadata"].get("mimeType") == "application/x-sharedlib"}
exports_comparison = {}
for path, (_, new_exports, _) in package_elf.items():
    row = {"new_export_count": len(new_exports), "new_sha256": digest(package_files[path])}
    if path in retained:
        old, source, layer = retained[path]
        old_info, old_exports, _ = elf(old)
        new_info = package_elf[path][0]
        row.update(dynamic_fields_equal=old_info == new_info,
                   old_soname=old_info["soname"], old_needed=old_info["needed"],
                   old_sha256=digest(old), old_byte_source=source, old_layer=layer,
                   old_export_count=len(old_exports),
                   removed_exports=sorted(str(k) for k in old_exports.keys() - new_exports.keys()),
                   added_exports=sorted(str(k) for k in new_exports.keys() - old_exports.keys()),
                   metadata_changes=[{"symbol": str(k), "old": old_exports[k], "new": new_exports[k]}
                                     for k in sorted(old_exports.keys() & new_exports.keys(), key=str)
                                     if old_exports[k] != new_exports[k]])
    exports_comparison[path] = row

exact_providers = {name: [path for path in p["files"] if path in retained]
                   for name, p in providers.items()}
consumers = {}
dependency_versions = set()
unmatched_versioned_imports = set()
for info, _, imports in package_elf.values():
    for symbol, owner, version in imports:
        if owner is None:
            continue
        dependency_versions.add((owner, version))
        provider_paths = [by_soname[owner]] if owner in by_soname else exact_providers.get(owner, [])
        if not provider_paths:
            unmatched_versioned_imports.add((owner, version, symbol, "provider bytes absent"))
            continue
        exports = [package_elf[path][1] if path in package_elf else elf(retained[path][0])[1]
                   for path in provider_paths]
        if not any((symbol, version, False) in syms or (symbol, version, True) in syms for syms in exports):
            unmatched_versioned_imports.add((owner, version, symbol, "export absent"))

errors = {}
for path, (data, _, _) in retained.items():
    if path in old_files:
        continue
    try:
        info, _, imports = elf(data)
    except (AssertionError, ValueError, struct.error) as exc:
        errors[path] = type(exc).__name__
        continue
    needed = sorted(set(info["needed"]) & by_soname.keys())
    if not needed:
        continue
    candidates = [package_elf[by_soname[name]][1] for name in needed]
    old_exports = set()
    for name in needed:
        old_path = by_soname[name]
        if old_path in retained:
            old_exports.update(elf(retained[old_path][0])[1])
    relevant = {(name, owner, version) for name, owner, version in imports
                if owner in needed or owner is None and (name, None, False) in old_exports}
    missing = [
        [name, owner, version] for name, owner, version in relevant
        if not any((name, version, False) in syms or version is not None and (name, version, True) in syms
                   for syms in ([package_elf[by_soname[owner]][1]] if owner else candidates))
    ]
    consumers[path] = {"sha256": digest(data), "needed": needed,
                       "checked_strong_imports": len(relevant), "missing": sorted(missing, key=str)}

result = {
    "candidate_sha256": spec["sha256"],
    "image_platform_manifest": receipt["platform_manifest_digest"],
    "parent_platform_manifest": receipt["parent_platform_manifest"],
    "sbom": str(CI / "image-sbom.json"),
    "sbom_sha256": digest((CI / "image-sbom.json").read_bytes()),
    "prior_package_version": prior["version"],
    "prior_sonames": sorted(prior_sonames),
    "prior_elf_paths_without_exact_bytes": sorted(old_files - retained.keys()),
    "candidate_links": package_links,
    "candidate_elf": {p: rec[0] for p, rec in sorted(package_elf.items())},
    "external_providers": providers,
    "sha256_matched_provider_paths": exact_providers,
    "package_declared_dependencies_equal": prior["metadata"]["pullDependencies"] == spec["allowed_depends"],
    "package_external_needed_matches_metadata": external == {s[3:] for s in spec["allowed_depends"] if s.startswith("so:")},
    "export_comparison": exports_comparison,
    "required_version_names": sorted(dependency_versions),
    "unverified_or_unmatched_versioned_imports": sorted(unmatched_versioned_imports),
    "exact_image_elf_bytes_recovered": len(retained),
    "exact_recovered_consumer_parse_errors": errors,
    "exact_recovered_reverse_consumers": consumers,
    "limits": [
        "APK and older OCI archives were read as data. Exact-current files recovered by path and SHA-256 from the retained Syft inventory; current full image archive unavailable.",
        "External provider mappings are package/file inventory. Parent inheritance is recorded only where the scanned provider file belongs to a parent layer.",
        "Symbol comparison tests dynamic names, versions, binding, visibility, kind and data-symbol size. It does not test function signatures, semantics, relocation execution or plugin loader behavior.",
        "Versioned imports are matched only where provider bytes were recovered. Consumer comparison covers recovered exact-image ELF files and strong imports, not arbitrary unscanned, dynamically loaded or changed image files.",
    ],
}
(WORK / "elf-assessment.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
