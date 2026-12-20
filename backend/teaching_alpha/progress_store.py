"""Explicit, transaction-bound stores for the loopback synthetic teaching demo."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
import hashlib
import math
import re
from time import monotonic

from django.conf import settings

_ACTIVE = ContextVar('alpha_progress_operation', default=False)
_COOKIE = re.compile(r'[0-9a-f]{64}')
_LOCK_ID = 736382015  # One transaction lock for at most 20 synthetic demo sessions.


def durable_enabled():
    mode = getattr(settings, 'ALPHA_PROGRESS_STORE', 'memory')
    if mode not in ('memory', 'postgres'):
        raise ValueError('Invalid alpha store')
    return mode == 'postgres'


def _key(cookie):
    if type(cookie) is not str or not _COOKIE.fullmatch(cookie):
        raise ValueError('Invalid alpha session')
    return hashlib.sha256(cookie.encode('ascii')).hexdigest()


class MemoryStore:
    def __init__(self, sessions):
        self.sessions = sessions

    @contextmanager
    def operation(self):
        yield

    def get(self, cookie):
        return self.sessions.get(cookie)

    def put(self, cookie, session):
        self.sessions[cookie] = session

    def delete(self, cookie):
        self.sessions.pop(cookie, None)

    def count(self):
        return len(self.sessions)

    def prune(self, now):
        for cookie, session in tuple(self.sessions.items()):
            if now >= session.expires_at:
                self.delete(cookie)


class PostgresStore:
    @contextmanager
    def operation(self):
        from django.db import connection, transaction
        import os
        if (os.environ.get('SEBAVERSE_ENV') != 'local'
                or connection.vendor != 'postgresql'
                or connection.settings_dict['HOST'] not in ('127.0.0.1', 'localhost', '::1')
                or _ACTIVE.get()):
            raise ValueError('Synthetic PostgreSQL operation required')
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL lock_timeout = '5s'")
                cursor.execute("SET LOCAL statement_timeout = '5s'")
                cursor.execute('SELECT pg_advisory_xact_lock(%s)', [_LOCK_ID])
            token = _ACTIVE.set(True)
            try:
                yield
            finally:
                _ACTIVE.reset(token)

    def _check(self):
        from django.db import connection
        if not _ACTIVE.get() or not connection.in_atomic_block:
            raise ValueError('Alpha transaction required')

    def get(self, cookie):
        self._check()
        from .models import SavedAlphaSession
        from .checkpoint import decode_snapshot
        key = _key(cookie)
        row = SavedAlphaSession.objects.filter(pk=key).first()
        if row is None:
            return None
        now = datetime.now(timezone.utc)
        if row.expires_at <= now:
            row.delete()
            return None
        return decode_snapshot(bytes(row.payload), cookie_hash=key, now=now, monotonic_now=monotonic())

    def put(self, cookie, session):
        self._check()
        from .models import SavedAlphaSession
        from .checkpoint import encode_snapshot
        key = _key(cookie)
        row = SavedAlphaSession.objects.filter(pk=key).first()
        now = datetime.now(timezone.utc)
        remaining = session.expires_at - monotonic()
        if not math.isfinite(remaining) or not 0 < remaining <= 1800:
            raise ValueError('Invalid alpha expiry')
        deadline = row.expires_at if row is not None else now + timedelta(seconds=remaining)
        if deadline <= now:
            raise ValueError('Expired alpha session')
        payload = encode_snapshot(session, cookie_hash=key, deadline=deadline)
        SavedAlphaSession.objects.update_or_create(pk=key, defaults={'payload': payload, 'expires_at': deadline})

    def delete(self, cookie):
        self._check()
        from .models import SavedAlphaSession
        SavedAlphaSession.objects.filter(pk=_key(cookie)).delete()

    def count(self):
        self._check()
        from .models import SavedAlphaSession
        return SavedAlphaSession.objects.count()

    def prune(self, _now):
        self._check()
        from .models import SavedAlphaSession
        SavedAlphaSession.objects.filter(expires_at__lte=datetime.now(timezone.utc)).delete()

    def allocate_revision(self, *, stride, maximum, actions):
        self._check()
        from .models import AlphaProgressCounter
        counter, _ = AlphaProgressCounter.objects.get_or_create(pk=1)
        value = counter.next_revision
        if value + max(stride, actions) > maximum:
            raise ValueError('Alpha revision exhausted')
        counter.next_revision = value + stride
        counter.save(update_fields=['next_revision'])
        return value


def active_store(sessions):
    return PostgresStore() if durable_enabled() else MemoryStore(sessions)
