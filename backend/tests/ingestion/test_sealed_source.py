"""Contract tests and Linux kernel checks for trusted sealed source backing."""

import errno
import hashlib
import mmap
import os
import stat
import sys
import traceback
from types import SimpleNamespace

import pytest

from modules.ingestion.contracts import MAX_BYTES
from workers.parser import sealed_source
from workers.parser.sealed_source import SealedSourceError, SealedSourceUnavailable, create_source

from .test_digital_pdf import binding


PRIVATE_MARKER = "authored-source-detail"
PDF = b"%PDF-1.0\n" + PRIVATE_MARKER.encode()
LINUX_ONLY = pytest.mark.skipif(sys.platform != "linux", reason="Actual Linux memfd behavior required")


def private_error(caught, code):
    error = caught.value
    assert str(error) == code
    assert PRIVATE_MARKER not in "".join(traceback.format_exception(error))
    assert error.__cause__ is None
    assert error.__context__ is None


def assert_closed(*descriptors):
    for fd in descriptors:
        with pytest.raises(OSError) as caught:
            os.fstat(fd)
        assert caught.value.errno == errno.EBADF


class ObservedOS:
    """Use real operations except the single syscall a test explicitly replaces."""

    def __init__(self):
        self.creator = None
        self.creator_identity = None
        self.opened = []
        self.close_calls = []

    def __getattr__(self, name):
        return getattr(os, name)

    def memfd_create(self, *args, **kwargs):
        self.creator = os.memfd_create(*args, **kwargs)
        backing = os.fstat(self.creator)
        self.creator_identity = backing.st_dev, backing.st_ino
        return self.creator

    def open(self, *args, **kwargs):
        descriptor = os.open(*args, **kwargs)
        self.opened.append(descriptor)
        return descriptor

    def close(self, fd):
        self.close_calls.append(fd)
        os.close(fd)


@pytest.fixture
def observed(monkeypatch):
    calls = ObservedOS()
    monkeypatch.setattr(sealed_source, "os", calls)
    return calls


@pytest.mark.parametrize(("data", "expected"), [
    pytest.param(bytearray(PDF), binding(PDF), id="mutable-source"),
    pytest.param(PDF[:-1], binding(PDF), id="wrong-length"),
    pytest.param(PDF[:-1] + b"x", binding(PDF), id="wrong-digest"),
    pytest.param(b"%NOT-" + PDF[5:], binding(b"%NOT-" + PDF[5:]), id="wrong-signature"),
    pytest.param(PDF, {}, id="missing-fields"),
    pytest.param(PDF, {**binding(PDF), "path": PRIVATE_MARKER}, id="extra-field"),
    pytest.param(PDF, {**binding(PDF), "scope_digest": PRIVATE_MARKER}, id="bad-scope"),
    pytest.param(PDF, {**binding(PDF), "generation": True}, id="bool-generation"),
    pytest.param(PDF, {**binding(PDF), "byte_count": MAX_BYTES + 1}, id="oversize-claim"),
])
def test_invalid_inputs_fail_before_memfd_allocation(data, expected, observed, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Rejected input reached anonymous source allocation")

    monkeypatch.setattr(observed, "memfd_create", unexpected)
    with pytest.raises(SealedSourceError) as caught:
        create_source(data, expected)
    private_error(caught, "source_invalid")
    assert observed.creator is None
    assert observed.opened == []
    assert observed.close_calls == []


def test_non_exact_field_key_denied_before_comparison_or_allocation(observed, monkeypatch):
    class NonExactKey(str):
        __hash__ = str.__hash__

        def __eq__(self, other):
            pytest.fail("Source producer compared a non-exact metadata key")

    def unexpected(*args, **kwargs):
        pytest.fail("Rejected input reached anonymous source allocation")

    monkeypatch.setattr(observed, "memfd_create", unexpected)
    expected = {
        NonExactKey(name) if name == "scope_digest" else name: value
        for name, value in binding(PDF).items()
    }
    with pytest.raises(SealedSourceError) as caught:
        create_source(PDF, expected)
    private_error(caught, "source_invalid")


def test_non_linux_platform_denies_without_allocation(observed, monkeypatch):
    # On Darwin, use the actual platform. On Linux, exercise the same refusal branch.
    if sys.platform == "linux":
        monkeypatch.setattr(sealed_source, "sys", SimpleNamespace(platform="darwin"))

    def unexpected(*args, **kwargs):
        pytest.fail("Unsupported platform reached anonymous source allocation")

    monkeypatch.setattr(observed, "memfd_create", unexpected)
    with pytest.raises(SealedSourceUnavailable) as caught:
        create_source(PDF, binding(PDF))
    private_error(caught, "source_unavailable")
    assert observed.opened == []


@LINUX_ONLY
@pytest.mark.parametrize("feature", ["memfd_create", "F_SEAL_WRITE"])
def test_linux_missing_prerequisite_fails_closed(feature, monkeypatch):
    import fcntl

    with monkeypatch.context() as missing:
        module = os if feature == "memfd_create" else fcntl
        missing.delattr(module, feature)
        with pytest.raises(SealedSourceUnavailable) as caught:
            create_source(PDF, binding(PDF))
    private_error(caught, "source_unavailable")


@LINUX_ONLY
def test_linux_read_only_handles_share_sealed_inode_and_independent_positions(observed):
    import fcntl

    with create_source(PDF, binding(PDF)) as source:
        scanner_fd, parser_fd = source.scanner_fd, source.parser_fd
        expected_seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
        assert source.byte_count == len(PDF)
        assert source.sha256 == hashlib.sha256(PDF).hexdigest()
        assert observed.creator is not None
        assert scanner_fd != parser_fd
        assert observed.close_calls.count(observed.creator) == 1
        assert_closed(observed.creator)

        scanner_stat, parser_stat = os.fstat(scanner_fd), os.fstat(parser_fd)
        assert stat.S_ISREG(scanner_stat.st_mode) and stat.S_ISREG(parser_stat.st_mode)
        assert (scanner_stat.st_dev, scanner_stat.st_ino) == observed.creator_identity
        assert (parser_stat.st_dev, parser_stat.st_ino) == observed.creator_identity
        assert scanner_stat.st_size == parser_stat.st_size == len(PDF)
        for fd in (scanner_fd, parser_fd):
            assert fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
            assert fcntl.fcntl(fd, fcntl.F_GET_SEALS) & expected_seals == expected_seals
            assert os.get_inheritable(fd) is False
            assert os.lseek(fd, 0, os.SEEK_CUR) == 0
            with pytest.raises(OSError) as write_denied:
                os.write(fd, b"x")
            assert write_denied.value.errno == errno.EBADF

        prefix = os.read(scanner_fd, 5)
        assert prefix == b"%PDF-"
        assert os.lseek(parser_fd, 0, os.SEEK_CUR) == 0
        assert prefix + os.read(scanner_fd, len(PDF)) == os.read(parser_fd, len(PDF)) == PDF
        assert os.read(scanner_fd, 1) == os.read(parser_fd, 1) == b""

    assert_closed(scanner_fd, parser_fd)
    attempted_closes = observed.close_calls.copy()
    source.close()
    assert observed.close_calls == attempted_closes
    for prop in ("scanner_fd", "parser_fd", "byte_count", "sha256"):
        with pytest.raises(SealedSourceError) as caught:
            getattr(source, prop)
        private_error(caught, "source_closed")


@LINUX_ONLY
def test_linux_seals_stop_writes_even_through_a_controlled_read_write_alias():
    import fcntl

    with create_source(PDF, binding(PDF)) as source:
        alias = os.open(f"/proc/self/fd/{source.scanner_fd}", os.O_RDWR | os.O_CLOEXEC)
        try:
            aliased, original = os.fstat(alias), os.fstat(source.scanner_fd)
            assert (aliased.st_dev, aliased.st_ino) == (original.st_dev, original.st_ino)
            assert fcntl.fcntl(alias, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDWR
            for operation in (
                lambda: os.pwrite(alias, b"x", 0),
                lambda: os.ftruncate(alias, len(PDF) + 1),
                lambda: os.ftruncate(alias, len(PDF) - 1),
                lambda: fcntl.fcntl(alias, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE),
            ):
                with pytest.raises(OSError) as caught:
                    operation()
                assert caught.value.errno == errno.EPERM
            with pytest.raises(OSError) as caught:
                with mmap.mmap(alias, len(PDF), flags=mmap.MAP_SHARED, prot=mmap.PROT_READ | mmap.PROT_WRITE):
                    pytest.fail("Sealed backing allowed a shared writable mapping")
            assert caught.value.errno in {errno.EPERM, errno.EACCES}
            assert os.pread(alias, len(PDF), 0) == PDF
        finally:
            os.close(alias)


@LINUX_ONLY
def test_linux_accepts_exact_source_cap_and_writes_after_a_short_write(observed, monkeypatch):
    largest = b"%PDF-" + b"x" * (MAX_BYTES - 5)
    original_write = os.write
    sizes = []

    def short_write_once(fd, data):
        sizes.append(len(data))
        return original_write(fd, data[:3] if len(sizes) == 1 else data)

    monkeypatch.setattr(observed, "write", short_write_once)
    with create_source(largest, binding(largest)) as source:
        assert source.byte_count == MAX_BYTES
        assert source.sha256 == hashlib.sha256(largest).hexdigest()
        assert 1 < len(sizes) and all(0 < size <= MAX_BYTES for size in sizes)
        assert os.pread(source.scanner_fd, 5, 0) == b"%PDF-"
        assert os.pread(source.parser_fd, 1, MAX_BYTES - 1) == b"x"


@LINUX_ONLY
@pytest.mark.parametrize("fault", [
    "zero-write", "write-after-prefix", "seal", "second-reopen", "identity", "offset", "measured-hash",
])
def test_linux_constructor_failure_leaves_no_acquired_descriptor(fault, observed, monkeypatch):
    import fcntl

    original_fcntl = fcntl.fcntl
    writes = 0
    reopen = observed.open

    def bad_write(fd, data):
        nonlocal writes
        writes += 1
        if fault == "zero-write":
            return 0
        if writes == 1:
            return os.write(fd, data[:3])
        raise OSError(errno.EIO, PRIVATE_MARKER)

    def bad_seal(fd, command, *args):
        if command == fcntl.F_ADD_SEALS:
            raise OSError(errno.EIO, PRIVATE_MARKER)
        return original_fcntl(fd, command, *args)

    def reopen_with_fault(path, flags, *args, **kwargs):
        if fault == "second-reopen" and observed.opened:
            raise OSError(errno.EIO, PRIVATE_MARKER)
        fd = reopen(path, flags, *args, **kwargs)
        if fault == "offset":
            os.lseek(fd, 1, os.SEEK_SET)
        return fd

    def different_identity(fd):
        info = os.fstat(fd)
        if fd not in observed.opened:
            return info
        fields = list(info)
        fields[stat.ST_INO] = info.st_ino + 1
        return os.stat_result(fields)

    def changed_measurement(fd, count, offset):
        result = os.pread(fd, count, offset)
        return result[:-1] + b"x" if result and offset == 0 else result

    if fault in ("zero-write", "write-after-prefix"):
        monkeypatch.setattr(observed, "write", bad_write)
    elif fault == "seal":
        monkeypatch.setattr(fcntl, "fcntl", bad_seal)
    elif fault in ("second-reopen", "offset"):
        monkeypatch.setattr(observed, "open", reopen_with_fault)
    elif fault == "identity":
        monkeypatch.setattr(observed, "fstat", different_identity)
    else:
        monkeypatch.setattr(observed, "pread", changed_measurement)

    with pytest.raises(SealedSourceError) as caught:
        create_source(PDF, binding(PDF))
    private_error(caught, "source_seal_failed")
    assert observed.creator is not None
    assert observed.close_calls.count(observed.creator) == 1
    if fault in ("second-reopen", "identity", "offset"):
        assert len(observed.opened) == 1
    if fault == "write-after-prefix":
        assert writes == 2
    assert_closed(observed.creator, *observed.opened)


@LINUX_ONLY
@pytest.mark.parametrize("during_create", [False, True], ids=["owner-close", "constructor-close"])
def test_linux_close_error_invalidates_ownership_and_attempts_other_closures(during_create, observed, monkeypatch):
    close = observed.close

    def close_and_signal_error(fd):
        close(fd)
        failed = observed.creator if during_create else scanner_fd
        if fd == failed:
            raise OSError(errno.EINTR, PRIVATE_MARKER)

    if during_create:
        monkeypatch.setattr(observed, "close", close_and_signal_error)
        with pytest.raises(SealedSourceError) as caught:
            create_source(PDF, binding(PDF))
        private_error(caught, "source_cleanup_failed")
        assert observed.creator is not None
        assert observed.close_calls.count(observed.creator) == 1
    else:
        source = create_source(PDF, binding(PDF))
        scanner_fd, parser_fd = source.scanner_fd, source.parser_fd
        monkeypatch.setattr(observed, "close", close_and_signal_error)
        with pytest.raises(SealedSourceError) as caught:
            source.close()
        private_error(caught, "source_cleanup_failed")
        assert observed.close_calls.count(scanner_fd) == observed.close_calls.count(parser_fd) == 1
        closed = observed.close_calls.copy()
        source.close()
        assert observed.close_calls == closed
        for prop in ("scanner_fd", "parser_fd", "byte_count", "sha256"):
            with pytest.raises(SealedSourceError) as caught:
                getattr(source, prop)
            private_error(caught, "source_closed")

    assert_closed(observed.creator, *observed.opened)
