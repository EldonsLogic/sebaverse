"""Original, in-memory DEV-010 / R040 scanner-path preparation fixtures.

These bytes are test inputs, never scanner evidence or clean/detection verdicts.
No scanner runs, assets are approved, or files are written here. The test-only
hash rule is separate from vendor definitions and must never ship as one.
"""

from dataclasses import dataclass
import hashlib
import json


CLEAN_CANDIDATE_FILENAME = "Sebaverse.TestOnly.CleanCandidate.pdf"
DETECTION_TARGET_FILENAME = "Sebaverse.TestOnly.DetectionTarget.pdf"
HASH_RULE_FILENAME = "Sebaverse.TestOnly.DetectionTarget.hdb"
TEST_SIGNATURE_NAME = "Sebaverse.TestOnly.AuthoredPDF"
MAX_BUNDLE_BYTES = 8192


@dataclass(frozen=True, slots=True)
class FixtureArtifact:
    filename: str
    content: bytes


@dataclass(frozen=True, slots=True)
class SyntheticFixtureBundle:
    artifacts: tuple[FixtureArtifact, ...]
    manifest: bytes


def _authored_pdf(text: bytes) -> bytes:
    """Build our fixed one-page ASCII PDF with computed lengths and offsets."""
    stream = b"BT /F1 12 Tf 24 80 Td (" + text + b") Tj ET\n"
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 120] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii")
        + b" >>\nstream\n" + stream + b"endstream",
    )
    parts = [b"%PDF-1.4\n% Sebaverse original synthetic fixture\n"]
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(sum(map(len, parts)))
        parts.append(str(number).encode("ascii") + b" 0 obj\n" + body + b"\nendobj\n")
    xref_offset = sum(map(len, parts))
    parts.append(b"xref\n0 6\n0000000000 65535 f \n")
    parts.extend(f"{offset:010d} 00000 n \n".encode("ascii") for offset in offsets)
    parts.append(
        b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"
        + str(xref_offset).encode("ascii") + b"\n%%EOF\n"
    )
    return b"".join(parts)


def build_synthetic_fixture_bundle() -> SyntheticFixtureBundle:
    """Return deterministic immutable bytes, without IO or a scanner verdict.

    Names describe intended future test roles only. Neither PDF has been
    scanned by this function. MD5 is required by the test-only ClamAV HDB
    format; SHA-256 binds every artifact in the separate manifest.
    """
    clean = _authored_pdf(b"Sebaverse original clean candidate test input.")
    target = _authored_pdf(b"Sebaverse original distinct detection target test input.")
    rule = (
        f"{hashlib.md5(target, usedforsecurity=False).hexdigest()}:"
        f"{len(target)}:{TEST_SIGNATURE_NAME}\n"
    ).encode("ascii")
    artifacts = (
        FixtureArtifact(CLEAN_CANDIDATE_FILENAME, clean),
        FixtureArtifact(DETECTION_TARGET_FILENAME, target),
        FixtureArtifact(HASH_RULE_FILENAME, rule),
    )
    manifest = json.dumps(
        {
            "schema": "Sebaverse.TestOnly.ScannerFixtureBundle.v1",
            "status": "unscanned-test-inputs-no-verdict",
            "artifacts": [
                {
                    "filename": artifact.filename,
                    "size_bytes": len(artifact.content),
                    "sha256": hashlib.sha256(artifact.content).hexdigest(),
                }
                for artifact in artifacts
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii") + b"\n"
    if len(manifest) + sum(len(item.content) for item in artifacts) >= MAX_BUNDLE_BYTES:
        raise ValueError("Synthetic fixture bundle exceeds its fixed size envelope")
    return SyntheticFixtureBundle(artifacts, manifest)
