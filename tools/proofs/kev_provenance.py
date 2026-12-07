"""KEV provenance capture and fail-closed validation (software-only, no network by default).

Saves the exact CISA KEV bytes plus a provenance record so a `kev_matches: N` result can be
re-verified later. Nothing here fetches; callers pass bytes or an injected fetcher.

Scope: a verified record proves the saved bytes are self-consistent (hash, counts, schema), large
enough, and fresh, and that the recorded URL is on an allowlist. It does NOT prove origin: nothing
is signed and the URL/fetched_at are unauthenticated metadata.
The default min_count floor (500) is only a sanity floor; release config should pin a floor near
the real catalog size or a specific catalogVersion/count. Every failure is a KevProvenanceError.

KEV pin (DEV-010 P2, `sebaverse.kev-pin.v1`): every KEV consumer must also verify the bytes against
a reviewed pin (`load_kev_pin`, `verify_against_pin`): exact sha256, catalogVersion, dateReleased,
count and `now < pin_expires_at`. Failures raise KevPinError whose message starts with a reason code
(kev_pin_missing, kev_pin_malformed, kev_pin_expired, kev_bytes_missing, kev_digest_mismatch,
kev_version_mismatch, kev_sources_disagree; review_pin_change adds kev_version_regression and
kev_pin_chain_mismatch).

Trust anchors, stated honestly: the pin's two-source agreement is corroboration, not
authentication. The two allowlisted URLs are not independent: www.cisa.gov is served by CISA, and
raw.githubusercontent.com is served by GitHub from the `cisagov/kev-data` repository, which is likely
derived from the same feed. No CISA signature is verified (none is known to be published). What
actually anchors a pin is (1) TLS/WebPKI to those hosts at fetch time, plus GitHub's hosting and the
`cisagov` account's control of that repository for the second source, (2) the named reviewer's review of the change, and (3) Git
review of the committed pin file. This module never fetches and never creates a pin.

Validity (founder AUTH-043, 7 December 2026): a pin's maximum age is MAX_PIN_AGE_DAYS = 7, measured
from the earliest source retrieval (`fetched_at`) to `pin_expires_at`; a pin claiming a longer life is
malformed. An expired pin blocks security acceptance (`verify_against_pin`, the gates and F2 refuse
with kev_pin_expired) but does not block the refresh process: `load_kev_pin` and `review_pin_change`
never check expiry, so an expired pin can still be loaded and compared with its replacement.
"""
from __future__ import annotations

import functools
import hashlib
import json
import math
import os
import re
import stat
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

MAX_KEV_BYTES = 16 * 1024 * 1024
CVE_RE = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")
# Grype groups also carry non-CVE advisory ids (GHSA-...): KEV lists only CVEs, so those are ignored when matching.
_ADVISORY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,127}")
_CVE_LIKE_RE = re.compile(r"(?i)cve")
SHA_RE = re.compile(r"[0-9a-f]{64}")
DEFAULT_ALLOWED_URLS = frozenset({
    "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
    "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json",
})
DEFAULT_MIN_COUNT = 500
MAX_AGE_DAYS_CAP = 3650
RECORD_KEYS = frozenset({
    "source_url", "catalogVersion", "dateReleased", "count", "sha256", "fetched_at",
    "unique_cve_count", "duplicate_cve_count",
})
RAW_NAME = "kev.json"
RECORD_NAME = "kev.provenance.json"
CLOCK_SKEW = timedelta(minutes=5)


class KevProvenanceError(ValueError):
    """Raised for any provenance failure; callers must treat it as a gate failure."""


@dataclass(frozen=True)
class KevProvenance:
    source_url: str
    catalogVersion: str
    dateReleased: str
    count: int
    sha256: str
    fetched_at: str
    cve_ids: frozenset
    duplicate_cve_count: int

    def to_record(self) -> dict:
        return {
            "source_url": self.source_url, "catalogVersion": self.catalogVersion,
            "dateReleased": self.dateReleased, "count": self.count, "sha256": self.sha256,
            "fetched_at": self.fetched_at, "unique_cve_count": len(self.cve_ids),
            "duplicate_cve_count": self.duplicate_cve_count,
        }


def _fail(msg: str):
    raise KevProvenanceError(msg)


def _typed_errors(fn):
    """Convert any stray parsing/typing error from odd inputs into KevProvenanceError."""
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except KevProvenanceError:
            raise
        except (OverflowError, ValueError, TypeError, AttributeError, KeyError, RecursionError,
                OSError, UnicodeError) as exc:
            raise KevProvenanceError(f"{fn.__name__}: {type(exc).__name__}: {exc}") from exc
    return wrapper


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _parse_ts(value, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        _fail(f"{field} must be a non-empty string")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        _fail(f"{field} is not ISO-8601: {value!r}")
    if dt.tzinfo is None:
        _fail(f"{field} must carry a timezone")
    return dt.astimezone(timezone.utc)


def _check_url(url, allowed_urls=None) -> str:
    if not isinstance(url, str):
        _fail("source_url must be a string")
    allowed = DEFAULT_ALLOWED_URLS if allowed_urls is None else frozenset(allowed_urls)
    if url not in allowed:
        _fail("source_url is not on the allowlist")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        _fail("source_url must be an https URL without credentials")
    return url


def _no_dupes(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            _fail(f"duplicate JSON key {k!r}")
        d[k] = v
    return d


def _check_min_count(min_count) -> int:
    if not _is_int(min_count) or min_count < 1:
        _fail("min_count must be a positive int")
    return min_count


@_typed_errors
def parse_kev_bytes(raw: bytes, *, source_url: str, fetched_at: str, allowed_urls=None,
                    min_count: int = DEFAULT_MIN_COUNT) -> KevProvenance:
    if not isinstance(raw, (bytes, bytearray)):
        _fail("raw must be bytes")
    raw = bytes(raw)
    if not raw or len(raw) > MAX_KEV_BYTES:
        _fail(f"KEV document size {len(raw)} outside 1..{MAX_KEV_BYTES}")
    _check_url(source_url, allowed_urls)
    _check_min_count(min_count)
    _parse_ts(fetched_at, "fetched_at")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_dupes)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        _fail(f"KEV document is not valid UTF-8 JSON: {exc}")
    if not isinstance(doc, dict):
        _fail("KEV document must be a JSON object")
    version, released = doc.get("catalogVersion"), doc.get("dateReleased")
    if not isinstance(version, str) or not version.strip():
        _fail("catalogVersion missing or not a non-empty string")
    _parse_ts(released, "dateReleased")
    vulns = doc.get("vulnerabilities")
    if not isinstance(vulns, list) or not vulns:
        _fail("vulnerabilities must be a non-empty list")
    if not _is_int(doc.get("count")) or doc["count"] != len(vulns):
        _fail("catalog count missing or not equal to len(vulnerabilities)")
    if len(vulns) < min_count:
        _fail(f"catalog has {len(vulns)} entries, below min_count {min_count}")
    ids = []
    for item in vulns:
        cid = item.get("cveID") if isinstance(item, dict) else None
        if not isinstance(cid, str) or not CVE_RE.fullmatch(cid):
            _fail(f"invalid cveID entry: {cid!r}")
        ids.append(cid)
    unique = frozenset(ids)
    return KevProvenance(
        source_url=source_url, catalogVersion=version, dateReleased=released, count=len(vulns),
        sha256=hashlib.sha256(raw).hexdigest(), fetched_at=fetched_at, cve_ids=unique,
        duplicate_cve_count=len(ids) - len(unique),
    )


@_typed_errors
def capture_kev(fetcher, *, source_url: str, fetched_at: str, allowed_urls=None,
                min_count: int = DEFAULT_MIN_COUNT) -> tuple[bytes, KevProvenance]:
    """Run an injected `fetcher(url) -> bytes` and parse the result. No default fetcher."""
    if not callable(fetcher):
        _fail("an explicit fetcher callable is required")
    raw = fetcher(_check_url(source_url, allowed_urls))
    return bytes(raw), parse_kev_bytes(raw, source_url=source_url, fetched_at=fetched_at,
                                       allowed_urls=allowed_urls, min_count=min_count)


@_typed_errors
def save_kev_artifact(raw: bytes, provenance: KevProvenance, out_dir, *, allowed_urls=None,
                      min_count: int = DEFAULT_MIN_COUNT) -> tuple[Path, Path]:
    """Write raw bytes + record atomically (no partial pair); refuses to overwrite either file."""
    if not isinstance(provenance, KevProvenance):
        _fail("provenance must be a KevProvenance")
    parsed = parse_kev_bytes(raw, source_url=provenance.source_url, fetched_at=provenance.fetched_at,
                             allowed_urls=allowed_urls, min_count=min_count)
    if parsed != provenance:
        _fail("provenance does not match the parse of the supplied bytes")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    finals = (out / RAW_NAME, out / RECORD_NAME)
    for p in finals:
        if p.exists() or p.is_symlink():
            _fail(f"refusing to overwrite {p}")
    payloads = (bytes(raw), (json.dumps(provenance.to_record(), indent=2, sort_keys=True) + "\n").encode())
    temps, linked = [], []
    try:
        for final, data in zip(finals, payloads):
            fd, name = tempfile.mkstemp(dir=out, prefix=f".{final.name}.", suffix=".tmp")
            tmp = Path(name)
            temps.append(tmp)
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
        for tmp, final in zip(temps, finals):
            os.link(tmp, final)  # fails if final exists: no clobber
            linked.append(final)
    except BaseException:
        for f in linked:
            f.unlink(missing_ok=True)
        raise
    finally:
        for t in temps:
            t.unlink(missing_ok=True)
    return finals


def _read_regular_file(path) -> bytes:
    """Open once without following symlinks or blocking on FIFOs; require a regular file."""
    try:
        fd = os.open(os.fspath(path), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError as exc:
        _fail(f"cannot open saved KEV file: {exc}")
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            _fail("saved KEV path is not a regular file")
        chunks, total = [], 0
        while total <= MAX_KEV_BYTES:
            chunk = os.read(fd, min(1 << 20, MAX_KEV_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        os.close(fd)
    raw = b"".join(chunks)
    if len(raw) > MAX_KEV_BYTES:
        _fail("saved KEV file exceeds size cap")
    return raw


def _check_max_age(v) -> float:
    ok = isinstance(v, (int, float)) and not isinstance(v, bool)
    if ok and isinstance(v, float) and not math.isfinite(v):
        ok = False
    if not ok or not 0 < v <= MAX_AGE_DAYS_CAP:
        _fail(f"max_age_days must be a finite number in (0, {MAX_AGE_DAYS_CAP}]")
    return v


@_typed_errors
def verify_kev_provenance(record, raw_bytes_or_path, *, max_age_days, pin=None, now: datetime | None = None,
                          allowed_urls=None, min_count: int = DEFAULT_MIN_COUNT) -> frozenset:
    """Re-verify a record against the saved bytes and a required KEV pin (KevPin, mapping or path);
    returns the verified CVE id set or raises. A missing pin fails with kev_pin_missing."""
    pin = load_kev_pin(pin, allowed_urls=allowed_urls)
    max_age_days = _check_max_age(max_age_days)
    _check_min_count(min_count)
    if not isinstance(record, dict):
        _fail("provenance record must be an object")
    if set(record) != RECORD_KEYS:
        _fail(f"record keys mismatch: missing={sorted(RECORD_KEYS - set(record))} "
              f"extra={sorted(set(record) - RECORD_KEYS)}")
    raw = _kev_raw(raw_bytes_or_path)
    sha = record["sha256"]
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        _fail("record sha256 malformed")
    if hashlib.sha256(raw).hexdigest() != sha:
        _fail("sha256 mismatch: saved KEV bytes differ from record")
    for key in ("count", "unique_cve_count", "duplicate_cve_count"):
        if not _is_int(record[key]):
            _fail(f"record {key} must be an int")
    if record["count"] <= 0:
        _fail("record count must be > 0")
    fresh = parse_kev_bytes(raw, source_url=record["source_url"], fetched_at=record["fetched_at"],
                            allowed_urls=allowed_urls, min_count=min_count)
    expected = fresh.to_record()
    for key in sorted(RECORD_KEYS):
        if record[key] != expected[key] or type(record[key]) is not type(expected[key]):
            _fail(f"record field {key} does not match the saved bytes")
    if now is None:
        now = datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.tzinfo is None:
        _fail("now must be a timezone-aware datetime")
    now = now.astimezone(timezone.utc)
    limit = timedelta(days=max_age_days)
    released, fetched = _parse_ts(fresh.dateReleased, "dateReleased"), _parse_ts(fresh.fetched_at, "fetched_at")
    if fetched > now + CLOCK_SKEW or released > fetched + CLOCK_SKEW:
        _fail("timestamps are in the future or dateReleased is after fetched_at")
    if now - fetched > limit:
        _fail("fetched_at is stale")
    if now - released > limit:
        _fail("dateReleased is stale")
    verify_against_pin(raw, pin, now=now, allowed_urls=allowed_urls, min_count=min_count)
    return fresh.cve_ids


@_typed_errors
def require_kev_for_gate(summary, raw_bytes_or_path, *, scanned_id_groups, max_age_days, pin=None,
                         now: datetime | None = None, allowed_urls=None,
                         min_count: int = DEFAULT_MIN_COUNT) -> frozenset:
    """Refuse a scan summary unless its `kev_provenance` block verifies against saved bytes and
    its `kev_matches` equals the number of scanned findings hitting the verified KEV set.

    `scanned_id_groups`: one collection of CVE ids per finding (a bare str counts as one id),
    mirroring how summarize_scan counts a finding as a match if any of its ids is in KEV.
    `pin` (KevPin, mapping or path) is required: without it the gate refuses with kev_pin_missing.
    """
    pin = load_kev_pin(pin, allowed_urls=allowed_urls)
    if not isinstance(summary, dict):
        _fail("summary must be an object")
    block = summary.get("kev_provenance")
    if block is None:
        _fail("summary has no kev_provenance block; kev_matches is unverifiable")
    if raw_bytes_or_path is None:
        _pin_fail("kev_bytes_missing", "saved KEV bytes are required to verify the summary")
    kev = verify_kev_provenance(block, raw_bytes_or_path, max_age_days=max_age_days, pin=pin, now=now,
                                allowed_urls=allowed_urls, min_count=min_count)
    claimed = summary.get("kev_matches")
    if not _is_int(claimed):
        _fail("summary kev_matches must be an int")
    if isinstance(scanned_id_groups, (str, bytes)) or scanned_id_groups is None:
        _fail("scanned_id_groups must be an iterable of id collections")
    actual = 0
    for group in scanned_id_groups:
        ids = {group} if isinstance(group, str) else group
        if not isinstance(ids, (set, frozenset, list, tuple)):
            _fail("each scanned id group must be a str or a list/tuple/set of str")
        for cid in ids:
            if not isinstance(cid, str) or not _ADVISORY_ID_RE.fullmatch(cid):
                _fail(f"malformed scanned id: {cid!r}")
            if _CVE_LIKE_RE.search(cid) and not CVE_RE.fullmatch(cid):
                _fail(f"malformed scanned CVE id: {cid!r}")  # a mangled CVE must not silently miss KEV
        actual += 1 if kev.intersection(ids) else 0
    if claimed != actual:
        _fail(f"kev_matches {claimed} != {actual} recomputed from scanned ids and verified KEV")
    return kev


# ---------------------------------------------------------------------------------------------
# KEV pin (DEV-010 P2). See the module docstring for what a pin does and does not prove.

PIN_SCHEMA = "sebaverse.kev-pin.v1"
PIN_REQUIRED_KEYS = frozenset({
    "schema", "catalogVersion", "dateReleased", "count", "sha256", "sources", "reviewer",
    "reviewed_at", "pin_expires_at",
})
PIN_OPTIONAL_KEYS = frozenset({"previous_pin_sha256"})
SOURCE_REQUIRED_KEYS = frozenset({"final_url", "http_status", "fetched_at", "sha256", "catalogVersion", "count"})
SOURCE_OPTIONAL_KEYS = frozenset({"cve_set_sha256"})
MAX_PIN_BYTES = 64 * 1024
MAX_PIN_AGE_DAYS = 7  # founder AUTH-043: earliest source fetched_at -> pin_expires_at
PIN_REASONS = frozenset({
    "kev_pin_missing", "kev_pin_malformed", "kev_pin_expired", "kev_bytes_missing",
    "kev_digest_mismatch", "kev_version_mismatch", "kev_sources_disagree",
    "kev_version_regression", "kev_pin_chain_mismatch",
})
_VERSION_RE = re.compile(r"[0-9]+(?:\.[0-9]+)*")


class KevPinError(KevProvenanceError):
    """A pin failure; `reason` is one of PIN_REASONS and the message starts with it."""

    def __init__(self, reason: str, detail: str):
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def _pin_fail(reason: str, detail: str):
    raise KevPinError(reason, detail)


@dataclass(frozen=True)
class KevPin:
    catalogVersion: str
    dateReleased: str
    count: int
    sha256: str
    sources: tuple
    reviewer: str
    reviewed_at: str
    pin_expires_at: str
    previous_pin_sha256: str | None
    pin_sha256: str  # sha256 of the pin file bytes, or of canonical JSON when given a mapping
    # init=False: dataclasses.replace() and direct construction yield an unminted (refused) pin.
    _minted: object = field(default=None, init=False, repr=False, compare=False)


_PIN_MINT = object()  # only _load_kev_pin sets this; hand-built KevPin objects are refused


def cve_set_sha256(ids) -> str:
    """Digest of a CVE id set: sha256 of the sorted unique ids joined by newlines (UTF-8)."""
    return hashlib.sha256("\n".join(sorted(set(ids))).encode("utf-8")).hexdigest()


def _kev_raw(raw_bytes_or_path) -> bytes:
    """Bytes as given, or read from a regular file; absence fails with kev_bytes_missing."""
    if raw_bytes_or_path is None:
        _pin_fail("kev_bytes_missing", "no KEV bytes supplied")
    if isinstance(raw_bytes_or_path, (bytes, bytearray)):
        raw = bytes(raw_bytes_or_path)
    else:
        if isinstance(raw_bytes_or_path, (str, os.PathLike)) and "\0" not in os.fspath(raw_bytes_or_path) \
                and not os.path.lexists(raw_bytes_or_path):
            _pin_fail("kev_bytes_missing", f"saved KEV file not found: {os.fspath(raw_bytes_or_path)}")
        raw = _read_regular_file(raw_bytes_or_path)
    if not raw:
        _pin_fail("kev_bytes_missing", "KEV bytes are empty")
    if len(raw) > MAX_KEV_BYTES:
        _fail("saved KEV file exceeds size cap")
    return raw


def _pin_text(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        _pin_fail("kev_pin_malformed", f"{field} must be a non-empty string")
    return value


def _pin_sha(value, field: str) -> str:
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        _pin_fail("kev_pin_malformed", f"{field} must be 64 lowercase hex characters")
    return value


def _pin_count(value, field: str) -> int:
    if not _is_int(value) or value <= 0:
        _pin_fail("kev_pin_malformed", f"{field} must be a positive int")
    return value


def _pin_ts(value, field: str) -> datetime:
    try:
        return _parse_ts(value, field)
    except KevProvenanceError as exc:
        _pin_fail("kev_pin_malformed", str(exc))


def _exact_keys(obj, required, optional, label):
    if not isinstance(obj, dict):
        _pin_fail("kev_pin_malformed", f"{label} must be an object")
    keys = set(obj)
    missing, extra = sorted(required - keys), sorted(keys - required - optional)
    if missing or extra:
        _pin_fail("kev_pin_malformed", f"{label} keys mismatch: missing={missing} extra={extra}")


def _validate_source(src, index, reviewed, allowed_urls) -> dict:
    label = f"sources[{index}]"
    _exact_keys(src, SOURCE_REQUIRED_KEYS, SOURCE_OPTIONAL_KEYS, label)
    try:
        _check_url(src["final_url"], allowed_urls)
    except KevProvenanceError as exc:
        _pin_fail("kev_pin_malformed", f"{label}.final_url: {exc}")
    if not _is_int(src["http_status"]) or src["http_status"] != 200:
        _pin_fail("kev_pin_malformed", f"{label}.http_status must be the int 200")
    if _pin_ts(src["fetched_at"], f"{label}.fetched_at") > reviewed:
        _pin_fail("kev_pin_malformed", f"{label}.fetched_at is after reviewed_at")
    _pin_sha(src["sha256"], f"{label}.sha256")
    _pin_text(src["catalogVersion"], f"{label}.catalogVersion")
    _pin_count(src["count"], f"{label}.count")
    if "cve_set_sha256" in src:
        _pin_sha(src["cve_set_sha256"], f"{label}.cve_set_sha256")
    return dict(src)


def _load_pin_doc(path_or_mapping):
    if path_or_mapping is None:
        _pin_fail("kev_pin_missing", "no KEV pin supplied; the KEV check refuses without a reviewed pin")
    if isinstance(path_or_mapping, dict):
        doc = path_or_mapping
        canonical = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return doc, hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not isinstance(path_or_mapping, (str, os.PathLike)):
        _pin_fail("kev_pin_malformed", "pin must be a KevPin, a mapping or a file path")
    path = os.fspath(path_or_mapping)
    if not path or "\0" in path:
        _pin_fail("kev_pin_malformed", "pin path is empty or contains NUL")
    if not os.path.lexists(path):
        _pin_fail("kev_pin_missing", f"KEV pin file not found: {path}")
    try:
        raw = _read_regular_file(path)
    except KevProvenanceError as exc:
        _pin_fail("kev_pin_malformed", f"cannot read pin file: {exc}")
    if not raw or len(raw) > MAX_PIN_BYTES:
        _pin_fail("kev_pin_malformed", f"pin file size {len(raw)} outside 1..{MAX_PIN_BYTES}")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_dupes)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        _pin_fail("kev_pin_malformed", f"pin is not valid UTF-8 JSON without duplicate keys: {exc}")
    return doc, hashlib.sha256(raw).hexdigest()


def load_kev_pin(path_or_mapping, *, allowed_urls=None) -> KevPin:
    """Load and strictly validate a `sebaverse.kev-pin.v1` pin (KevPin, mapping or file path).

    Unknown or missing fields, a bad source record, fewer or more than two sources, a repeated or
    non-allowlisted URL, or reviewed_at >= pin_expires_at fail with kev_pin_malformed; sources (or the
    pin) that disagree on catalogVersion/count or on both byte sha256 and cveID-set digest fail with
    kev_sources_disagree. Expiry against the clock is checked by verify_against_pin, not here.
    """
    if type(path_or_mapping) is KevPin:
        if path_or_mapping._minted is not _PIN_MINT:
            _pin_fail("kev_pin_malformed", "KevPin objects must come from load_kev_pin")
        return path_or_mapping
    try:
        return _load_kev_pin(path_or_mapping, allowed_urls)
    except KevPinError:
        raise
    except (KevProvenanceError, OverflowError, ValueError, TypeError, AttributeError, KeyError,
            RecursionError, OSError, UnicodeError) as exc:
        raise KevPinError("kev_pin_malformed", f"{type(exc).__name__}: {exc}") from exc


def _load_kev_pin(path_or_mapping, allowed_urls) -> KevPin:
    doc, pin_sha = _load_pin_doc(path_or_mapping)
    _exact_keys(doc, PIN_REQUIRED_KEYS, PIN_OPTIONAL_KEYS, "pin")
    if doc["schema"] != PIN_SCHEMA:
        _pin_fail("kev_pin_malformed", f"schema must be {PIN_SCHEMA!r}")
    version = _pin_text(doc["catalogVersion"], "catalogVersion")
    _pin_ts(doc["dateReleased"], "dateReleased")
    count = _pin_count(doc["count"], "count")
    sha = _pin_sha(doc["sha256"], "sha256")
    _pin_text(doc["reviewer"], "reviewer")
    reviewed = _pin_ts(doc["reviewed_at"], "reviewed_at")
    expires = _pin_ts(doc["pin_expires_at"], "pin_expires_at")
    if not reviewed < expires:
        _pin_fail("kev_pin_malformed", "reviewed_at must be before pin_expires_at")
    previous = doc.get("previous_pin_sha256")
    if "previous_pin_sha256" in doc:
        _pin_sha(previous, "previous_pin_sha256")
    sources = doc["sources"]
    if not isinstance(sources, list) or len(sources) != 2:
        _pin_fail("kev_pin_malformed", "sources must be a list of exactly 2 records")
    srcs = tuple(_validate_source(s, i, reviewed, allowed_urls) for i, s in enumerate(sources))
    a, b = srcs
    earliest = min(_parse_ts(x["fetched_at"], "fetched_at") for x in srcs)
    if expires - earliest > timedelta(days=MAX_PIN_AGE_DAYS):
        _pin_fail("kev_pin_malformed",
                  f"pin_expires_at is more than {MAX_PIN_AGE_DAYS} days after the earliest source retrieval")
    if a["final_url"] == b["final_url"]:
        _pin_fail("kev_pin_malformed", "the two sources must be distinct allowlisted URLs")
    if a["catalogVersion"] != b["catalogVersion"] or a["count"] != b["count"]:
        _pin_fail("kev_sources_disagree", "sources disagree on catalogVersion or count")
    same_set = "cve_set_sha256" in a and "cve_set_sha256" in b and a["cve_set_sha256"] == b["cve_set_sha256"]
    if a["sha256"] != b["sha256"] and not same_set:
        _pin_fail("kev_sources_disagree", "sources agree on neither byte sha256 nor cveID-set digest")
    if version != a["catalogVersion"] or count != a["count"] or sha not in (a["sha256"], b["sha256"]):
        _pin_fail("kev_sources_disagree", "pin catalogVersion/count/sha256 do not match its sources")
    pin = KevPin(catalogVersion=version, dateReleased=doc["dateReleased"], count=count, sha256=sha,
                  sources=srcs, reviewer=doc["reviewer"], reviewed_at=doc["reviewed_at"],
                  pin_expires_at=doc["pin_expires_at"], previous_pin_sha256=previous, pin_sha256=pin_sha)
    object.__setattr__(pin, "_minted", _PIN_MINT)
    return pin


def _check_bytes_against_pin(raw: bytes, pin: KevPin, *, allowed_urls, min_count) -> frozenset:
    """Digest and catalog identity checks (no clock). Returns the pinned catalog's CVE id set."""
    if type(pin) is not KevPin or pin._minted is not _PIN_MINT:
        _pin_fail("kev_pin_malformed", "KevPin objects must come from load_kev_pin")
    if hashlib.sha256(raw).hexdigest() != pin.sha256:
        _pin_fail("kev_digest_mismatch", "KEV bytes do not hash to the pinned sha256")
    src = next((s for s in pin.sources if s["sha256"] == pin.sha256), None)
    if src is None:
        _pin_fail("kev_pin_malformed", "no pinned source carries the pinned sha256")
    try:
        parsed = parse_kev_bytes(raw, source_url=src["final_url"], fetched_at=src["fetched_at"],
                                 allowed_urls=allowed_urls, min_count=min_count)
    except KevPinError:
        raise
    except KevProvenanceError as exc:
        _pin_fail("kev_pin_malformed", f"pinned catalog bytes fail catalog checks: {exc}")
    for field in ("catalogVersion", "dateReleased", "count"):
        got, want = getattr(parsed, field), getattr(pin, field)
        if got != want or type(got) is not type(want):
            _pin_fail("kev_version_mismatch", f"catalog {field} {got!r} != pinned {want!r}")
    digest = cve_set_sha256(parsed.cve_ids)
    for s in pin.sources:
        if "cve_set_sha256" in s and s["cve_set_sha256"] != digest:
            _pin_fail("kev_digest_mismatch", "KEV cveID set does not match a pinned source cve_set_sha256")
    return parsed.cve_ids


@_typed_errors
def verify_against_pin(raw_bytes, pin, *, now: datetime, allowed_urls=None,
                       min_count: int = DEFAULT_MIN_COUNT) -> frozenset:
    """Fail closed unless `raw_bytes` (bytes or regular-file path) hash to pin.sha256, the parsed
    catalog's catalogVersion/dateReleased/count equal the pin's, and `now < pin_expires_at`.
    `min_count` stays a secondary sanity check. Returns the verified CVE id set."""
    pin = load_kev_pin(pin, allowed_urls=allowed_urls)
    _check_min_count(min_count)
    raw = _kev_raw(raw_bytes)
    if not isinstance(now, datetime) or now.tzinfo is None:
        _fail("now must be a timezone-aware datetime")
    if now.astimezone(timezone.utc) >= _parse_ts(pin.pin_expires_at, "pin_expires_at"):
        _pin_fail("kev_pin_expired", f"KEV pin expired at {pin.pin_expires_at}")
    return _check_bytes_against_pin(raw, pin, allowed_urls=allowed_urls, min_count=min_count)


def _version_key(version: str):
    if not _VERSION_RE.fullmatch(version):
        _pin_fail("kev_version_regression", f"catalogVersion {version!r} is not dotted numeric; cannot order")
    return tuple(int(p) for p in version.split("."))


@_typed_errors
def review_pin_change(old_pin, new_pin, old_raw, new_raw, *, allowed_urls=None,
                      min_count: int = DEFAULT_MIN_COUNT) -> dict:
    """Compare a proposed pin with the previous one for human review. Never accepts anything.

    Both byte sets must match their pins (digest and catalog identity; expiry is not checked here).
    Refuses (kev_version_regression) when catalogVersion or dateReleased goes backwards, and
    (kev_pin_chain_mismatch) when new_pin.previous_pin_sha256 is set but names a different pin.
    Returns added and removed CVE ids; removed ids are listed for a reviewer to explain against a
    CISA change note and are never auto-accepted.
    """
    old_pin = load_kev_pin(old_pin, allowed_urls=allowed_urls)
    new_pin = load_kev_pin(new_pin, allowed_urls=allowed_urls)
    old_ids = _check_bytes_against_pin(_kev_raw(old_raw), old_pin, allowed_urls=allowed_urls, min_count=min_count)
    new_ids = _check_bytes_against_pin(_kev_raw(new_raw), new_pin, allowed_urls=allowed_urls, min_count=min_count)
    if new_pin.previous_pin_sha256 is not None and new_pin.previous_pin_sha256 != old_pin.pin_sha256:
        _pin_fail("kev_pin_chain_mismatch", "new pin previous_pin_sha256 does not name the old pin")
    if _version_key(new_pin.catalogVersion) < _version_key(old_pin.catalogVersion):
        _pin_fail("kev_version_regression",
                  f"catalogVersion {new_pin.catalogVersion} is older than {old_pin.catalogVersion}")
    if _parse_ts(new_pin.dateReleased, "dateReleased") < _parse_ts(old_pin.dateReleased, "dateReleased"):
        _pin_fail("kev_version_regression",
                  f"dateReleased {new_pin.dateReleased} is older than {old_pin.dateReleased}")
    removed = sorted(old_ids - new_ids)
    return {
        "old_pin_sha256": old_pin.pin_sha256, "new_pin_sha256": new_pin.pin_sha256,
        "old_catalogVersion": old_pin.catalogVersion, "new_catalogVersion": new_pin.catalogVersion,
        "added": sorted(new_ids - old_ids), "removed": removed,
        "accepted": False, "requires_human_review": True,
        "note": ("Review aid only. Every removed id must be explained by a CISA change note before a "
                 "reviewer accepts the new pin; nothing here accepts or commits a pin."),
    }
