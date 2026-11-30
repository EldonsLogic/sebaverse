"""Own two read-only views of one immutable Linux source in a trusted process."""

import hashlib
import hmac
import os
import stat
import sys

from .keyless_transport import _check_source, _snapshot_expected

try:
    import fcntl
except ImportError:  # Non-POSIX hosts must still be able to deny this operation.
    fcntl = None


_PROC_FDS = '/proc/self/fd'
_BLOCK_BYTES = 64 * 1024


class SealedSourceError(ValueError):
    """Source creation or cleanup failed with a content-free reason code."""


class SealedSourceUnavailable(SealedSourceError):
    """The host has no qualified immutable-source primitive."""


def _close_descriptors(*descriptors):
    complete = True
    for fd in descriptors:
        if fd is not None:
            try:
                os.close(fd)
            except BaseException:
                # An ambiguous close must not be retried on this descriptor number.
                complete = False
    return complete


class _SealedSource:
    """Borrow handles while open. The trusted caller serializes use and close."""

    __slots__ = ('_descriptors', '_byte_count', '_sha256')

    def __init__(self, scanner, parser, byte_count, sha256):
        self._descriptors = (scanner, parser)
        self._byte_count = byte_count
        self._sha256 = sha256

    def _open_descriptors(self):
        if self._descriptors is None:
            raise SealedSourceError('source_closed')
        return self._descriptors

    @property
    def scanner_fd(self):
        return self._open_descriptors()[0]

    @property
    def parser_fd(self):
        return self._open_descriptors()[1]

    @property
    def byte_count(self):
        self._open_descriptors()
        return self._byte_count

    @property
    def sha256(self):
        self._open_descriptors()
        return self._sha256

    def __enter__(self):
        self._open_descriptors()
        return self

    def __exit__(self, _type, _value, _traceback):
        self.close()

    def close(self):
        descriptors, self._descriptors = self._descriptors, None
        if descriptors is not None and not _close_descriptors(*descriptors):
            raise SealedSourceError('source_cleanup_failed') from None


def _required_seals():
    names = ('F_SEAL_WRITE', 'F_SEAL_GROW', 'F_SEAL_SHRINK', 'F_SEAL_SEAL')
    if (
        sys.platform != 'linux' or fcntl is None
        or not all(hasattr(os, name) for name in ('memfd_create', 'MFD_CLOEXEC', 'MFD_ALLOW_SEALING', 'O_CLOEXEC', 'pread'))
        or not all(hasattr(fcntl, name) for name in (*names, 'F_ADD_SEALS', 'F_GET_SEALS'))
        or not os.path.isdir(_PROC_FDS)
    ):
        raise SealedSourceUnavailable('source_unavailable')
    return fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL


def _write_source(fd, data):
    remaining = memoryview(data)
    while remaining:
        written = os.write(fd, remaining)
        if not 0 < written <= len(remaining):
            raise ValueError
        remaining = remaining[written:]


def _source_identity(fd, size, seals):
    info = os.fstat(fd)
    if (
        not stat.S_ISREG(info.st_mode) or info.st_size != size
        or fcntl.fcntl(fd, fcntl.F_GET_SEALS) & seals != seals
        or os.get_inheritable(fd)
    ):
        raise ValueError
    return info.st_dev, info.st_ino


def _verify_reader(fd, identity, size, seals):
    if (
        _source_identity(fd, size, seals) != identity
        or fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY
        or os.lseek(fd, 0, os.SEEK_CUR) != 0
    ):
        raise ValueError


def _measure_source(fd, size):
    digest = hashlib.sha256()
    for offset in range(0, size, _BLOCK_BYTES):
        count = min(_BLOCK_BYTES, size - offset)
        chunk = os.pread(fd, count, offset)
        if len(chunk) != count:
            raise ValueError
        digest.update(chunk)
    return digest.hexdigest()


def create_source(data, expected):
    """Seal bounded PDF bytes and retain independent read-only Linux handles."""
    try:
        expected = _snapshot_expected(expected)
        _check_source(data, expected)
    except (RuntimeError, ValueError):
        pass
    else:
        return _create_validated(data, expected['byte_count'], expected['source_sha256'])
    raise SealedSourceError('source_invalid')


def _create_validated(data, size, sha256):
    seals = _required_seals()
    creator = scanner = parser = None
    failure = 'source_seal_failed'
    try:
        creator = os.memfd_create('sebaverse-source', os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        _write_source(creator, data)
        fcntl.fcntl(creator, fcntl.F_ADD_SEALS, seals)
        identity = _source_identity(creator, size, seals)
        path = f'{_PROC_FDS}/{creator}'
        scanner = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        _verify_reader(scanner, identity, size, seals)
        parser = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        _verify_reader(parser, identity, size, seals)
        if not hmac.compare_digest(_measure_source(scanner, size), sha256):
            raise ValueError
        owner = _SealedSource(scanner, parser, size, sha256)
        # Disown the creator before close so an ambiguous result is never retried.
        writable, creator = creator, None
        if _close_descriptors(writable):
            scanner = parser = None
            return owner
        failure = 'source_cleanup_failed'
    except BaseException:
        # Raise outside the handler so the OS or source error is not retained.
        pass
    finally:
        if not _close_descriptors(creator, scanner, parser):
            failure = 'source_cleanup_failed'
    raise SealedSourceError(failure) from None
