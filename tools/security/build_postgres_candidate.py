"""Build one authored Option C offline OCI candidate; never execute or clear the image."""
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
SHA = re.compile(r"sha256:([0-9a-f]{64})")
MAX_JSON = 4 * 1024 * 1024
MAX_ARCHIVE = 2 * 1024 * 1024 * 1024
ALLOWED_CONTEXT_FILES = frozenset({
    "Dockerfile",
    "gosu-disabled.sh",
    "manifest.json",
    "alpine-6165ee59.rsa.pub",
    "proposal.json",
    "README.md",
    "runtime-source.json",
})
REQUIRED_CONTEXT_FILES = (
    "Dockerfile",
    "gosu-disabled.sh",
    "manifest.json",
    "alpine-6165ee59.rsa.pub",
    "proposal.json",
)


class RegistryRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward a scoped registry bearer token to a redirected CDN origin."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Registry metadata redirect must remain HTTPS")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and urlsplit(req.full_url).netloc != urlsplit(newurl).netloc:
            redirected.remove_header("Authorization")
        return redirected


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text())


def load_manifest(root=ROOT):
    path = Path(root).resolve() / "infra/local/postgres/manifest.json"
    require(path.is_file() and not path.is_symlink(), "Option C manifest.json missing or symlink")
    return read_json(path)


def load_option_c(root=ROOT):
    path = Path(root).resolve() / "tools/proofs/postgres_option_c.py"
    require(path.is_file() and not path.is_symlink(), "Option C proof helper missing or symlink")
    spec = importlib.util.spec_from_file_location("sebaverse_postgres_option_c", path)
    require(spec is not None and spec.loader is not None, "Option C proof helper unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def recipe(root):
    root = Path(root).resolve()
    context = root / "infra/local/postgres"
    for path in context.iterdir():
        require(path.name in ALLOWED_CONTEXT_FILES and path.is_file() and not path.is_symlink(), "Unexpected/symlink build-context input")
    for name in REQUIRED_CONTEXT_FILES:
        target = context / name
        require(target.is_file() and not target.is_symlink(), "Required build-context file missing or symlink: " + name)
    proposal = read_json(context / "proposal.json")
    pin = read_json(root / "infra/images.lock.json")["postgres"]
    manifest = load_manifest(root)
    parent = proposal.get("parent_platform_manifest", "")
    require(SHA.fullmatch(parent) is not None and proposal.get("platform") == "linux/amd64", "Malformed proposal parent/platform")
    require(any(p.get("digest") == parent and p.get("platform") == {"os": "linux", "architecture": "amd64"} for p in pin["platforms"]), "Proposal parent differs from reviewed image pin")
    dockerfile = context / "Dockerfile"
    stub = context / "gosu-disabled.sh"
    manifest_path = context / "manifest.json"
    signing_key = context / "alpine-6165ee59.rsa.pub"
    require(
        digest(dockerfile) == proposal.get("recipe_sha256")
        and digest(stub) == proposal.get("authored_replacement_sha256")
        and digest(manifest_path) == proposal.get("manifest_sha256")
        and digest(signing_key) == proposal.get("alpine_signing_key_sha256"),
        "Authored recipe/stub/manifest/signing-key hashes changed",
    )
    require(manifest.get("parent", {}).get("platform_manifest_digest") == parent, "Manifest parent platform digest differs from proposal")
    require(manifest.get("parent", {}).get("index_digest") == pin["index_digest"], "Manifest parent index digest differs from image pin")
    require(manifest.get("gosu_stub", {}).get("sha256") == proposal.get("authored_replacement_sha256"), "Manifest gosu_stub SHA-256 differs from proposal")
    key_meta = manifest.get("alpine_signing_key", {})
    require(key_meta.get("filename") == "alpine-6165ee59.rsa.pub" and key_meta.get("sha256") == proposal.get("alpine_signing_key_sha256"), "Manifest alpine_signing_key differs from proposal")
    packages = manifest.get("packages")
    require(isinstance(packages, list) and len(packages) > 0, "Manifest packages must be a non-empty list")
    apk_args = []
    for pkg in packages:
        filename = pkg.get("filename", "")
        require(
            isinstance(filename, str)
            and filename.endswith(".apk")
            and "/" not in filename
            and "\\" not in filename
            and filename not in {".", ".."},
            "Unsafe or invalid package filename in manifest",
        )
        apk_args.append("/tmp/sebaverse-apks/" + filename)
    expected_run_line = (
        "RUN --mount=type=bind,source=apks,target=/tmp/sebaverse-apks,readonly "
        + json.dumps(["/sbin/apk", "add", "--no-network", "--no-scripts", "--no-cache", "--upgrade", *apk_args])
    )
    source = dockerfile.read_text()
    require(not re.search(r"(?im)^\s*#\s*(syntax|escape)\s*=", source), "Custom Dockerfile parser directives are forbidden")
    lines = [line.strip() for line in source.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    require(
        lines == [
            "FROM docker.io/library/postgres@" + parent,
            expected_run_line,
            "COPY --chmod=0755 gosu-disabled.sh /usr/local/bin/gosu",
            "USER postgres",
        ],
        "Only the exact reviewed Option C FROM/RUN/COPY/USER recipe is allowed",
    )
    return context, proposal, pin


def fetch_parent(parent, output=None):
    """Metadata only: verify immutable public manifest/config and reject ONBUILD."""
    def get(url, token=None):
        headers = {"Accept": "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        with urllib.request.build_opener(RegistryRedirect()).open(urllib.request.Request(url, headers=headers), timeout=30) as response:
            data = response.read(MAX_JSON + 1)
        require(len(data) <= MAX_JSON, "Registry metadata exceeds bound")
        return data
    auth = json.loads(get("https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/postgres:pull"))
    base = "https://registry-1.docker.io/v2/library/postgres/"
    manifest_bytes = get(base + "manifests/" + parent, auth["token"])
    require("sha256:" + hashlib.sha256(manifest_bytes).hexdigest() == parent, "Parent manifest digest mismatch")
    manifest = json.loads(manifest_bytes)
    configuration = manifest["config"]["digest"]
    require(SHA.fullmatch(configuration) is not None, "Parent config digest malformed")
    config_bytes = get(base + "blobs/" + configuration, auth["token"])
    require("sha256:" + hashlib.sha256(config_bytes).hexdigest() == configuration, "Parent config digest mismatch")
    config = json.loads(config_bytes)
    require(config.get("os") == "linux" and config.get("architecture") == "amd64", "Parent platform mismatch")
    require(not config.get("config", {}).get("OnBuild"), "Parent ONBUILD could execute during static derivation")
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        (output / "postgres-parent-manifest.json").write_bytes(manifest_bytes)
        (output / "postgres-parent-config.json").write_bytes(config_bytes)
    return manifest, config


def archive_member(path, name):
    with tarfile.open(path, "r|*") as archive:
        for member in archive:
            if member.name == name:
                require(member.isfile() and member.size <= MAX_JSON, "OCI JSON metadata is oversized/nonregular")
                return archive.extractfile(member).read()
    raise ValueError("OCI metadata member missing: " + name)


def inspect_archive(path, parent_manifest, parent_config):
    """Stream and hash every OCI blob without extracting paths or executing files."""
    require(path.is_file() and path.stat().st_size <= MAX_ARCHIVE, "OCI archive missing/oversized")
    archive_hash = digest(path)
    seen, sizes, total = set(), {}, 0
    with tarfile.open(path, "r|*") as archive:
        for member in archive:
            name = member.name
            require(name not in seen and len(seen) < 2000, "OCI duplicate/too many members")
            seen.add(name)
            require(not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts, "Unsafe OCI member path")
            if member.isdir():
                require(name.rstrip("/") in {"blobs", "blobs/sha256"}, "Unexpected OCI directory")
                continue
            require(member.isfile(), "OCI links/devices/nonregular members forbidden")
            blob = re.fullmatch(r"blobs/sha256/([0-9a-f]{64})", name)
            require(blob is not None or name in {"index.json", "oci-layout"}, "Unexpected OCI member")
            total += member.size
            require(0 <= member.size <= MAX_ARCHIVE and total <= MAX_ARCHIVE, "Expanded OCI content exceeds bound")
            value = hashlib.sha256()
            source = archive.extractfile(member)
            for block in iter(lambda: source.read(1024 * 1024), b""):
                value.update(block)
            require(blob is None or value.hexdigest() == blob[1], "OCI blob digest mismatch")
            sizes[name] = member.size
    require(json.loads(archive_member(path, "oci-layout")) == {"imageLayoutVersion": "1.0.0"}, "Unsupported OCI layout")
    index_bytes = archive_member(path, "index.json")
    index = json.loads(index_bytes)
    require(index.get("schemaVersion") == 2 and isinstance(index.get("manifests"), list) and len(index["manifests"]) == 1, "One OCI platform manifest required; no attestations/index ambiguity")
    descriptor = index["manifests"][0]
    require(descriptor.get("platform") == {"os": "linux", "architecture": "amd64"}, "OCI descriptor platform mismatch")
    def document(descriptor):
        match = SHA.fullmatch(descriptor.get("digest", ""))
        require(match is not None, "OCI descriptor digest malformed")
        name = "blobs/sha256/" + match[1]
        require(sizes.get(name) == descriptor.get("size"), "OCI descriptor size/blob mismatch")
        data = archive_member(path, name)
        require("sha256:" + hashlib.sha256(data).hexdigest() == descriptor["digest"], "OCI metadata digest changed")
        return json.loads(data)
    manifest = document(descriptor)
    require(manifest.get("schemaVersion") == 2 and isinstance(manifest.get("layers"), list), "OCI image manifest malformed")
    config = document(manifest["config"])
    require(config.get("os") == "linux" and config.get("architecture") == "amd64" and config.get("config", {}).get("User") == "postgres", "OCI config platform/User mismatch")
    parent_layers = parent_manifest.get("layers")
    require(isinstance(parent_layers, list) and len(manifest["layers"]) == len(parent_layers) + 2 and
            [(v.get("digest"), v.get("size")) for v in manifest["layers"][:-2]] == [(v.get("digest"), v.get("size")) for v in parent_layers], "Derived image must retain exact parent layers plus two Option C layers (APK + COPY)")
    for layer in manifest["layers"]:
        match = SHA.fullmatch(layer.get("digest", ""))
        require(match is not None and sizes.get("blobs/sha256/" + match[1]) == layer.get("size"), "OCI layer descriptor mismatch")
    for key in ("Entrypoint", "Cmd", "Env", "WorkingDir", "Volumes", "ExposedPorts", "StopSignal", "Healthcheck", "Shell", "OnBuild"):
        require(config["config"].get(key) == parent_config.get("config", {}).get(key), "Unexpected inherited config change: " + key)
    require(config.get("rootfs", {}).get("diff_ids", [])[:-2] == parent_config.get("rootfs", {}).get("diff_ids") and len(config["rootfs"]["diff_ids"]) == len(manifest["layers"]), "OCI rootfs lineage mismatch")
    require(digest(path) == archive_hash, "OCI archive changed during inspection")
    return {"index_digest": "sha256:" + hashlib.sha256(index_bytes).hexdigest(), "platform_manifest_digest": descriptor["digest"],
            "config_digest": manifest["config"]["digest"], "platform": {"os": "linux", "architecture": "amd64"}, "user": "postgres",
            "inherited_config_verified": True, "parent_layer_prefix_verified": True, "layer_count": len(manifest["layers"])}


def download_and_verify_apks(root, manifest, context, output):
    """Download pinned Alpine APKs on host, verify SHA-256 + RSA 6165ee59 + metadata, and write receipt."""
    option_c = load_option_c(root)
    apks_dir = output / "option-c-apks"
    if apks_dir.exists():
        shutil.rmtree(apks_dir)
    apks_dir.mkdir(parents=True, exist_ok=True)
    pubkey_path = context / manifest["alpine_signing_key"]["filename"]
    signature_member = manifest["alpine_signing_key"]["signature_member"]
    verified = []
    for spec in manifest["packages"]:
        filename = spec["filename"]
        require("/" not in filename and "\\" not in filename and filename not in {".", ".."}, "Unsafe APK filename: " + filename)
        apk_bytes = option_c._https_get(spec["url"], max_bytes=option_c.MAX_APK, timeout=30)
        entry = option_c.verify_apk_bytes(apk_bytes, spec, pubkey_path, signature_member)
        (apks_dir / filename).write_bytes(apk_bytes)
        verified.append(entry)
    receipt = {
        "schema_version": 1,
        "authority": "AUTH-033",
        "founder_source": manifest.get("founder_source", "U45"),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest_sha256": digest(context / "manifest.json"),
        "alpine_signing_key_sha256": manifest["alpine_signing_key"]["sha256"],
        "packages": verified,
    }
    (output / "postgres-option-c-apks.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def build(root=ROOT):
    root = Path(root).resolve()
    output = root / "work/f2-security"
    output.mkdir(parents=True, exist_ok=True)
    (output / "postgres-derived-build.json").unlink(missing_ok=True)
    (output / "postgres-option-c-apks.json").unlink(missing_ok=True)
    context, proposal, pin = recipe(root)
    manifest = load_manifest(root)
    parent_manifest, parent_config = fetch_parent(proposal["parent_platform_manifest"], output)
    require(not parent_config.get("config", {}).get("OnBuild"), "Parent ONBUILD is forbidden")
    download_and_verify_apks(root, manifest, context, output)
    apk_receipt_path = output / "postgres-option-c-apks.json"
    apk_receipt_sha256 = digest(apk_receipt_path)
    apks_dir = output / "option-c-apks"
    for spec in manifest["packages"]:
        apk_path = apks_dir / spec["filename"]
        require(apk_path.is_file() and not apk_path.is_symlink(), "Verified APK missing before staging: " + spec["filename"])
        require(digest(apk_path) == spec["sha256"], "Verified APK hash changed before staging: " + spec["filename"])
    target = output / "postgres-derived.oci.tar"
    target.unlink(missing_ok=True)
    input_paths = [
        context / "Dockerfile",
        context / "gosu-disabled.sh",
        context / "manifest.json",
        context / "alpine-6165ee59.rsa.pub",
        context / "proposal.json",
        root / "infra/images.lock.json",
    ]
    inputs = {str(path.relative_to(root)): digest(path) for path in input_paths}
    version = subprocess.run(["docker", "buildx", "version"], cwd=root, capture_output=True, text=True, timeout=30, check=True).stdout.strip()
    with tempfile.TemporaryDirectory() as staging_root:
        staged = Path(staging_root)
        (staged / "apks").mkdir(parents=True, exist_ok=True)
        shutil.copy2(context / "Dockerfile", staged / "Dockerfile")
        shutil.copy2(context / "gosu-disabled.sh", staged / "gosu-disabled.sh")
        for spec in manifest["packages"]:
            shutil.copy2(apks_dir / spec["filename"], staged / "apks" / spec["filename"])
        command = [
            "docker", "buildx", "build",
            "--platform", "linux/amd64",
            "--network", "none",
            "--provenance=false",
            "--sbom=false",
            "--output", "type=oci,dest=" + str(target),
            "--file", str(staged / "Dockerfile"),
            str(staged),
        ]
        subprocess.run(command, cwd=root, check=True, timeout=600)
    require(all(digest(root / name) == value for name, value in inputs.items()), "Recipe/manifest/key/proposal/pin changed during build")
    require(digest(apk_receipt_path) == apk_receipt_sha256, "APK receipt changed during build")
    result = inspect_archive(target, parent_manifest, parent_config)
    result.update({
        "schema_version": 1,
        "status": "built_option_c_not_cleared",
        "authority": "AUTH-033",
        "task": "DEV-006",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "archive_path": str(target.relative_to(root)),
        "archive_sha256": digest(target),
        "input_hashes": inputs,
        "recipe_sha256": proposal["recipe_sha256"],
        "authored_replacement_sha256": proposal["authored_replacement_sha256"],
        "manifest_sha256": proposal["manifest_sha256"],
        "alpine_signing_key_sha256": proposal["alpine_signing_key_sha256"],
        "apk_receipt_path": "work/f2-security/postgres-option-c-apks.json",
        "apk_receipt_sha256": apk_receipt_sha256,
        "parent_platform_manifest": proposal["parent_platform_manifest"],
        "parent_index_digest": pin["index_digest"],
        "parent_config_digest": parent_manifest["config"]["digest"],
        "parent_manifest_path": "work/f2-security/postgres-parent-manifest.json",
        "parent_config_path": "work/f2-security/postgres-parent-config.json",
        "buildx_version": version,
        "command": command,
        "limitations": [
            "Offline Option C verified APK bootstrap (--network none --no-scripts) plus gosu stub replacement only; no image startup, DB connection or vulnerability gate pass.",
            "Replacing merged paths leaves original bytes in lower layers; no archive eradication/redistribution clearance.",
            "Entrypoint behavior, effective filesystem APK/stub contents and native/core findings require separate actual review/scans before any image use.",
        ],
    })
    (output / "postgres-derived-build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
