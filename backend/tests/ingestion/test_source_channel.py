"""Independent DEV-010 source-channel contract tests; Linux proof is explicit."""
from array import array
from contextlib import contextmanager
from dataclasses import asdict, FrozenInstanceError, replace
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace

import pytest

from workers.parser import source_channel as channel, sealed_source
from workers.parser.release_gate import SourceIdentity, ReleaseGate, ReleaseGateError
from workers.parser.sealed_source import create_source
from .test_release_gate import make_expected, register, DISPATCH_A, OWNER_A, wall, monotonic

PDF = b'%PDF-1.4\nauthored-channel-synthetic-data'
LINUX = pytest.mark.skipif(sys.platform != 'linux', reason='Actual Linux credentials, memfd seals and SCM_RIGHTS required')
CHILD = Path(__file__).with_name('fixtures') / 'source_channel_child.py'


def deadline(seconds=2):
    return time.monotonic_ns() + int(seconds * 1_000_000_000)


def self_peer():
    return channel.PeerCredentials(os.getpid(), os.getuid(), os.getgid())


def identity(fd):
    info = os.fstat(fd)
    return SourceIdentity(info.st_dev, info.st_ino, info.st_size, hashlib.sha256(PDF).hexdigest())


def private_error(error, code):
    assert str(error) == code
    assert error.__cause__ is None and error.__context__ is None
    assert 'authored-channel-synthetic-data' not in ''.join(traceback.format_exception(error))


@contextmanager
def pair():
    left, right = channel.create_channel()
    try:
        yield left, right
    finally:
        left.close()
        right.close()


@contextmanager
def child(endpoint, tmp_path):
    # Source allocation MUST happen inside this context, after Popen returns.
    process = subprocess.Popen([sys.executable, '-I', str(CHILD), str(endpoint.fileno())],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env={'LANG': 'C', 'LC_ALL': 'C'}, cwd=tmp_path,
                               close_fds=True, pass_fds=(endpoint.fileno(),))
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)
        for pipe in (process.stdin, process.stdout, process.stderr):
            pipe.close()


def configure(process, expected, *, parent=None):
    payload = json.dumps({'source': asdict(expected), 'peer': asdict(parent or self_peer())}).encode() + b'\n'
    assert len(payload) < 4096
    process.stdin.write(payload)
    process.stdin.flush()


def result(process):
    process.wait(timeout=5)
    out, err = process.stdout.read(4097), process.stderr.read(4097)
    assert process.returncode == 0, err
    assert not err and len(out) <= 4096
    return json.loads(out)


@pytest.mark.parametrize('values', [(True, 0, 0), (0, 0, 0), (-1, 0, 0), (2**31, 0, 0),
                                    (1, True, 0), (1, -1, 0), (1, 2**32, 0),
                                    (1, 0, True), (1, 0, -1), (1, 0, 2**32)])
def test_peer_credentials_reject_nonexact_or_out_of_range(values):
    with pytest.raises(channel.SourceChannelError) as caught:
        channel.PeerCredentials(*values)
    private_error(caught.value, 'invalid_argument')


def test_peer_credentials_are_frozen_and_slotted():
    peer = channel.PeerCredentials(1, 0, 0)
    assert not hasattr(peer, '__dict__')
    with pytest.raises(FrozenInstanceError):
        peer.pid = 2


def test_nonlinux_denies_creation(monkeypatch):
    monkeypatch.setattr(sealed_source, 'sys', SimpleNamespace(platform='darwin'))
    with pytest.raises(channel.SourceChannelUnavailable) as caught:
        channel.create_channel()
    private_error(caught.value, 'unavailable')


@LINUX
def test_channel_configuration_and_required_features(monkeypatch):
    with pair() as endpoints:
        for endpoint in endpoints:
            assert endpoint.family == socket.AF_UNIX
            assert endpoint.type == socket.SOCK_DGRAM
            assert endpoint.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
            assert not endpoint.get_inheritable()
    for name in ('SO_PASSCRED', 'SCM_CREDENTIALS', 'SCM_RIGHTS', 'MSG_CMSG_CLOEXEC', 'MSG_DONTWAIT'):
        with monkeypatch.context() as missing:
            missing.delattr(channel.socket, name)
            with pytest.raises(channel.SourceChannelUnavailable):
                channel.create_channel()


@LINUX
def test_real_child_receipt_is_readonly_sealed_bound_and_not_inherited(tmp_path):
    import fcntl
    with pair() as (sender, receiver), child(receiver, tmp_path) as process:
        with create_source(PDF, make_expected(PDF)) as source:
            expected = identity(source.scanner_fd)
            configure(process, expected)
            assert channel.send_source(sender, source.scanner_fd, expected,
                                       peer=channel.PeerCredentials(process.pid, os.getuid(), os.getgid()),
                                       deadline_ns=deadline()) is None
            facts = result(process)
            assert 'error' not in facts
            assert facts['only_channel_inherited'] and facts['minimal_environment'] and facts['isolated']
            assert facts['regular'] and facts['readonly'] and not facts['inheritable']
            assert (facts['device'], facts['inode'], facts['size'], facts['sha256']) == (
                expected.device, expected.inode, expected.byte_count, expected.sha256)
            seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
            assert facts['seals'] & seals == seals
            assert facts['initial_offset'] == facts['pread_offset'] == 0
            assert facts['write_denied'] and facts['truncate_denied'] and facts['closed']
            assert facts['read_count'] == 5
            # SCM_RIGHTS preserves the scanner OFD; parser was reopened independently.
            assert os.lseek(source.scanner_fd, 0, os.SEEK_CUR) == 5
            assert os.lseek(source.parser_fd, 0, os.SEEK_CUR) == 0


@LINUX
@pytest.mark.parametrize('wrong', ['ready-peer', 'sender-peer'])
def test_actual_child_credentials_not_socketpair_creator_credentials(wrong, tmp_path):
    with pair() as (sender, receiver), child(receiver, tmp_path) as process:
        with create_source(PDF, make_expected(PDF)) as source:
            expected = identity(source.scanner_fd)
            parent = replace(self_peer(), pid=os.getpid() + 100000) if wrong == 'sender-peer' else self_peer()
            configure(process, expected, parent=parent)
            peer = channel.PeerCredentials(process.pid + (100000 if wrong == 'ready-peer' else 0), os.getuid(), os.getgid())
            if wrong == 'ready-peer':
                with pytest.raises(channel.SourceChannelError) as caught:
                    channel.send_source(sender, source.scanner_fd, expected, peer=peer, deadline_ns=deadline())
                private_error(caught.value, 'peer_mismatch')
            else:
                channel.send_source(sender, source.scanner_fd, expected, peer=peer, deadline_ns=deadline())
                assert result(process)['error'] == 'peer_mismatch'


@LINUX
@pytest.mark.parametrize('fault', ['identity', 'hash', 'size', 'offset', 'writable', 'unsealed', 'inheritable'])
def test_sender_source_validation_does_not_release_invalid_capability(fault):
    with pair() as (sender, receiver), create_source(PDF, make_expected(PDF)) as source:
        fd = source.scanner_fd
        expected = identity(fd)
        extra = None
        if fault == 'identity':
            expected = replace(expected, inode=expected.inode + 1)
        elif fault == 'hash':
            expected = replace(expected, sha256='0' * 64)
        elif fault == 'size':
            expected = replace(expected, byte_count=len(PDF) + 1)
        elif fault == 'offset':
            os.lseek(fd, 1, os.SEEK_SET)
        elif fault == 'inheritable':
            os.set_inheritable(fd, True)
        elif fault == 'writable':
            extra = os.open('/proc/self/fd/' + str(fd), os.O_RDWR | os.O_CLOEXEC)
            fd = extra
        else:
            extra = os.memfd_create('authored-unsealed', os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
            os.write(extra, PDF)
            fd = os.open('/proc/self/fd/' + str(extra), os.O_RDONLY | os.O_CLOEXEC)
            os.close(extra)
            extra = fd
            expected = identity(fd)
        try:
            receiver.send(b'SFR1')
            with pytest.raises(channel.SourceChannelError) as caught:
                channel.send_source(sender, fd, expected, peer=self_peer(), deadline_ns=deadline())
            private_error(caught.value, 'source_invalid')
            receiver.setblocking(False)
            with pytest.raises(BlockingIOError):
                receiver.recvmsg(16, 256)
            os.fstat(source.scanner_fd)
        finally:
            os.set_inheritable(source.scanner_fd, False)
            if extra is not None:
                os.close(extra)


@LINUX
@pytest.mark.parametrize('operation', ['send', 'receive'])
@pytest.mark.parametrize('budget', [True, 0, -1, 'later', 'expired', 'too-long'])
def test_deadline_validation(operation, budget):
    with pair() as (sender, _), create_source(PDF, make_expected(PDF)) as source:
        value = time.monotonic_ns() - 1 if budget == 'expired' else deadline(31) if budget == 'too-long' else budget
        call = channel.send_source if operation == 'send' else channel.receive_source
        args = (sender, source.scanner_fd, identity(source.scanner_fd)) if operation == 'send' else (sender, identity(source.scanner_fd))
        with pytest.raises(channel.SourceChannelError):
            call(*args, peer=self_peer(), deadline_ns=value)


@LINUX
@pytest.mark.parametrize('operation', ['send', 'receive'])
def test_silent_peer_has_one_bounded_deadline_and_no_borrowed_close(operation):
    with pair() as (sender, _), create_source(PDF, make_expected(PDF)) as source:
        start = time.monotonic()
        args = (sender, source.scanner_fd, identity(source.scanner_fd)) if operation == 'send' else (sender, identity(source.scanner_fd))
        with pytest.raises(channel.SourceChannelError) as caught:
            getattr(channel, operation + '_source')(*args, peer=self_peer(), deadline_ns=deadline(.05))
        private_error(caught.value, 'channel_timeout')
        assert time.monotonic() - start < 1
        os.fstat(sender.fileno())
        os.fstat(source.scanner_fd)


@LINUX
@pytest.mark.parametrize('marker,count', [(b'BAD1', 1), (b'SFD1extra', 1), (b'SFD1', 0), (b'SFD1', 2), (b'SFD1', 16)])
def test_real_kernel_bad_source_messages_close_every_received_right(marker, count):
    with create_source(PDF, make_expected(PDF)) as source:
        before = len(os.listdir('/proc/self/fd'))
        for _ in range(10):
            with pair() as (sender, receiver):
                # Datagram may queue before readiness; credentials are kernel authored.
                rights = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array('i', [source.scanner_fd] * count))] if count else []
                sender.sendmsg([marker], rights)
                with pytest.raises(channel.SourceChannelError):
                    channel.receive_source(receiver, identity(source.scanner_fd), peer=self_peer(), deadline_ns=deadline())
        assert len(os.listdir('/proc/self/fd')) == before


@LINUX
@pytest.mark.parametrize('field', ['inode', 'sha256'])
def test_receiver_independently_revalidates_identity_and_hash(field):
    with pair() as (sender, receiver), create_source(PDF, make_expected(PDF)) as source:
        expected = identity(source.scanner_fd)
        expected = replace(expected, **{field: expected.inode + 1 if field == 'inode' else '0' * 64})
        sender.sendmsg([b'SFD1'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array('i', [source.scanner_fd]))])
        with pytest.raises(channel.SourceChannelError) as caught:
            channel.receive_source(receiver, expected, peer=self_peer(), deadline_ns=deadline())
        private_error(caught.value, 'source_invalid')


def release(gate, expected, transfer, *, authority=lambda: True):
    return gate.release_stage(supervisor_epoch=1, owner_id=OWNER_A, dispatch_id=DISPATCH_A,
                              stage='scanner', source_identity=expected, now=wall(2),
                              now_monotonic_ns=monotonic(2), authority_check=authority, transfer=transfer)


@LINUX
@pytest.mark.parametrize('mode', ['success', 'revoked', 'uncertain'])
def test_release_gate_composes_only_with_checked_child_ack(mode, tmp_path):
    gate = ReleaseGate(supervisor_epoch=1)
    with pair() as (sender, receiver), child(receiver, tmp_path) as process:
        with create_source(PDF, make_expected(PDF)) as source:
            expected = identity(source.scanner_fd)
            register(gate, expected=make_expected(PDF), source_identity=expected)
            configure(process, expected)
            transfers = []

            def transfer():
                transfers.append(True)
                channel.send_source(sender, source.scanner_fd, expected,
                                    peer=channel.PeerCredentials(process.pid, os.getuid(), os.getgid()), deadline_ns=deadline())
                if mode == 'uncertain':
                    raise RuntimeError('authored-uncertain-postsend')
                facts = result(process)
                assert facts['sha256'] == expected.sha256 and facts['readonly'] and facts['closed']
                return True

            if mode == 'success':
                receipt = release(gate, expected, transfer)
                assert receipt.stage == 'scanner'
                with pytest.raises(ReleaseGateError) as caught:
                    release(gate, expected, transfer)
                assert caught.value.code == 'stage_already_claimed'
                assert transfers == [True]
            else:
                with pytest.raises(ReleaseGateError) as caught:
                    release(gate, expected, transfer, authority=lambda: mode != 'revoked')
                assert caught.value.code == ('authority_denied' if mode == 'revoked' else 'transfer_failed')
                assert transfers == ([] if mode == 'revoked' else [True])
                assert gate.has_pending_teardown(DISPATCH_A) is (mode == 'uncertain')
    # Child has been reaped, sockets closed and all source handles disowned first.
    assert process.poll() is not None
    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert not gate.has_pending_teardown(DISPATCH_A)


@pytest.mark.parametrize('fd', [True, -1, 1.5, None, '3'])
def test_invalid_source_fd_is_denied_before_host_or_io(fd):
    expected = SourceIdentity(1, 2, len(PDF), hashlib.sha256(PDF).hexdigest())
    with pytest.raises(channel.SourceChannelError) as caught:
        channel.send_source(object(), fd, expected, peer=channel.PeerCredentials(1, 0, 0), deadline_ns=deadline())
    private_error(caught.value, 'invalid_argument')


@pytest.mark.parametrize('mutation', ['source', 'peer', 'mapping', 'deadline'])
def test_public_arguments_are_exact_snapshots_revalidated_before_io(mutation):
    expected = SourceIdentity(1, 2, len(PDF), hashlib.sha256(PDF).hexdigest())
    peer = channel.PeerCredentials(1, 0, 0)
    tick = deadline()
    if mutation == 'source':
        object.__setattr__(expected, 'inode', True)
    elif mutation == 'peer':
        object.__setattr__(peer, 'pid', False)
    elif mutation == 'mapping':
        expected = asdict(expected)
    else:
        tick = True
    with pytest.raises(channel.SourceChannelError) as caught:
        channel.receive_source(object(), expected, peer=peer, deadline_ns=tick)
    private_error(caught.value, 'invalid_argument')


@pytest.mark.parametrize('fault', ['marker', 'missing-creds', 'duplicate-creds', 'short-creds',
                                    'unknown-ancillary', 'duplicate-rights', 'short-rights',
                                    'truncated-payload', 'truncated-control', 'cancellation'])
def test_portable_simulated_unrepresentable_ancillary_layout_closes_all_rights(fault, monkeypatch):
    """Syscall simulation, not Linux evidence: kernels normalize some bad layouts."""
    import struct
    constants = SimpleNamespace(SOL_SOCKET=1, SCM_RIGHTS=1, SCM_CREDENTIALS=2,
                                MSG_TRUNC=32, MSG_CTRUNC=8, MSG_DONTWAIT=64,
                                MSG_CMSG_CLOEXEC=0x40000000, CMSG_SPACE=socket.CMSG_SPACE)
    expected = SourceIdentity(1, 2, len(PDF), hashlib.sha256(PDF).hexdigest())
    peer = channel.PeerCredentials(123, 456, 789)
    original_read, original_write = os.pipe()
    acquired = [os.dup(original_read)]
    if fault == 'duplicate-rights':
        acquired.append(os.dup(original_read))
    read_happened = False
    credentials = (1, 2, struct.pack('=iII', peer.pid, peer.uid, peer.gid))
    rights = (1, 1, array('i', acquired).tobytes())
    ancillary = [rights, credentials]
    flags = 0
    marker = b'SFD1'
    if fault == 'marker':
        marker = b'BAD1'
    elif fault == 'missing-creds':
        ancillary = [rights]
    elif fault == 'duplicate-creds':
        ancillary.append(credentials)
    elif fault == 'short-creds':
        ancillary[1] = (1, 2, b'x')
    elif fault == 'unknown-ancillary':
        ancillary.append((99, 99, b''))
    elif fault == 'duplicate-rights':
        ancillary = [(1, 1, array('i', acquired[:1]).tobytes()), credentials,
                     (1, 1, array('i', acquired[1:]).tobytes())]
    elif fault == 'short-rights':
        ancillary[0] = (1, 1, rights[2] + b'x')
    elif fault == 'truncated-payload':
        flags = constants.MSG_TRUNC
    elif fault == 'truncated-control':
        flags = constants.MSG_CTRUNC

    class Interrupted(BaseException):
        pass

    class FakeKernelSocket:
        def recvmsg(self, buffer, ancbuffer, options):
            nonlocal read_happened
            assert buffer == 4 and ancbuffer >= socket.CMSG_SPACE(12) + socket.CMSG_SPACE(8)
            assert options & constants.MSG_CMSG_CLOEXEC
            read_happened = True
            return marker, ancillary, flags, None

    def remaining(_):
        if fault == 'cancellation' and read_happened:
            raise Interrupted('authored-control-flow')
        return 1

    monkeypatch.setattr(channel, 'socket', constants)
    monkeypatch.setattr(channel, '_arguments', lambda *args: (expected, peer, 0))
    monkeypatch.setattr(channel, '_send', lambda *args: None)
    monkeypatch.setattr(channel, '_ready', lambda *args: None)
    monkeypatch.setattr(channel, '_remaining', remaining)
    try:
        with pytest.raises(Interrupted if fault == 'cancellation' else channel.SourceChannelError) as caught:
            channel.receive_source(FakeKernelSocket(), expected, peer=peer, deadline_ns=deadline())
        if fault != 'cancellation':
            private_error(caught.value, 'channel_invalid')
        for fd in acquired:
            with pytest.raises(OSError):
                os.fstat(fd)
        os.fstat(original_read)
        os.fstat(original_write)
    finally:
        os.close(original_read)
        os.close(original_write)
        for fd in acquired:
            try:
                os.close(fd)
            except OSError:
                pass


def test_owned_receipt_close_is_idempotent_and_ambiguous_close_never_retried(monkeypatch):
    calls = []

    def ambiguous(*fds):
        calls.extend(fd for fd in fds if fd is not None)
        return not any(fd is not None for fd in fds)

    monkeypatch.setattr(channel, '_close_descriptors', ambiguous)
    owner = channel.ReceivedSource(123)
    assert owner.fileno() == 123
    with pytest.raises(channel.SourceChannelError) as caught:
        owner.close()
    private_error(caught.value, 'cleanup_failed')
    owner.close()
    with pytest.raises(channel.SourceChannelError):
        owner.fileno()
    assert calls == [123]


@LINUX
@pytest.mark.parametrize('kind', ['stream', 'internet', 'no-passcred'])
def test_rejects_socket_with_wrong_family_type_or_credential_mode(kind):
    endpoint = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if kind == 'internet' else socket.socket(socket.AF_UNIX, socket.SOCK_STREAM if kind == 'stream' else socket.SOCK_DGRAM)
    try:
        expected = SourceIdentity(1, 2, len(PDF), hashlib.sha256(PDF).hexdigest())
        with pytest.raises(channel.SourceChannelError) as caught:
            channel.receive_source(endpoint, expected, peer=self_peer(), deadline_ns=deadline())
        private_error(caught.value, 'channel_invalid')
        os.fstat(endpoint.fileno())
    finally:
        endpoint.close()


@LINUX
@pytest.mark.parametrize('marker,with_rights', [(b'BAD1', False), (b'SFR1extra', False), (b'SFR1', True)])
def test_sender_rejects_malformed_ready_without_source_delivery_or_fd_leak(marker, with_rights):
    with pair() as (sender, receiver), create_source(PDF, make_expected(PDF)) as source:
        before = len(os.listdir('/proc/self/fd'))
        rights = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array('i', [source.parser_fd]))] if with_rights else []
        for _ in range(5):
            receiver.sendmsg([marker], rights)
            with pytest.raises(channel.SourceChannelError) as caught:
                channel.send_source(sender, source.scanner_fd, identity(source.scanner_fd), peer=self_peer(), deadline_ns=deadline())
            private_error(caught.value, 'channel_invalid')
        assert len(os.listdir('/proc/self/fd')) == before
        receiver.setblocking(False)
        with pytest.raises(BlockingIOError):
            receiver.recv(4)


@LINUX
def test_direct_child_cleanup_does_not_terminate_unrelated_owned_child(tmp_path):
    with pair() as (_, unrelated_endpoint), child(unrelated_endpoint, tmp_path) as unrelated:
        with pair() as (_, endpoint), child(endpoint, tmp_path) as target:
            assert target.poll() is None
        assert target.poll() is not None
        assert unrelated.poll() is None
    assert unrelated.poll() is not None


def test_portable_partial_send_is_uncertain_and_never_resent(monkeypatch):
    calls = []

    class PartialSocket:
        def sendmsg(self, parts, ancillary, flags):
            calls.append((parts, ancillary, flags))
            return 2

    monkeypatch.setattr(channel, '_ready', lambda *args: None)
    monkeypatch.setattr(channel.socket, 'MSG_DONTWAIT', 64, raising=False)
    with pytest.raises(Exception) as caught:
        channel._send(PartialSocket(), b'SFD1', [], deadline())
    assert str(caught.value) == 'channel_io'
    assert len(calls) == 1
