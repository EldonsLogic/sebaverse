"""Synthetic contract checks for the disabled keyless PDF extraction core."""

import inspect
import subprocess
import sys
from pathlib import Path

import pytest

from modules.ingestion.contracts import MAX_BYTES, MAX_PAGES, MAX_TEXT, canonical
from workers.parser import digital_pdf, keyless_pdf

from .test_digital_pdf import (
    OTHER_ID,
    PDF,
    PRIVATE_MARKER,
    Document,
    assert_private_failure,
    binding,
    never_open,
)


def extract(factory, *, data=PDF, expected=None, clock=lambda: 0):
    return keyless_pdf.extract_source(
        data, binding(data) if expected is None else expected,
        document_factory=factory, clock=clock,
    )


def assert_closed_first_page(doc):
    assert doc.events == [
        ("open-page", 0), ("close-text", 0), ("close-page", 0), ("close-document",),
    ]


def assert_no_callback_exception(error):
    assert_private_failure(error)
    pending = [error.value]
    seen = set()
    while pending:
        attached = pending.pop()
        if attached is not None and id(attached) not in seen:
            seen.add(id(attached))
            assert isinstance(attached, keyless_pdf.ExtractionError)
            assert PRIVATE_MARKER not in str(attached)
            pending.extend([attached.__cause__, attached.__context__])


def test_extract_uses_only_source_provenance_and_internal_callbacks(monkeypatch):
    parameters = inspect.signature(keyless_pdf.extract_source).parameters
    assert list(parameters) == ["data", "expected", "document_factory", "clock"]
    assert parameters["document_factory"].kind == inspect.Parameter.KEYWORD_ONLY
    assert parameters["document_factory"].default is None
    assert parameters["clock"].kind == inspect.Parameter.KEYWORD_ONLY
    assert keyless_pdf.ExtractionError is digital_pdf.ExtractionError
    assert keyless_pdf.RuntimeUnavailable is digital_pdf.RuntimeUnavailable

    def reject_signed_path(*args, **kwargs):
        pytest.fail("Keyless extractor called the signed fixture or verifier")

    for name in ("run_job", "_verify", "verify_manifest"):
        monkeypatch.setattr(digital_pdf, name, reject_signed_path)
    assert extract(lambda data: Document("Authored text"))["quality"] == "needs_review"


def test_default_denial_does_not_import_native_runtime():
    script = """
import importlib.abc
import sys
sys.path.insert(0, "backend")

class DenyRuntimeImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"pypdfium2", "pypdfium2_raw", "django", "psycopg"}:
            raise AssertionError(f"unexpected worker import: {fullname}")

sys.meta_path.insert(0, DenyRuntimeImports())
from workers.parser import keyless_pdf
from tests.ingestion.test_digital_pdf import PDF, binding

try:
    keyless_pdf.extract_source(PDF, binding())
except keyless_pdf.RuntimeUnavailable as error:
    assert str(error) == "runtime_unavailable"
else:
    raise AssertionError("Default extraction was not denied")
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[3], check=True, timeout=10,
    )


@pytest.mark.parametrize("changes", [
    {"object_id": "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"},
    {"dispatch_id": "/unexpected"},
    {"source_sha256": "A" * 64},
    {"generation": True},
    {"byte_count": True},
    {"byte_count": MAX_BYTES + 1},
    {"scope_digest": "invalid-digest"},
    {"parser_id": "unreviewed-parser"},
    {"media_type": "image/png"},
    {"scanner_id": "unreviewed-scanner"},
    {"signature": "a" * 64},
])
def test_rejects_malformed_or_extended_provenance_without_opening(changes):
    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_expected$"):
        extract(never_open, expected={**binding(), **changes})


@pytest.mark.parametrize("bad_expected", [{}, [], {"payload": {}, "signature": "0" * 64}])
def test_rejects_invalid_provenance_shape_without_opening(bad_expected):
    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_expected$"):
        extract(never_open, expected=bad_expected)


@pytest.mark.parametrize(("data", "expected", "reason"), [
    (bytearray(PDF), binding(), "source_size_mismatch"),
    (PDF[:-1], binding(), "source_size_mismatch"),
    (b"%PDF?" + PDF[5:], binding(b"%PDF?" + PDF[5:]), "source_type_mismatch"),
    (PDF[:-1] + b"X", binding(), "source_hash_mismatch"),
])
def test_validates_exact_immutable_pdf_bytes_before_opening(data, expected, reason):
    with pytest.raises(keyless_pdf.ExtractionError, match=f"^{reason}$"):
        extract(never_open, data=data, expected=expected)


@pytest.mark.parametrize("mutator", ["first-clock", "factory"])
def test_provenance_snapshot_precedes_each_callback(mutator):
    expected = binding()
    original = expected.copy()
    doc = Document("Authored page")
    clock_calls = 0

    def mutate():
        expected.update(object_id=OTHER_ID, generation=42, source_sha256="0" * 64)
        expected.pop("scope_digest")

    def clock():
        nonlocal clock_calls
        clock_calls += 1
        if clock_calls == 1 and mutator == "first-clock":
            mutate()
        return 0

    def factory(data):
        assert data is PDF
        if mutator == "factory":
            mutate()
        return doc

    result = extract(factory, expected=expected, clock=clock)
    assert expected != original
    assert result == {
        **{k: v for k, v in original.items() if k not in {"scope_digest", "byte_count"}},
        "quality": "needs_review",
        "page_count": 1,
        "blocks": [{"page": 1, "anchor": "p1-c0", "text": "Authored page"}],
    }
    assert_closed_first_page(doc)


def test_clock_cannot_repair_malformed_provenance():
    expected = {**binding(), "generation": True}

    def clock():
        expected["generation"] = 1
        return 0

    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_expected$"):
        extract(never_open, expected=expected, clock=clock)


def test_preserves_arabic_german_and_notation_through_chunking():
    texts = (
        "اِحْسِبْ ص = −٢٫٥ + ⁦x²⁩، ثم تحقّق.\r\n" * 70,
        "Prüfe: fu\u0308nf · x ≤ 3,5.\tÜberprüfe die Lösung.\n",
    )
    doc = Document(*texts)
    result = extract(lambda data: doc)
    assert result["quality"] == "needs_review"
    assert result["page_count"] == 2
    for page, text in enumerate(texts, start=1):
        blocks = [b for b in result["blocks"] if b["page"] == page]
        assert "".join(b["text"] for b in blocks) == text
        assert [b["anchor"] for b in blocks] == [
            f"p{page}-c{offset}" for offset in range(0, len(text), 2000)
        ]
    assert len(doc.pages[0].text_page.requests) >= 2
    assert doc.events == [
        ("open-page", 0), ("close-text", 0), ("close-page", 0),
        ("open-page", 1), ("close-text", 1), ("close-page", 1), ("close-document",),
    ]


@pytest.mark.parametrize("count", [0, True, MAX_PAGES + 1])
def test_bounds_reported_page_count_and_closes_document(monkeypatch, count):
    doc = Document("Authored page")
    monkeypatch.setattr(doc, "__len__", lambda: count)
    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_page_count$"):
        extract(lambda data: doc)
    assert doc.events == [("close-document",)]


def test_total_character_limit_applies_across_pages():
    doc = Document("ع" * (MAX_TEXT // 2), "ß" * (MAX_TEXT // 2 + 1))
    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_character_count$"):
        extract(lambda data: doc)
    assert doc.pages[0].text_page.requests
    assert doc.pages[1].text_page.requests == []
    assert doc.events[-3:] == [("close-text", 1), ("close-page", 1), ("close-document",)]


def test_block_limit_stops_later_text_requests_and_closes_handles(monkeypatch):
    monkeypatch.setattr(digital_pdf, "_MAX_BLOCKS", 1)
    doc = Document("a" * 2001, "Must not open")
    with pytest.raises(keyless_pdf.ExtractionError, match="^too_many_blocks$"):
        extract(lambda data: doc)
    assert doc.pages[0].text_page.requests == [(0, 2000)]
    assert_closed_first_page(doc)


def test_serialized_output_limit_counts_utf8_bytes_and_closes_handles(monkeypatch):
    import modules.ingestion.contracts as contracts

    allowance = len(canonical(extract(lambda data: Document("e" * 900))))
    monkeypatch.setattr(contracts, "MAX_OUTPUT", allowance)
    monkeypatch.setattr(digital_pdf, "MAX_OUTPUT", allowance)
    monkeypatch.setattr(keyless_pdf, "MAX_OUTPUT", allowance, raising=False)
    assert extract(lambda data: Document("e" * 900))["quality"] == "needs_review"
    doc = Document("é" * 900)
    with pytest.raises(keyless_pdf.ExtractionError):
        extract(lambda data: doc)
    assert_closed_first_page(doc)


@pytest.mark.parametrize(("rendered", "reason"), [
    ("", "page_without_text"),
    (" \r\n\t", "page_without_text"),
    ("x\x00", "invalid_result"),
    ("x\ud800", "invalid_result"),
])
def test_blank_or_unrepresentable_text_holds_result_and_closes_handles(rendered, reason):
    doc = Document(rendered)
    with pytest.raises(keyless_pdf.ExtractionError, match=f"^{reason}$"):
        extract(lambda data: doc)
    assert_closed_first_page(doc)


@pytest.mark.parametrize("sample", [
    None, "0", True, False, -1, float("nan"), float("inf"), -float("inf"),
    2**53 + 1, 10**400, float(2**54),
])
def test_invalid_starting_clock_denies_before_factory(sample):
    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_clock$"):
        extract(never_open, clock=lambda: sample)


def test_clock_exception_is_sanitized_and_denies_before_factory():
    def clock():
        raise RuntimeError(PRIVATE_MARKER)

    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_clock$") as error:
        extract(never_open, clock=clock)
    assert_no_callback_exception(error)


def test_deadline_at_upper_clock_boundary_closes_new_document():
    doc = Document("Must not open a page")
    now = 2**53 - 10

    def factory(data):
        nonlocal now
        now += 10
        return doc

    with pytest.raises(keyless_pdf.ExtractionError, match="^deadline_exceeded$"):
        extract(factory, clock=lambda: now)
    assert doc.events == [("close-document",)]


@pytest.mark.parametrize(("sample", "reason"), [
    (109.999, None),
    (110.0, "deadline_exceeded"),
    (106, "clock_rollback"),
    (float("nan"), "invalid_clock"),
])
def test_clock_after_text_call_is_relative_to_start_and_previous_sample(
    monkeypatch, sample, reason,
):
    doc = Document("Authored page")
    now = 100
    text_page = doc.pages[0].text_page
    get_text_range = text_page.get_text_range

    def factory(data):
        nonlocal now
        now = 107
        return doc

    def read_text(**kwargs):
        nonlocal now
        now = sample
        return get_text_range(**kwargs)

    monkeypatch.setattr(text_page, "get_text_range", read_text)
    if reason is None:
        assert extract(factory, clock=lambda: now)["quality"] == "needs_review"
    else:
        with pytest.raises(keyless_pdf.ExtractionError, match=f"^{reason}$"):
            extract(factory, clock=lambda: now)
    assert text_page.requests == [(0, len("Authored page"))]
    assert_closed_first_page(doc)


def test_expiry_during_final_close_cannot_return_success(monkeypatch):
    doc = Document("Authored page")
    now = 100
    close = doc.close

    def close_document():
        nonlocal now
        close()
        now = 110

    monkeypatch.setattr(doc, "close", close_document)
    with pytest.raises(keyless_pdf.ExtractionError, match="^deadline_exceeded$"):
        extract(lambda data: doc, clock=lambda: now)
    assert_closed_first_page(doc)


def test_clock_failure_after_character_count_closes_resources_without_fetch(monkeypatch):
    doc = Document("Must not fetch text", "Must not open")
    text_page = doc.pages[0].text_page
    clock_failed = False

    def count_chars():
        nonlocal clock_failed
        clock_failed = True
        return len(text_page.text)

    def clock():
        if clock_failed:
            raise OSError(PRIVATE_MARKER)
        return 0

    monkeypatch.setattr(text_page, "count_chars", count_chars)
    with pytest.raises(keyless_pdf.ExtractionError, match="^invalid_clock$") as error:
        extract(lambda data: doc, clock=clock)
    assert_no_callback_exception(error)
    assert text_page.requests == []
    assert_closed_first_page(doc)


@pytest.mark.parametrize(("operation", "reason"), [
    ("get_text_range", "native_failure"), ("close", "cleanup_failed"),
])
def test_native_failures_are_private_and_resources_close(monkeypatch, operation, reason):
    doc = Document("Authored page", "Must not open")
    text_page = doc.pages[0].text_page

    def fail(**kwargs):
        if operation == "close":
            doc.events.append(("close-text", 0))
        raise OSError(PRIVATE_MARKER)

    monkeypatch.setattr(text_page, operation, fail)
    with pytest.raises(keyless_pdf.ExtractionError, match=f"^{reason}$") as error:
        extract(lambda data: doc)
    assert_no_callback_exception(error)
    assert_closed_first_page(doc)
