"""Unit tests for opt-in LocalModelGroundedResponder and lock-free quota/revalidation."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
import time
from unittest.mock import patch

from django.test import Client, override_settings
import pytest

from teaching_alpha import service
from teaching_alpha.local_responder import LocalModelGroundedResponder
from teaching_alpha.responder import active_responder_mode


HOST = '127.0.0.1:5175'
ORIGIN = f'http://{HOST}'
FRACTIONS = 'fractions-same-denominator'


@pytest.fixture(autouse=True)
def settings_override():
    with override_settings(
        ROOT_URLCONF='teaching_alpha.urls',
        MIDDLEWARE=['teaching_alpha.views.AlphaBoundary', 'django.middleware.csrf.CsrfViewMiddleware'],
        CSRF_FAILURE_VIEW='teaching_alpha.views.csrf_denied',
        CSRF_COOKIE_NAME='alpha_csrf',
        CSRF_COOKIE_AGE=None,
        CSRF_COOKIE_HTTPONLY=True,
        CSRF_COOKIE_SAMESITE='Strict',
        CSRF_COOKIE_PATH='/api/alpha',
        CSRF_TRUSTED_ORIGINS=[],
        ALLOWED_HOSTS=['127.0.0.1'],
    ):
        yield


def test_default_responder_mode_is_scripted_offline():
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop('SEBAVERSE_ALPHA_RESPONDER', None)
        assert active_responder_mode() == 'scripted_offline'


def test_opt_in_local_mode_requires_all_flags():
    with patch.dict(
        os.environ,
        {
            'SEBAVERSE_ENV': 'local',
            'SEBAVERSE_ENABLE_TEACHING_ALPHA': '1',
            'SEBAVERSE_ALPHA_RESPONDER': 'local_open_weight',
        },
        clear=False,
    ):
        assert active_responder_mode() == 'local_open_weight'


def test_local_responder_validates_schema_citations_and_fails_closed(tmp_path):
    from teaching_alpha.lessons import LESSONS

    lesson = LESSONS[FRACTIONS]
    fake_model = tmp_path / 'model.gguf'
    fake_model.write_bytes(b'gguf')

    class FakeCore:
        state = 'explain'
        emitted_events = ()

    scope = service._scope('alpha-test', lesson)
    now = datetime.now(timezone.utc)

    import re

    def valid_runner(payload, timeout):
        anchor = re.search(r'\[([^\]]+)\]', payload['user_prompt']).group(1)
        return {
            'content': json.dumps({
                'kind': 'grounded_answer',
                'text': 'المقام معناه عدد الأجزاء المتساوية في الواحد الصحيح.',
                'cited_anchors': [anchor],
            }),
            'load_ms': 10.0,
            'gen_ms': 50.0,
            'total_ms': 60.0,
            'peak_rss_bytes': 1024,
        }

    resp = LocalModelGroundedResponder(runner=valid_runner, model_path=fake_model).respond(
        lesson, scope, FakeCore(), 'ليه بنسيب المقام زي ما هو؟', now=now
    )
    assert resp.kind == 'grounded_answer'
    assert resp.responder_mode == 'local_open_weight'
    assert len(resp.citations) == 1

    # 2. Invalid JSON / wrong kind / unverified anchor / leak -> fail closed
    def bad_payloads(anchor):
        return [
            'not json',
            json.dumps({'kind': 'guided_step', 'text': 'توجيه', 'cited_anchors': [anchor]}),
            json.dumps({'kind': 'grounded_answer', 'text': 'شرح', 'cited_anchors': ['fake-anchor']}),
            json.dumps({'kind': 'grounded_answer', 'text': 'الجواب ٣/٨ + ١/٨ = ٤/٨', 'cited_anchors': [anchor]}),
        ]

    for idx in range(4):
        def bad_runner(payload, timeout, i=idx):
            anchor = re.search(r'\[([^\]]+)\]', payload['user_prompt']).group(1)
            return {'content': bad_payloads(anchor)[i]}
        out = LocalModelGroundedResponder(runner=bad_runner, model_path=fake_model).respond(
            lesson, scope, FakeCore(), 'ليه بنسيب المقام زي ما هو؟', now=now
        )
        assert out.kind == 'unsupported_boundary'
        assert out.citations == ()


def test_quota_reservation_and_stale_revision_discard_under_lock_release(tmp_path):
    fake_model = tmp_path / 'model.gguf'
    fake_model.write_bytes(b'gguf')
    entered = threading.Event()
    release = threading.Event()

    def slow_runner(payload, timeout):
        entered.set()
        release.wait(timeout=5)
        return {
            'content': json.dumps({
                'kind': 'grounded_answer',
                'text': 'المقام يوضح عدد الأجزاء المتساوية.',
                'cited_anchors': ['card-1'],
            })
        }

    client = Client(enforce_csrf_checks=True, HTTP_HOST=HOST)
    tok = client.get('/api/alpha/bootstrap').json()['csrf_token']
    start_resp = client.post(
        '/api/alpha/start',
        {'lesson_id': FRACTIONS},
        content_type='application/json',
        HTTP_ORIGIN=ORIGIN,
        HTTP_X_CSRFTOKEN=tok,
    )
    assert start_resp.status_code == 200
    view = start_resp.json()
    cookie = client.cookies['alpha_session'].value

    results = []

    def do_ask():
        try:
            results.append(service.ask(cookie, view['revision'], 'ask-1', 'ليه بنسيب المقام زي ما هو؟'))
        except Exception as exc:
            results.append(exc)

    with (
        patch.dict(
            os.environ,
            {
                'SEBAVERSE_ENV': 'local',
                'SEBAVERSE_ENABLE_TEACHING_ALPHA': '1',
                'SEBAVERSE_ALPHA_RESPONDER': 'local_open_weight',
            },
            clear=False,
        ),
        patch(
            'teaching_alpha.service.get_responder',
            return_value=LocalModelGroundedResponder(runner=slow_runner, model_path=fake_model),
        ),
    ):
        t = threading.Thread(target=do_ask)
        t.start()
        assert entered.wait(timeout=2)
        # Concurrent ask with old revision must fail stale_revision (quota/revision reserved!)
        with pytest.raises(service.AlphaError) as exc_info:
            service.ask(cookie, view['revision'], 'ask-2', 'يعني إيه البسط؟')
        assert exc_info.value.code == 'stale_revision'
        # Advance session while inference is in flight -> in-flight result must be discarded!
        service.act(cookie, view['revision'] + 1, 'adv-1', 'continue', None, None)
        release.set()
        t.join(timeout=5)

    assert len(results) == 1
    assert isinstance(results[0], service.AlphaError)
    assert results[0].code == 'stale_revision'
