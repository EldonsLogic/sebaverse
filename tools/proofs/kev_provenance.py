"""KEV provenance capture and fail-closed validation (software-only, no network by default).

Saves the exact CISA KEV bytes plus a provenance record so a `kev_matches: N` result can be
re-verified later. Nothing here fetches; callers pass bytes or an injected fetcher.

Scope: a verified record proves the saved bytes are self-consistent (hash, counts, schema), large
enough, and fresh, and that the recorded URL is on an allowlist. It does NOT prove origin: nothing
is signed and the URL/fetched_at are unauthenticated metadata.
The default min_count floor (500) is only a sanity floor; release config should pin a floor near
the real catalog size or a specific catalogVersion/count. Every failure is a KevProvenanceError.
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
from dataclasses import dataclass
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
def verify_kev_provenance(record, raw_bytes_or_path, *, max_age_days, now: datetime | None = None,
                          allowed_urls=None, min_count: int = DEFAULT_MIN_COUNT) -> frozenset:
    """Re-verify a record against the saved bytes; returns the verified CVE id set or raises."""
    max_age_days = _check_max_age(max_age_days)
    _check_min_count(min_count)
    if not isinstance(record, dict):
        _fail("provenance record must be an object")
    if set(record) != RECORD_KEYS:
        _fail(f"record keys mismatch: missing={sorted(RECORD_KEYS - set(record))} "
              f"extra={sorted(set(record) - RECORD_KEYS)}")
    if isinstance(raw_bytes_or_path, (bytes, bytearray)):
        raw = bytes(raw_bytes_or_path)
    else:
        raw = _read_regular_file(raw_bytes_or_path)
        if len(raw) > MAX_KEV_BYTES:
            _fail("saved KEV file exceeds size cap")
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
    return fresh.cve_ids


@_typed_errors
def require_kev_for_gate(summary, raw_bytes_or_path, *, scanned_id_groups, max_age_days,
                         now: datetime | None = None, allowed_urls=None,
                         min_count: int = DEFAULT_MIN_COUNT) -> frozenset:
    """Refuse a scan summary unless its `kev_provenance` block verifies against saved bytes and
    its `kev_matches` equals the number of scanned findings hitting the verified KEV set.

    `scanned_id_groups`: one collection of CVE ids per finding (a bare str counts as one id),
    mirroring how summarize_scan counts a finding as a match if any of its ids is in KEV.
    """
    if not isinstance(summary, dict):
        _fail("summary must be an object")
    block = summary.get("kev_provenance")
    if block is None:
        _fail("summary has no kev_provenance block; kev_matches is unverifiable")
    if raw_bytes_or_path is None:
        _fail("saved KEV bytes are required to verify the summary")
    kev = verify_kev_provenance(block, raw_bytes_or_path, max_age_days=max_age_days, now=now,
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
