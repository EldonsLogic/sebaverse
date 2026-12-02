"""Bounded Linux direct-child handoff; no confinement or readability-cutoff claim."""

import array
from dataclasses import dataclass
import hmac
import os
import select
import socket
import struct
import time

from .release_gate import SourceIdentity
from .sealed_source import _close_descriptors, _measure_source, _required_seals, _verify_reader


class SourceChannelError(ValueError):
    """Fixed, content-free channel failure."""


class SourceChannelUnavailable(SourceChannelError):
    """Host primitives are unavailable."""


@dataclass(frozen=True, slots=True)
class PeerCredentials:
    pid: int
    uid: int
    gid: int

    def __post_init__(self):
        if (type(self.pid) is not int or not 1 <= self.pid <= 2**31 - 1
            or any(type(n) is not int or not 0 <= n <= 2**32 - 1 for n in (self.uid, self.gid))):
            raise SourceChannelError('invalid_argument')


class ReceivedSource:
    """One owned descriptor; caller serializes close and all borrowed use."""

    __slots__ = ('_fd',)

    def __init__(self, fd):
        self._fd = fd

    def fileno(self):
        if self._fd is None:
            raise SourceChannelError('source_invalid')
        return self._fd

    def close(self):
        fd, self._fd = self._fd, None
        if not _close_descriptors(fd):
            raise SourceChannelError('cleanup_failed')

    def __enter__(self):
        self.fileno()
        return self

    def __exit__(self, kind, value, traceback):
        if kind is None:
            self.close()
        else:
            # Preserve cancellation/control flow even when close is ambiguous.
            fd, self._fd = self._fd, None
            _close_descriptors(fd)


class _Failure(Exception):
    pass


_UCRED = struct.Struct('=iII')
_INT_BYTES = array.array('i').itemsize
_MAX_BUDGET_NS = 30_000_000_000


def _available():
    names = ('SO_PASSCRED', 'SCM_CREDENTIALS', 'SCM_RIGHTS', 'MSG_CMSG_CLOEXEC', 'MSG_DONTWAIT')
    try:
        if not all(hasattr(socket, name) for name in names):
            raise ValueError
        seals = _required_seals()
    except Exception:
        pass
    else:
        return seals
    raise _Failure('unavailable')


def create_channel():
    """Create borrowed-by-operation sockets; caller owns and closes both."""
    endpoints = ()
    failure = 'channel_io'
    complete = False
    try:
        _available()
        endpoints = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        for endpoint in endpoints:
            endpoint.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            endpoint.set_inheritable(False)
        complete = True
        return endpoints
    except _Failure as exc:
        failure = str(exc)
    except Exception:
        pass
    finally:
        if not complete:
            for endpoint in endpoints:
                try:
                    endpoint.close()
                except BaseException:
                    failure = 'cleanup_failed'
    error = SourceChannelUnavailable if failure == 'unavailable' else SourceChannelError
    raise error(failure) from None


def _remaining(deadline_ns):
    remaining = deadline_ns - time.monotonic_ns()
    if remaining <= 0:
        raise _Failure('channel_timeout')
    return remaining / 1_000_000_000


def _arguments(channel, expected, peer, deadline_ns):
    if (type(peer) is not PeerCredentials or type(expected) is not SourceIdentity
        or type(deadline_ns) is not int):
        raise _Failure('invalid_argument')
    try:
        peer = PeerCredentials(peer.pid, peer.uid, peer.gid)
        expected = SourceIdentity(expected.device, expected.inode, expected.byte_count, expected.sha256)
    except Exception:
        raise _Failure('invalid_argument') from None
    remaining = deadline_ns - time.monotonic_ns()
    if remaining > _MAX_BUDGET_NS:
        raise _Failure('invalid_argument')
    _remaining(deadline_ns)
    seals = _available()
    if type(channel) is not socket.socket:
        raise _Failure('channel_invalid')
    if (channel.family != socket.AF_UNIX
        or channel.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_DGRAM
        or channel.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) != 1):
        raise _Failure('channel_invalid')
    return expected, peer, seals


def _ready(channel, write, deadline_ns):
    while True:
        try:
            readable, writable, _ = select.select(
                [] if write else [channel], [channel] if write else [], [], _remaining(deadline_ns))
        except InterruptedError:
            continue
        if not (writable if write else readable):
            raise _Failure('channel_timeout')
        _remaining(deadline_ns)
        return


def _send(channel, marker, ancillary, deadline_ns):
    _ready(channel, True, deadline_ns)
    _remaining(deadline_ns)
    # Never resend after an uncertain or partial send.
    if channel.sendmsg([marker], ancillary, socket.MSG_DONTWAIT) != len(marker):
        raise _Failure('channel_io')
    _remaining(deadline_ns)


def _receive(channel, marker, rights_count, peer, deadline_ns, acquired):
    _ready(channel, False, deadline_ns)
    _remaining(deadline_ns)
    buffer_size = socket.CMSG_SPACE(_UCRED.size) + socket.CMSG_SPACE(2 * _INT_BYTES)
    data, ancillary, flags, _ = channel.recvmsg(
        4, buffer_size, socket.MSG_DONTWAIT | socket.MSG_CMSG_CLOEXEC)
    # Harvest every complete installed FD before considering any rejection.
    for level, kind, payload in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            values = array.array('i')
            values.frombytes(payload[:len(payload) - len(payload) % _INT_BYTES])
            acquired.extend(values)
    _remaining(deadline_ns)
    if data != marker or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        raise _Failure('channel_invalid')
    credentials = []
    rights_entries = 0
    for level, kind, payload in ancillary:
        if level != socket.SOL_SOCKET:
            raise _Failure('channel_invalid')
        if kind == socket.SCM_CREDENTIALS and len(payload) == _UCRED.size:
            credentials.append(_UCRED.unpack(payload))
        elif kind == socket.SCM_RIGHTS and len(payload) % _INT_BYTES == 0:
            rights_entries += 1
        else:
            raise _Failure('channel_invalid')
    if len(credentials) != 1 or len(acquired) != rights_count or rights_entries != bool(rights_count):
        raise _Failure('channel_invalid')
    if credentials[0] != (peer.pid, peer.uid, peer.gid):
        raise _Failure('peer_mismatch')


def _source(fd, expected, seals, deadline_ns):
    try:
        _verify_reader(fd, (expected.device, expected.inode), expected.byte_count, seals)
        if not hmac.compare_digest(_measure_source(fd, expected.byte_count), expected.sha256):
            raise ValueError
        _verify_reader(fd, (expected.device, expected.inode), expected.byte_count, seals)
    except Exception:
        pass
    else:
        _remaining(deadline_ns)
        return
    raise _Failure('source_invalid')


def _operate(channel, expected, peer, deadline_ns, source_fd, receiving):
    acquired = []
    failure = 'channel_io'
    result = None
    try:
        if not receiving and (type(source_fd) is not int or source_fd < 0):
            raise _Failure('invalid_argument')
        expected, peer, seals = _arguments(channel, expected, peer, deadline_ns)
        if receiving:
            _send(channel, b'SFR1', [], deadline_ns)
            _receive(channel, b'SFD1', 1, peer, deadline_ns, acquired)
            _source(acquired[0], expected, seals, deadline_ns)
            result = ReceivedSource(acquired[0])
            _remaining(deadline_ns)
            acquired.clear()  # Exactly one descriptor transfers to the owner.
        else:
            _receive(channel, b'SFR1', 0, peer, deadline_ns, acquired)
            _source(source_fd, expected, seals, deadline_ns)
            _send(channel, b'SFD1', [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [source_fd]))], deadline_ns)
        failure = None
    except _Failure as exc:
        failure = str(exc)
    except Exception:
        pass
    finally:
        if not _close_descriptors(*acquired):
            failure = 'cleanup_failed'
    if failure is not None:
        error = SourceChannelUnavailable if failure == 'unavailable' else SourceChannelError
        raise error(failure) from None
    return result


def send_source(channel, source_fd, expected, *, peer, deadline_ns):
    """Borrow source/channel; release only after authenticated ready message."""
    return _operate(channel, expected, peer, deadline_ns, source_fd, False)


def receive_source(channel, expected, *, peer, deadline_ns):
    """Authenticate the sender and return one owned, validated sealed reader."""
    return _operate(channel, expected, peer, deadline_ns, None, True)
