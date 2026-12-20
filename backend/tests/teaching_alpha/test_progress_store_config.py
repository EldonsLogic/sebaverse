"""Default memory mode and explicit synthetic PostgreSQL configuration boundaries."""
import os
from pathlib import Path
import runpy
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
import pytest

from teaching_alpha import progress_store, service

SETTINGS = Path(__file__).resolve().parents[2] / 'teaching_alpha/settings.py'


def test_memory_default_does_not_touch_database():
    sessions = {}
    with override_settings(ALPHA_PROGRESS_STORE='memory'), patch('django.db.connection.cursor', side_effect=AssertionError('database')):
        store = progress_store.active_store(sessions)
        with store.operation():
            store.put('a', object())
            assert store.count() == 1
            store.delete('a')
            assert store.count() == 0


def test_bad_store_fails_closed_without_memory_mutation():
    with override_settings(ALPHA_PROGRESS_STORE='unexpected'):
        before = dict(service._sessions)
        with pytest.raises(service.AlphaError, match='^service_unavailable$'):
            service.start(None, 'melting-mass')
        assert service._sessions == before


def test_alpha_durable_settings_require_complete_loopback_postgres():
    base = {'SEBAVERSE_ENV': 'local', 'SEBAVERSE_ENABLE_TEACHING_ALPHA': '1',
            'SEBAVERSE_ALPHA_SECRET': 'synthetic-test-secret-' * 4,
            'SEBAVERSE_ALPHA_PROGRESS': 'postgres', 'PSYCOPG_IMPL': 'python',
            'POSTGRES_DB': 'synthetic', 'POSTGRES_USER': 'synthetic',
            'POSTGRES_PASSWORD': 'synthetic-test-only', 'POSTGRES_HOST': '127.0.0.1'}
    for invalid in ({'POSTGRES_HOST': 'example.com'}, {'POSTGRES_PASSWORD': ''},
                    {'PSYCOPG_IMPL': 'binary'}, {'SEBAVERSE_ENV': 'production'}):
        with patch.dict(os.environ, {**base, **invalid}, clear=True):
            with pytest.raises(ImproperlyConfigured):
                runpy.run_path(str(SETTINGS))
    with patch.dict(os.environ, base, clear=True):
        result = runpy.run_path(str(SETTINGS))
        assert result['DATABASES']['default']['ENGINE'] == 'django.db.backends.postgresql'
        assert result['INSTALLED_APPS'] == ['teaching_alpha']


def test_read_only_stored_reply_rejects_ungranted_hint_and_citation_tampering():
    from dataclasses import replace
    import copy
    cookie, view = service.start(None, 'melting-mass')
    try:
        view = service.act(cookie, view['revision'], 'store-test-continue', 'continue', None)
        service.ask(cookie, view['revision'], 'store-test-ask', 'إيه الإجابة؟')
        saved = service._sessions[cookie]
        for mutation in ('hint', 'citation'):
            reply = copy.deepcopy(saved.last_tutor_reply)
            if mutation == 'hint':
                reply['text'] = saved.lesson.items[0].hints[1]
            else:
                reply['citations'][0]['excerpt'] = 'synthetic altered source'
            service._sessions[cookie] = replace(saved, last_tutor_reply=reply)
            with pytest.raises(service.AlphaError, match='^source_unavailable$'):
                service.state(cookie)
    finally:
        service._sessions.pop(cookie, None)
