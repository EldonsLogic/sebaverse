"""Private Linux test-process ownership, not an OS isolation boundary."""
import json
import os
from pathlib import Path
import signal
import stat
import time


def identity(pid, proc=Path('/proc')):
    if type(pid) is not int or pid <= 1:
        raise ValueError('invalid process identity')
    directory = proc / str(pid)
    data = (directory / 'stat').read_text()
    fields = data[data.rindex(')') + 2:].split()
    return {'pid': pid, 'parent': int(fields[1]), 'group': int(fields[2]),
            'session': int(fields[3]), 'start': int(fields[19]),
            'uid': directory.stat().st_uid, 'state': fields[0]}


def descendant(child, parent, proc=Path('/proc')):
    seen = set()
    while child > 1 and child not in seen and len(seen) < 64:
        if child == parent:
            return True
        seen.add(child)
        child = identity(child, proc)['parent']
    return False


def register_group(directory, pid, *, ancestor=None, executable=None):
    directory = Path(directory)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError('private process registry unavailable')
    before = identity(pid)
    if (before['uid'] != os.getuid() or before['group'] != pid or before['session'] != pid
            or (ancestor is not None and not descendant(pid, ancestor))):
        raise ValueError('unowned process')
    if executable is not None and Path(f'/proc/{pid}/exe').resolve(strict=True) != Path(executable).resolve(strict=True):
        raise ValueError('unexpected process executable')
    after = identity(pid)
    if any(after[key] != before[key] for key in ('pid', 'group', 'session', 'start', 'uid')):
        raise ValueError('process identity changed')
    target = directory / f'{pid}.json'
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as output:
        json.dump({key: before[key] for key in ('pid', 'group', 'session', 'start', 'uid')}, output)
        output.flush()
        os.fsync(output.fileno())


def group_members(record):
    members = []
    for item in Path('/proc').iterdir():
        if not item.name.isdigit() or int(item.name) <= 1:
            continue
        try:
            current = identity(int(item.name))
        except (FileNotFoundError, ProcessLookupError):
            continue
        if current['group'] != record['group'] or current['state'] == 'Z':
            continue
        if (current['session'] != record['session'] or current['uid'] != record['uid']
                or current['start'] < record['start']
                or (current['pid'] == record['pid'] and current['start'] != record['start'])):
            raise ValueError('process group identity changed')
        members.append(current)
    return members


def cleanup_registry(directory, grace=2):
    """Works even after a registered group leader exits; never follows an input PID."""
    directory = Path(directory)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError('private process registry unavailable')
    records = []
    pending_launch = False
    for item in directory.iterdir():
        info = item.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 512):
            raise ValueError('invalid private process record')
        if item.name == 'launch-pending':
            if item.read_bytes() != b'pending\n':
                raise ValueError('invalid private launch marker')
            pending_launch = True
            continue
        record = json.loads(item.read_text())
        if (set(record) != {'pid', 'group', 'session', 'start', 'uid'}
                or any(type(value) is not int for value in record.values())
                or record['pid'] <= 1 or record['pid'] != record['group']
                or record['pid'] != record['session'] or record['uid'] != os.getuid()
                or record['start'] <= 0 or item.name != f"{record['pid']}.json"):
            raise ValueError('invalid private process record')
        records.append(record)
    for record in reversed(records):
        if group_members(record):
            try:
                os.killpg(record['group'], signal.SIGTERM)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + grace
    while any(group_members(record) for record in records) and time.monotonic() < deadline:
        time.sleep(0.02)
    for record in records:
        if group_members(record):
            try:
                os.killpg(record['group'], signal.SIGKILL)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + 2
    while any(group_members(record) for record in records) and time.monotonic() < deadline:
        time.sleep(0.02)
    if any(group_members(record) for record in records):
        raise ValueError('process cleanup incomplete')

    if pending_launch:
        raise ValueError('browser launch cleanup unverifiable')
