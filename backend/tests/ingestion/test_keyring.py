"""AUTH-048 S1 keyring loader tests (DB-free). Keys are generated in-process per test and never persisted to Git."""
from __future__ import annotations

import base64
import json
import logging
import os
import pickle
import secrets
import traceback

import pytest

from backend.modules.ingestion import keyring as kr
from backend.modules.ingestion.keyring import (
    KEYRING_REASON_CODES,
    KeyEntry,
    KeyringError,
    configured_keyring,
    key_fingerprint,
    load_keyring,
    load_keyring_or_empty,
)

NOW = 1_800_000_000
NOT_AFTER = NOW + 3600


def make_entry(material=None, *, scanner_id="scanner.synthetic-1", alg="hmac-sha256", status="active",
               environment="synthetic", not_after=NOT_AFTER, key_id=None):
    material = secrets.token_bytes(32) if material is None else material
    return {
        "scanner_id": scanner_id,
        "key_id": key_fingerprint(alg, material) if key_id is None else key_id,
        "alg": alg,
        "status": status,
        "environment": environment,
        "not_after": not_after,
        "material_b64": base64.b64encode(material).decode("ascii"),
    }


def doc(*entries):
    return {"schema": kr.KEYRING_SCHEMA, "keys": list(entries)}


@pytest.fixture
def root(tmp_path):
    base = tmp_path.resolve()
    keys = base / "keys"
    keys.mkdir(mode=0o700)
    return base


def write(root, content, *, mode=0o600, name="keyring.json"):
    path = root / "keys" / name
    data = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
    path.write_bytes(data)
    os.chmod(path, mode)
    return str(path)


def load(path, root, **kw):
    kw.setdefault("environment", "synthetic")
    kw.setdefault("sebaverse_env", "local")
    kw.setdefault("trust_root", str(root))
    kw.setdefault("forbidden_roots", [str(root / "repo")])
    return load_keyring(path, **kw)


def refuse(code, path, root, *, secrets_=(), **kw):
    assert code in KEYRING_REASON_CODES
    with pytest.raises(KeyringError) as info:
        load(path, root, **kw)
    exc = info.value
    assert exc.code == code
    rendered = [str(exc), repr(exc), "".join(traceback.format_exception(exc))]
    assert exc.__cause__ is None and exc.__context__ is None
    for text in rendered:
        if isinstance(path, str) and path:
            assert path not in text
        for secret in secrets_:
            assert secret not in text
    return exc


def secret_strings(entry):
    material = base64.b64decode(entry["material_b64"])
    return (material.hex(), entry["material_b64"], repr(material)[2:-1])


# --- valid load -----------------------------------------------------------------------------------------------------

def test_valid_load_returns_read_only_mapping(root):
    a, b = make_entry(), make_entry(scanner_id="scanner.synthetic-2", status="verify_only")
    path = write(root, doc(a, b))
    ring = load(path, root)
    assert set(ring) == {(a["scanner_id"], a["key_id"]), (b["scanner_id"], b["key_id"])}
    entry = ring[(a["scanner_id"], a["key_id"])]
    assert entry.material == base64.b64decode(a["material_b64"]) and entry.alg == "hmac-sha256"
    with pytest.raises(TypeError):
        ring[("x", "y")] = entry  # type: ignore[index]
    for s in secret_strings(a):
        assert s not in repr(ring) and s not in repr(entry) and s not in str(entry)


def test_64_byte_material_loads(root):
    e = make_entry(secrets.token_bytes(64))
    assert len(load(write(root, doc(e)), root)) == 1


# --- path / file / permissions --------------------------------------------------------------------------------------

def test_missing_file(root):
    refuse("keyring_file", str(root / "keys" / "absent.json"), root)


def test_symlink_file(root):
    target = write(root, doc(make_entry()))
    link = root / "keys" / "link.json"
    os.symlink(target, link)
    refuse("keyring_file", str(link), root)


def test_symlinked_parent(root):
    e = make_entry()
    write(root, doc(e))
    os.symlink(root / "keys", root / "alias")
    refuse("keyring_parent", str(root / "alias" / "keyring.json"), root, secrets_=secret_strings(e))


def test_directory_instead_of_file(root):
    d = root / "keys" / "dir.json"
    d.mkdir(mode=0o700)
    refuse("keyring_file", str(d), root)


def test_fifo_does_not_hang(root):
    fifo = root / "keys" / "fifo.json"
    os.mkfifo(fifo, 0o600)
    refuse("keyring_file", str(fifo), root)


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644, 0o660, 0o602])
def test_group_or_other_bits_refused(root, mode):
    e = make_entry()
    refuse("keyring_permissions", write(root, doc(e), mode=mode), root, secrets_=secret_strings(e))


def test_owner_0400_ok(root):
    assert len(load(write(root, doc(make_entry()), mode=0o400), root)) == 1


def test_wrong_file_owner(root, monkeypatch):
    path = write(root, doc(make_entry()))
    monkeypatch.setattr(kr, "_check_parents", lambda *a: set())  # isolate the fstat owner check
    refuse("keyring_permissions", path, root, euid=os.geteuid() + 1)


def test_wrong_parent_owner(root):
    refuse("keyring_parent", write(root, doc(make_entry())), root, euid=os.geteuid() + 1)


@pytest.mark.parametrize("mode", [0o770, 0o702, 0o777])
def test_group_or_other_writable_parent(root, mode):
    path = write(root, doc(make_entry()))
    os.chmod(root / "keys", mode)
    try:
        refuse("keyring_parent", path, root)
    finally:
        os.chmod(root / "keys", 0o700)


def test_writable_ancestor_above_file_dir(root):
    sub = root / "keys" / "inner"
    sub.mkdir(mode=0o700)
    path = sub / "keyring.json"
    path.write_bytes(json.dumps(doc(make_entry())).encode())
    os.chmod(path, 0o600)
    os.chmod(root / "keys", 0o720)
    try:
        refuse("keyring_parent", str(path), root)
    finally:
        os.chmod(root / "keys", 0o700)


def test_oversize(root):
    refuse("keyring_size", write(root, b" " * (kr.MAX_KEYRING_BYTES + 1)), root)


def test_empty_file(root):
    refuse("keyring_size", write(root, b""), root)


def test_file_grew_after_fstat(root, monkeypatch):
    path = write(root, doc(make_entry()))
    real_fstat = os.fstat

    def shrunk_fstat(fd):
        st = real_fstat(fd)
        values = list(st)
        values[6] = st.st_size - 1  # st_size
        return os.stat_result(values)

    monkeypatch.setattr(kr._os, "fstat", shrunk_fstat)
    refuse("keyring_size", path, root)


@pytest.mark.parametrize("bad", ["keys/keyring.json", "", "/a/../b/keyring.json", "/a//b/keyring.json",
                                 "/a/b/keyring.json/", "/a/\x00b", 123, b"/a/b"])
def test_bad_path_forms(root, bad):
    refuse("keyring_path", bad, root)


def test_dotdot_component(root):
    path = write(root, doc(make_entry()))
    refuse("keyring_path", str(root / "keys" / ".." / "keys" / "keyring.json"), root)
    assert path


def test_path_inside_forbidden_root(root):
    path = write(root, doc(make_entry()))
    refuse("keyring_path", path, root, forbidden_roots=[str(root / "keys")])
    refuse("keyring_path", path, root, forbidden_roots=[root])  # PathLike accepted


def test_forbidden_root_through_symlink_alias(root):
    path = write(root, doc(make_entry()))
    os.symlink(root / "keys", root / "repo-alias")
    refuse("keyring_path", path, root, forbidden_roots=[str(root / "repo-alias")])


def test_path_outside_trust_root(root):
    path = write(root, doc(make_entry()))
    refuse("keyring_path", path, root, trust_root=str(root / "elsewhere"))


# --- strict JSON ----------------------------------------------------------------------------------------------------

def test_non_utf8(root):
    refuse("keyring_malformed", write(root, b'{"schema": "\xff"}'), root)


def test_duplicate_json_keys(root):
    e = make_entry()
    body = json.dumps(doc(e))
    dup = body.replace('"schema"', '"schema": "x", "schema"', 1).encode()
    refuse("keyring_malformed", write(root, dup), root, secrets_=secret_strings(e))


def test_duplicate_json_keys_in_entry(root):
    e = make_entry()
    body = json.dumps(doc(e)).replace('"status"', '"status": "active", "status"', 1)
    refuse("keyring_malformed", write(root, body.encode()), root)


@pytest.mark.parametrize("const", ["NaN", "Infinity", "-Infinity"])
def test_nan_constants(root, const):
    body = json.dumps(doc(make_entry())).replace(str(NOT_AFTER), const).encode()
    refuse("keyring_malformed", write(root, body), root)


def test_float_not_after(root):
    refuse("keyring_malformed", write(root, doc(make_entry(not_after=float(NOT_AFTER)))), root)


def test_bool_not_after(root):
    e = make_entry()
    e["not_after"] = True
    refuse("keyring_malformed", write(root, doc(e)), root)


@pytest.mark.parametrize("bad", [[], "x", None, {"schema": kr.KEYRING_SCHEMA}, {"keys": []},
                                 {"schema": "other", "keys": []}])
def test_bad_top_level(root, bad):
    refuse("keyring_malformed", write(root, bad), root)


def test_extra_top_level_field(root):
    d = doc(make_entry())
    d["extra"] = 1
    refuse("keyring_malformed", write(root, d), root)


def test_zero_entries_refused(root):
    refuse("keyring_malformed", write(root, doc()), root)


def test_extra_entry_field(root):
    e = make_entry()
    e["note"] = "x"
    refuse("keyring_malformed", write(root, doc(e)), root, secrets_=secret_strings(e))


@pytest.mark.parametrize("field", sorted(kr._ENTRY_FIELDS))
def test_missing_entry_field(root, field):
    e = make_entry()
    del e[field]
    refuse("keyring_malformed", write(root, doc(e)), root)


def test_non_string_field(root):
    e = make_entry()
    e["status"] = 1
    refuse("keyring_malformed", write(root, doc(e)), root)


def _with_b64(value):
    e = make_entry()
    e["material_b64"] = value
    return e


@pytest.mark.parametrize("value", ["not base64!", "", "QUJDRA", "QU JD", "QUJD\n"])
def test_bad_base64(root, value):
    refuse("keyring_malformed", write(root, doc(_with_b64(value))), root)


def test_non_canonical_base64(root):
    material = secrets.token_bytes(32)
    canonical = base64.b64encode(material).decode()
    assert canonical.endswith("=") and not canonical.endswith("==")
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    last = alphabet.index(canonical[-2])
    variant = canonical[:-2] + alphabet[last | 0b01 if last & 0b11 == 0 else last & ~0b11] + "="
    assert base64.b64decode(variant) == material and variant != canonical
    e = make_entry(material)
    e["material_b64"] = variant
    refuse("keyring_malformed", write(root, doc(e)), root, secrets_=(material.hex(),))


def test_urlsafe_base64_refused(root):
    material = b"\xfb\xff" * 16
    e = make_entry(material)
    e["material_b64"] = base64.urlsafe_b64encode(material).decode()
    refuse("keyring_malformed", write(root, doc(e)), root)


def test_too_many_entries(root):
    entries = [make_entry(scanner_id=f"s{i}") for i in range(kr.MAX_KEYRING_ENTRIES + 1)]
    refuse("keyring_malformed", write(root, doc(*entries)), root)


def test_max_entries_ok(root):
    entries = [make_entry(scanner_id=f"s{i}") for i in range(kr.MAX_KEYRING_ENTRIES)]
    assert len(load(write(root, doc(*entries)), root)) == kr.MAX_KEYRING_ENTRIES


# --- key validation -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", [31, 16, 65])
def test_bad_hmac_length(root, size):
    e = make_entry(secrets.token_bytes(size))
    refuse("invalid_key", write(root, doc(e)), root, secrets_=secret_strings(e))


def test_wrong_key_id(root):
    e = make_entry(key_id=key_fingerprint("hmac-sha256", secrets.token_bytes(32)))
    refuse("invalid_key", write(root, doc(e)), root, secrets_=secret_strings(e))


def test_key_id_from_other_alg(root):
    material = secrets.token_bytes(32)
    e = make_entry(material, key_id=key_fingerprint("ed25519", material))
    refuse("invalid_key", write(root, doc(e)), root)


@pytest.mark.parametrize("field,value", [("status", "retired"), ("alg", "hs256"), ("scanner_id", "bad id!"),
                                         ("not_after", 0)])
def test_invalid_field_values(root, field, value):
    e = make_entry()
    e[field] = value
    refuse("invalid_key", write(root, doc(e)), root)


def test_ed25519_refused_at_load(root):
    e = make_entry(alg="ed25519")
    refuse("invalid_key", write(root, doc(e)), root, secrets_=secret_strings(e))


def test_duplicate_entry(root):
    e = make_entry()
    refuse("keyring_duplicate", write(root, doc(e, dict(e))), root, secrets_=secret_strings(e))


def test_duplicate_key_id_across_scanners(root):
    e = make_entry()
    other = dict(e, scanner_id="scanner.synthetic-2")
    refuse("keyring_duplicate", write(root, doc(e, other)), root)


# --- environment ----------------------------------------------------------------------------------------------------

def test_entry_environment_mismatch(root):
    e = make_entry(environment="staging-a")
    refuse("keyring_environment", write(root, doc(e)), root, secrets_=secret_strings(e))


def test_production_entry_under_local(root):
    path = write(root, doc(make_entry(environment="production")))
    refuse("keyring_environment", path, root, environment="production", sebaverse_env="local")


def test_production_loads_under_production(root):
    path = write(root, doc(make_entry(environment="production")))
    assert len(load(path, root, environment="production", sebaverse_env="production")) == 1


def test_production_entry_mismatch_under_production_env(root):
    path = write(root, doc(make_entry(environment="production")))
    refuse("keyring_environment", path, root, environment="synthetic", sebaverse_env="production")


@pytest.mark.parametrize("environment,sebaverse_env", [("Synthetic", "local"), ("", "local"), (None, "local"),
                                                       ("synthetic", "staging"), ("synthetic", None)])
def test_bad_environment_arguments(root, environment, sebaverse_env):
    path = write(root, doc(make_entry()))
    refuse("keyring_environment", path, root, environment=environment, sebaverse_env=sebaverse_env)


# --- KeyEntry usability ---------------------------------------------------------------------------------------------

def _entry(status="active"):
    m = secrets.token_bytes(32)
    return KeyEntry("scanner.synthetic-1", key_fingerprint("hmac-sha256", m), "hmac-sha256", status, "synthetic",
                    NOT_AFTER, m)


def test_not_after_boundary():
    e = _entry()
    assert e.usable_for_signing(NOT_AFTER - 1) and e.usable_for_verifying(NOT_AFTER - 1)
    assert not e.usable_for_signing(NOT_AFTER) and not e.usable_for_verifying(NOT_AFTER)
    assert not e.usable_for_verifying(float("nan")) and not e.usable_for_signing(float("inf"))


def test_revoked_and_verify_only():
    revoked, verify_only = _entry("revoked"), _entry("verify_only")
    assert not revoked.usable_for_signing(NOW) and not revoked.usable_for_verifying(NOW)
    assert not verify_only.usable_for_signing(NOW) and verify_only.usable_for_verifying(NOW)


def test_key_entry_repr_and_pickle():
    e = _entry()
    assert e.material.hex() not in repr(e) and "material" not in repr(e)
    with pytest.raises(TypeError):
        pickle.dumps(e)


# --- wrappers -------------------------------------------------------------------------------------------------------

def test_or_empty_logs_only_code(root, caplog):
    e = make_entry(environment="staging-a")
    path = write(root, doc(e))
    with caplog.at_level(logging.DEBUG, logger="sebaverse.ingestion.keyring"):
        ring, code = load_keyring_or_empty(path, environment="synthetic", sebaverse_env="local",
                                           trust_root=str(root), forbidden_roots=[str(root / "repo")])
    assert dict(ring) == {} and code == "keyring_environment"
    assert [r.getMessage() for r in caplog.records] == ["scan_result_keyring_refused code=keyring_environment"]
    for s in (*secret_strings(e), path):
        assert s not in caplog.text


def test_or_empty_success(root, caplog):
    path = write(root, doc(make_entry()))
    with caplog.at_level(logging.DEBUG, logger="sebaverse.ingestion.keyring"):
        ring, code = load_keyring_or_empty(path, environment="synthetic", sebaverse_env="local",
                                           trust_root=str(root), forbidden_roots=[str(root / "repo")])
    assert code is None and len(ring) == 1 and caplog.records == []


@pytest.mark.parametrize("env", [{}, {kr.KEYRING_PATH_SETTING: ""},
                                 {kr.KEY_ENVIRONMENT_SETTING: "synthetic", "SEBAVERSE_ENV": "local"}])
def test_configured_unconfigured_does_not_touch_filesystem(monkeypatch, env):
    def boom(*a, **k):
        raise AssertionError("filesystem touched")

    monkeypatch.setattr(kr, "_load_keyring", boom)
    saved = {name: getattr(os, name) for name in ("open", "lstat", "stat", "fstat")}
    try:  # patched only around the call so pytest's own file handling is unaffected
        for name in saved:
            setattr(os, name, boom)
        ring, environment, code = configured_keyring(env, forbidden_roots=["/nonexistent-forbidden-root"])
    finally:
        for name, fn in saved.items():
            setattr(os, name, fn)
    assert dict(ring) == {} and environment is None and code == "keyring_unconfigured"


def test_configured_refusal_and_default_production(root):
    path = str(root / "keys" / "absent.json")
    fr = [str(root / "repo")]
    ring, environment, code = configured_keyring({kr.KEYRING_PATH_SETTING: path,
                                                  kr.KEY_ENVIRONMENT_SETTING: "production"}, forbidden_roots=fr)
    # SEBAVERSE_ENV defaults to production; trust_root stays "/" so the result depends on the host's parents.
    assert dict(ring) == {} and environment is None and code in {"keyring_file", "keyring_parent"}
    ring, environment, code = configured_keyring({kr.KEYRING_PATH_SETTING: path, "SEBAVERSE_ENV": "local",
                                                  kr.KEY_ENVIRONMENT_SETTING: "production"},
                                                 forbidden_roots=fr)
    assert code == "keyring_environment"
    _, _, code = configured_keyring({kr.KEYRING_PATH_SETTING: path, "SEBAVERSE_ENV": "local"}, forbidden_roots=fr)
    assert code == "keyring_environment"  # missing key-environment identifier
    _, _, code = configured_keyring({kr.KEYRING_PATH_SETTING: path, "SEBAVERSE_ENV": "local",
                                     kr.KEY_ENVIRONMENT_SETTING: "synthetic"}, forbidden_roots=[str(root)])
    assert code == "keyring_path"


def test_unexpected_error_fails_closed_without_context(root, monkeypatch):
    path = write(root, doc(make_entry()))

    def explode(*a, **k):
        raise RuntimeError(path)

    monkeypatch.setattr(kr, "_read_file", explode)
    refuse("keyring_malformed", path, root)


# --- review corrections (AUTH-048 S1 unit A) --------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [(), [], None, 5, "/repo", b"/repo", ["relative"], [""], [5], ["/a\x00b"]])
def test_load_refuses_bad_forbidden_roots(root, bad):
    refuse("keyring_path", write(root, doc(make_entry())), root, forbidden_roots=bad)


def test_load_requires_forbidden_roots_keyword(root):
    with pytest.raises(TypeError):
        load_keyring(write(root, doc(make_entry())), environment="synthetic", sebaverse_env="local")


@pytest.mark.parametrize("bad", [(), [], None, 5, "/repo", ["relative"]])
def test_configured_refuses_bad_forbidden_roots_without_filesystem(monkeypatch, bad):
    def boom(*a, **k):
        raise AssertionError("filesystem touched")

    monkeypatch.setattr(kr, "_load_keyring", boom)
    saved = {name: getattr(os, name) for name in ("open", "lstat", "stat", "fstat")}
    try:
        for name in saved:
            setattr(os, name, boom)
        ring, environment, code = configured_keyring(
            {kr.KEYRING_PATH_SETTING: "/etc/sebaverse/keyring.json", kr.KEY_ENVIRONMENT_SETTING: "synthetic"},
            forbidden_roots=bad)
    finally:
        for name, fn in saved.items():
            setattr(os, name, fn)
    assert dict(ring) == {} and environment is None and code == "keyring_path"


def test_configured_requires_forbidden_roots_keyword():
    with pytest.raises(TypeError):
        configured_keyring({})  # type: ignore[call-arg]


def test_forbidden_root_case_alias_caught_by_inode(root):
    path = write(root, doc(make_entry()))
    alias = root / "KEYS"
    if not os.path.exists(alias):
        pytest.skip("filesystem is case-sensitive")
    assert not kr._is_within(path, str(alias)) and not kr._is_within(os.path.realpath(path), str(alias))
    refuse("keyring_path", path, root, forbidden_roots=[str(alias)])


def test_forbidden_root_above_trust_root_caught_by_inode(root):
    path = write(root, doc(make_entry()))
    os.symlink(root.parent, root / "up-alias")  # string differs from every ancestor; inode equals root.parent
    refuse("keyring_path", path, root, forbidden_roots=[str(root / "up-alias")])


def test_hard_link_refused(root):
    path = write(root, doc(make_entry()))
    os.link(path, root / "keys" / "second.json")
    refuse("keyring_file", path, root)


def test_mixed_statuses_load_and_usability(root):
    active, verify_only = make_entry(), make_entry(status="verify_only")
    revoked = make_entry(scanner_id="scanner.synthetic-2", status="revoked")
    expired = make_entry(scanner_id="scanner.synthetic-3", not_after=NOW - 1)
    ring = load(write(root, doc(active, verify_only, revoked, expired)), root)
    assert len(ring) == 4
    get = lambda e: ring[(e["scanner_id"], e["key_id"])]
    assert get(active).usable_for_signing(NOW) and get(active).usable_for_verifying(NOW)
    assert not get(verify_only).usable_for_signing(NOW) and get(verify_only).usable_for_verifying(NOW)
    assert not get(revoked).usable_for_signing(NOW) and not get(revoked).usable_for_verifying(NOW)
    assert not get(expired).usable_for_signing(NOW) and not get(expired).usable_for_verifying(NOW)


def test_trust_root_symlink_refused(root):
    path = write(root, doc(make_entry()))
    os.symlink(root, root.parent / (root.name + "-link"))
    link_root = str(root.parent / (root.name + "-link"))
    refuse("keyring_parent", link_root + "/keys/keyring.json", root, trust_root=link_root)


def test_trust_root_group_writable_refused(root):
    path = write(root, doc(make_entry()))
    os.chmod(root, 0o770)
    try:
        refuse("keyring_parent", path, root)
    finally:
        os.chmod(root, 0o700)


def test_symlinked_ancestor_above_immediate_parent(root):
    deep = root / "real" / "inner"
    deep.mkdir(parents=True, mode=0o700)
    os.chmod(root / "real", 0o700)
    os.symlink(root / "real", root / "alias-real")
    target = deep / "keyring.json"
    target.write_bytes(json.dumps(doc(make_entry())).encode())
    os.chmod(target, 0o600)
    assert len(load(str(target), root)) == 1
    refuse("keyring_parent", str(root / "alias-real" / "inner" / "keyring.json"), root)


def test_deep_nesting_malformed(root):
    refuse("keyring_malformed", write(root, b"[" * 30000 + b"]" * 30000), root)


@pytest.mark.parametrize("literal", ["1" + "0" * 5000, "1" + "0" * 20, "-" + "9" * 17])
def test_oversized_integer_malformed(root, literal):
    body = json.dumps(doc(make_entry())).replace(str(NOT_AFTER), literal).encode()
    refuse("keyring_malformed", write(root, body), root)


def test_usable_refuses_neg_inf_and_bool_now():
    e = _entry()
    for now in (float("-inf"), True, False):
        assert not e.usable_for_signing(now) and not e.usable_for_verifying(now)


def test_configured_success_through_private_seam(root, monkeypatch):
    e = make_entry()
    path = write(root, doc(e))
    monkeypatch.setattr(kr, "_CONFIGURED_TRUST_ROOT", str(root))
    ring, environment, code = configured_keyring(
        {kr.KEYRING_PATH_SETTING: path, kr.KEY_ENVIRONMENT_SETTING: "synthetic", "SEBAVERSE_ENV": "local"},
        forbidden_roots=[str(root / "repo")])
    assert code is None and environment == "synthetic" and list(ring) == [(e["scanner_id"], e["key_id"])]
    import inspect
    assert "trust_root" not in inspect.signature(configured_keyring).parameters
