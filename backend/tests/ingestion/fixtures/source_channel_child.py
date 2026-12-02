"""Owned, bounded synthetic source-channel child. No scanner or external service."""
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import stat
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'backend'))
from workers.parser.release_gate import SourceIdentity
from workers.parser.source_channel import PeerCredentials, SourceChannelError, receive_source


def main():
    signal.alarm(8)
    message = sys.stdin.buffer.readline(4097)
    if len(message) > 4096 or not message.endswith(b"\n"):
        raise SystemExit(2)
    config = json.loads(message)
    endpoint = socket.socket(fileno=int(sys.argv[1]))
    inherited = []
    for name in os.listdir('/proc/self/fd'):
        fd = int(name)
        try:
            os.fstat(fd)
        except OSError:
            continue
        if fd > 2:
            inherited.append(fd)
    facts = {'only_channel_inherited': inherited == [endpoint.fileno()],
             'minimal_environment': set(os.environ) <= {'LANG', 'LC_ALL'},
             'isolated': bool(sys.flags.isolated)}
    try:
        expected = SourceIdentity(**config['source'])
        peer = PeerCredentials(**config['peer'])
        with receive_source(endpoint, expected, peer=peer,
                            deadline_ns=time.monotonic_ns() + 3_000_000_000) as received:
            fd = received.fileno()
            info = os.fstat(fd)
            facts.update(device=info.st_dev, inode=info.st_ino, size=info.st_size,
                         regular=stat.S_ISREG(info.st_mode),
                         readonly=fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY,
                         seals=fcntl.fcntl(fd, fcntl.F_GET_SEALS),
                         inheritable=os.get_inheritable(fd),
                         initial_offset=os.lseek(fd, 0, os.SEEK_CUR),
                         sha256=hashlib.sha256(os.pread(fd, info.st_size, 0)).hexdigest(),
                         pread_offset=os.lseek(fd, 0, os.SEEK_CUR))
            for name, action in [('write', lambda: os.write(fd, b'x')),
                                 ('truncate', lambda: os.ftruncate(fd, 0))]:
                try:
                    action()
                except OSError as exc:
                    facts[name + '_denied'] = exc.errno in (errno.EBADF, errno.EPERM, errno.EINVAL)
                else:
                    facts[name + '_denied'] = False
            facts['read_count'] = len(os.read(fd, 5))
        received.close()
        try:
            received.fileno()
        except SourceChannelError:
            facts['closed'] = True
        else:
            facts['closed'] = False
    except SourceChannelError as exc:
        facts['error'] = str(exc)
    finally:
        endpoint.close()
    sys.stdout.write(json.dumps(facts, sort_keys=True))


if __name__ == '__main__':
    main()
