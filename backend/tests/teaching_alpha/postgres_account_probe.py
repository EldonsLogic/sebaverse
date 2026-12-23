"""Opt-in synthetic account HTTP proof. Credentials travel only through stdin.

No traceback, response body, username, password or session identifier is emitted.
The parent integration test recognizes only fixed stage names.
"""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = str(Path(__file__).resolve())
CASES = ('csrf-login', 'session-fixation', 'owner-isolation', 'guessed-id', 'payload-copy', 'resource-rebind', 'resource-discovery-rebind', 'tenant-withdrawal',
         'consent-withdrawal', 'entitlement-withdrawal', 'inactive-actor',
         'marker-withdrawal', 'version-drift', 'resource-withdrawal', 'source-withdrawal',
         'payload-corrupt', 'generation-terminal', 'expired-terminal',
         'logout-invalidation', 'fresh-process-hint-replay-deadline',
         'fresh-process-summary', 'concurrent-starts', 'concurrent-actions',
         'write-rollback', 'commit-rollback', 'canonical-withdrawal-race',
         'persistent-login-rate-window', 'live-http-restart-recovery', 'live-browser-restart-recovery')
HTTP_CHECKS = ('network-cookie-csrf', 'restart-hint-deadline', 'summary-logout-relogin', 'owner-denial-cleanup')
HTTP_RESULT = None
BROWSER_RESULT = None
CURRENT = CASES[0]
BASE = '/api/alpha-account'


def child(mode, data):
    result = subprocess.run([sys.executable, SCRIPT, mode], input=json.dumps(data),
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, 'child-failed'
    return json.loads(result.stdout)


def setup():
    sys.path.insert(0, str(ROOT / 'backend'))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    from django.db import connection
    assert os.environ.get('SEBAVERSE_TEST_POSTGRES') == '1'
    assert connection.vendor == 'postgresql'


def settings():
    from django.test import override_settings
    return override_settings(
        ROOT_URLCONF='teaching_alpha.account_urls', ACCOUNT_ALPHA_ENABLED=True,
        ALPHA_PROGRESS_STORE='postgres', ALLOWED_HOSTS=['127.0.0.1'],
        SESSION_COOKIE_NAME='account_session', SESSION_COOKIE_PATH=BASE,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict',
        CSRF_COOKIE_NAME='account_csrf', CSRF_COOKIE_PATH=BASE,
        CSRF_COOKIE_HTTPONLY=True, CSRF_COOKIE_SAMESITE='Strict',
        CSRF_FAILURE_VIEW='teaching_alpha.views.csrf_denied',
        MIDDLEWARE=['teaching_alpha.views.AlphaBoundary',
                    'django.contrib.sessions.middleware.SessionMiddleware',
                    'django.middleware.csrf.CsrfViewMiddleware',
                    'django.contrib.auth.middleware.AuthenticationMiddleware'])


def client():
    from django.test import Client
    return Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1:5175',
                  HTTP_ORIGIN='http://127.0.0.1:5175')


def post(c, path, body):
    boot = c.get(BASE + '/bootstrap')
    assert boot.status_code == 200
    return c.post(BASE + path, data=json.dumps(body), content_type='application/json',
                  HTTP_X_CSRFTOKEN=boot.json()['csrf_token'])


def login(data):
    c = client()
    assert post(c, '/login', {'username': data['username'], 'password': data['password']}).status_code == 200
    return c


def success(response):
    assert response.status_code == 200
    return response.json()


def worker(mode, data):
    setup()
    with settings():
        if mode == 'withdraw-lock':
            from django.contrib.auth import get_user_model
            from django.db import connection, transaction
            from modules.identity.models import Learner
            from modules.identity.consent import withdraw_consent
            with transaction.atomic():
                Learner.objects.select_for_update().get(pk=data['learner_id'])
                guardian = get_user_model().objects.get(pk=data['guardian_id'])
                withdraw_consent(guardian, data['consent_id'])
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_backend_pid()')
                    pid = cursor.fetchone()[0]
                print(json.dumps({'locked':True, 'pid':pid}), flush=True)
                assert sys.stdin.readline().strip() == 'release'
            return {'ok':True}
        if mode == 'rate-limited':
            c = client()
            response = post(c, '/login', {'username':data['username'], 'password':data['password']})
            assert response.status_code == 429
            assert response.json() == {'error':'rate_limited'}
            return {'limited':True}
        c = login(data)
        if mode == 'race-read':
            from django.db import connection
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_backend_pid()')
                pid = cursor.fetchone()[0]
            print(json.dumps({'pid':pid}), flush=True)
            response = c.get(BASE+'/progress/'+data['progress_id']+'/state')
            assert response.status_code in (401, 403, 404, 409, 410)
            return {'denied':True}
        if mode == 'action':
            return success(post(c, '/progress/'+data['progress_id']+'/action', data['action']))
        if mode == 'start':
            return success(post(c, '/start', {'resource_id': data['resource_id']}))
        prefix = '/progress/' + data['progress_id']
        view = success(c.get(BASE + prefix + '/state'))
        assert view == data['view']
        from teaching_alpha.models import OwnedLessonProgress
        row = OwnedLessonProgress.objects.get(pk=data['progress_id'])
        assert row.expires_at.isoformat() == data['deadline']
        if mode == 'recover':
            assert success(post(c, prefix + '/ask', data['ask'])) == data['ask_view']
            assert success(c.get(BASE+prefix+'/state')) == view
        return {'ok': True}


def fixture_actor_ids(created):
    """Capture ownership before Model.delete clears object primary keys."""
    values = [actor.pk for actor, _, _ in created]
    if any(type(value) is not int or value <= 0 for value in values):
        raise ValueError('fixture actor identity unavailable')
    return {str(value) for value in values}


def main():
    global CURRENT, HTTP_RESULT, BROWSER_RESULT
    completed = []
    def phase(name):
        global CURRENT
        if CURRENT in CASES and CURRENT not in completed:
            completed.append(CURRENT)
        CURRENT = name
    setup()
    from datetime import timedelta
    from django.contrib.auth import get_user_model
    from django.db import transaction
    from django.utils import timezone
    from teaching_alpha import lessons
    from teaching_alpha.models import OwnedLessonProgress, SyntheticLearner, SyntheticLoginWindow
    from modules.identity.models import Tenant, Membership, Learner, GuardianRelationship, ConsentRecord
    from modules.access.models import Course, Enrollment, Entitlement, ScopedResource
    users = get_user_model()
    now = timezone.now()
    created = []
    http_listener_closed = True
    def fixture(lesson_id='melting-mass'):
        password = secrets.token_urlsafe(36)
        actor = users.objects.create_user(username='synthetic-' + uuid4().hex, password=password)
        guardian = users.objects.create_user(username='synthetic-' + uuid4().hex)
        tenant = Tenant.objects.create()
        created.append((actor, guardian, tenant))
        Membership.objects.create(tenant=tenant, actor=actor, role='learner')
        Membership.objects.create(tenant=tenant, actor=guardian, role='guardian')
        learner = Learner.objects.create(tenant=tenant, actor=actor)
        marker = SyntheticLearner.objects.create(learner=learner, enabled=True)
        relation = GuardianRelationship.objects.create(guardian=guardian, learner=learner,
            verified_at=now-timedelta(hours=1), verification_ref='fixture.account')
        consent = ConsentRecord.objects.create(relationship=relation, purpose='tutoring',
            notice_version='fixture.v1', notice_locale='ar-EG', evidence_ref='fixture.account',
            granted_at=now-timedelta(hours=1), expires_at=now+timedelta(hours=1))
        lesson = lessons.get(lesson_id)
        course = Course.objects.create(tenant=tenant, edition_id=lesson.edition_id, edition_version=lesson.version)
        enrollment = Enrollment.objects.create(learner=learner, course=course)
        entitlement = Entitlement.objects.create(enrollment=enrollment, purpose='tutoring',
            starts_at=now-timedelta(hours=1), expires_at=now+timedelta(hours=1), remaining_units=10)
        resource = ScopedResource.objects.create(learner=learner, course=course, kind='course',
            purpose='tutoring', edition_id=lesson.edition_id, edition_version=lesson.version)
        return locals()
    try:
        with settings():
            a, b = fixture(), fixture()
            credentials = {k: a[k] for k in ('password',)}
            credentials['username'] = a['actor'].username
            c = client()
            assert c.post(BASE+'/login', json.dumps(credentials), content_type='application/json').status_code == 403
            phase('session-fixation')
            from django.contrib.sessions.backends.db import SessionStore
            anonymous = SessionStore()
            anonymous['fixture'] = True
            anonymous.save()
            c.cookies['account_session'] = anonymous.session_key
            success(post(c, '/login', credentials))
            assert c.cookies['account_session'].value != anonymous.session_key
            assert not SessionStore(session_key=anonymous.session_key).exists(anonymous.session_key)
            old_key = c.cookies['account_session'].value
            started = success(post(c, '/start', {'resource_id':str(a['resource'].pk)}))
            pid = started['progress_id']
            prefix = '/progress/' + pid
            view = started['view']
            def denied(response):
                if CURRENT in ('payload-copy', 'payload-corrupt') and response.status_code == 503:
                    assert response.json() == {'error':'service_unavailable'}
                elif CURRENT == 'source-withdrawal' and response.status_code == 503:
                    assert response.json() == {'error':'source_unavailable'}
                else:
                    assert response.status_code in (401, 403, 404, 409, 410)
                assert set(response.json()) == {'error'}
            phase('owner-isolation')
            other = login({'username':b['actor'].username, 'password':b['password']})
            denied(other.get(BASE+prefix+'/state'))
            denied(post(other, '/start', {'resource_id':str(a['resource'].pk)}))
            phase('payload-copy')
            other_started = success(post(other, '/start', {'resource_id':str(b['resource'].pk)}))
            with transaction.atomic():
                OwnedLessonProgress.objects.filter(pk=other_started['progress_id']).update(
                    payload=OwnedLessonProgress.objects.get(pk=pid).payload)
                denied(other.get(BASE+'/progress/'+other_started['progress_id']+'/state'))
                transaction.set_rollback(True)
            phase('resource-rebind')
            alternate = ScopedResource.objects.create(learner=a['learner'], course=a['course'],
                kind='course', purpose='tutoring', edition_id=a['course'].edition_id,
                edition_version=a['course'].edition_version)
            denied(post(c, '/start', {'resource_id':str(alternate.pk)}))
            assert OwnedLessonProgress.objects.filter(learner=a['learner']).count() == 1
            phase('resource-discovery-rebind')
            from unittest.mock import patch
            # Both scopes legitimately belong to this actor. Move the resource only
            # after its discovery and before the canonical learner lock is acquired.
            before_rebind = bytes(OwnedLessonProgress.objects.get(pk=pid).payload)
            with transaction.atomic():
                Learner.objects.filter(pk=b['learner'].pk).update(actor=a['actor'])
                Membership.objects.create(tenant=b['tenant'], actor=a['actor'], role='learner')
                original_select = Learner.objects.select_for_update
                rebound = []
                def rebind_before_lock(*args, **kwargs):
                    if not rebound:
                        rebound.append(True)
                        ScopedResource.objects.filter(pk=a['resource'].pk).update(
                            learner=b['learner'], course=b['course'])
                    return original_select(*args, **kwargs)
                try:
                    with patch.object(Learner.objects, 'select_for_update', side_effect=rebind_before_lock):
                        response = c.get(BASE+prefix+'/state')
                    assert rebound == [True]
                    assert response.status_code in (403, 404)
                    assert set(response.json()) == {'error'}
                    assert bytes(OwnedLessonProgress.objects.get(pk=pid).payload) == before_rebind
                finally:
                    # Restore all fixture scope changes even if an assertion fails.
                    transaction.set_rollback(True)
            a['resource'].refresh_from_db()
            b['learner'].refresh_from_db()
            assert a['resource'].learner_id == a['learner'].pk
            assert a['resource'].course_id == a['course'].pk
            assert b['learner'].actor_id == b['actor'].pk
            assert not Membership.objects.filter(tenant=b['tenant'], actor=a['actor']).exists()
            assert success(c.get(BASE+prefix+'/state')) == view
            phase('guessed-id')
            denied(c.get(BASE+'/progress/'+str(uuid4())+'/state'))
            mutations = [
                ('tenant-withdrawal', a['tenant'], {'active':False}),
                ('consent-withdrawal', a['consent'], {'withdrawn_at':now}),
                ('entitlement-withdrawal', a['entitlement'], {'revoked_at':now}),
                ('inactive-actor', a['actor'], {'is_active':False}),
                ('marker-withdrawal', a['marker'], {'enabled':False}),
                ('version-drift', a['resource'], {'edition_version':99}),
                ('resource-withdrawal', a['resource'], {'active':False}),
                ('payload-corrupt', OwnedLessonProgress.objects.get(pk=pid), {'payload':b'corrupt'}),
                ('generation-terminal', a['learner'], {'authorization_generation':1}),
                ('expired-terminal', OwnedLessonProgress.objects.get(pk=pid), {'expires_at':now-timedelta(seconds=1)}),
            ]
            for stage, model, values in mutations:
                phase(stage)
                with transaction.atomic():
                    type(model).objects.filter(pk=model.pk).update(**values)
                    denied(c.get(BASE+prefix+'/state'))
                    denied(c.get(BASE+prefix+'/source'))
                    denied(post(c, '/start', {'resource_id':str(a['resource'].pk)}))
                    transaction.set_rollback(True)
            phase('source-withdrawal')
            from unittest.mock import patch
            material = next(record for record in a['lesson'].bundle['records'] if record['kind'] == 'material')
            with patch.dict(material, {'status':'withdrawn'}):
                denied(c.get(BASE+prefix+'/source'))
                denied(post(c, prefix+'/action', {'revision':view['revision'],
                    'command_id':'withdrawn-continue', 'action':'continue'}))
            phase('write-rollback')
            from django.db import DatabaseError, connection
            original_payload = bytes(OwnedLessonProgress.objects.get(pk=pid).payload)
            command = {'revision':view['revision'], 'command_id':'rollback-continue', 'action':'continue'}
            with patch.object(OwnedLessonProgress, 'save', side_effect=DatabaseError('fixture')):
                assert post(c, prefix+'/action', command).status_code == 503
            assert bytes(OwnedLessonProgress.objects.get(pk=pid).payload) == original_payload
            assert success(c.get(BASE+prefix+'/state')) == view
            phase('commit-rollback')
            with patch.object(connection, 'commit', side_effect=DatabaseError('fixture')):
                assert post(c, prefix+'/action', command).status_code == 503
            assert bytes(OwnedLessonProgress.objects.get(pk=pid).payload) == original_payload
            assert success(c.get(BASE+prefix+'/state')) == view
            phase('logout-invalidation')
            view = success(post(c, prefix+'/action', {'revision':view['revision'], 'command_id':'account-continue', 'action':'continue'}))
            ask = {'revision':view['revision'], 'command_id':'account-hint', 'query':'إيه الإجابة؟'}
            view = success(post(c, prefix+'/ask', ask))
            assert len(view['question']['hints']) == 1
            phase('concurrent-actions')
            concurrent_command = {'revision':view['revision'], 'command_id':'account-concurrent-hint', 'action':'hint'}
            processes = []
            try:
                for _ in range(2):
                    proc = subprocess.Popen([sys.executable, SCRIPT, 'action'], cwd=ROOT,
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    proc.stdin.write(json.dumps(dict(credentials, progress_id=pid, action=concurrent_command)))
                    proc.stdin.close(); proc.stdin = None
                    processes.append(proc)
                replies = []
                for proc in processes:
                    stdout, _ = proc.communicate(timeout=20)
                    assert proc.returncode == 0
                    replies.append(json.loads(stdout))
                assert replies[0] == replies[1]
                view = replies[0]
                assert len(view['question']['hints']) == 2
            finally:
                for proc in processes:
                    if proc.poll() is None:
                        proc.kill(); proc.wait(timeout=5)
            # Replay returns current state without applying the assistance again.
            ask_view = success(post(c, prefix+'/ask', ask))
            assert ask_view == view and len(ask_view['question']['hints']) == 2
            deadline = OwnedLessonProgress.objects.get(pk=pid).expires_at.isoformat()
            success(post(c, '/logout', {}))
            stale = client()
            stale.cookies['account_session'] = old_key
            denied(stale.get(BASE+prefix+'/state'))
            payload = dict(credentials, progress_id=pid, view=view, ask=ask, ask_view=ask_view, deadline=deadline)
            phase('fresh-process-hint-replay-deadline')
            child('recover', payload)
            c = login(credentials)
            for index, (action, extra) in enumerate([
                ('answer', {'choice':'a'}), ('continue', {}), ('answer', {'choice':'c'}),
                ('continue', {}), ('answer', {'value':'50'}), ('continue', {}),
                ('answer', {'choice':'b'}), ('continue', {})]):
                view = success(post(c, prefix+'/action', dict(revision=view['revision'],
                    command_id='account-complete-'+str(index), action=action, **extra)))
            assert view['summary']['support']['first'] == 'hint_and_tutor'
            phase('fresh-process-summary')
            child('state', dict(payload, view=view))
            phase('concurrent-starts')
            # Independent fresh interpreters share committed fixtures, sessions and rows.
            data = dict(credentials, resource_id=str(a['resource'].pk))
            procs = []
            try:
                for _ in range(2):
                    proc = subprocess.Popen([sys.executable, SCRIPT, 'start'], cwd=ROOT,
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    proc.stdin.write(json.dumps(data)); proc.stdin.close(); proc.stdin = None
                    procs.append(proc)
                replies = []
                for proc in procs:
                    stdout, _ = proc.communicate(timeout=20)
                    assert proc.returncode == 0
                    replies.append(json.loads(stdout))
                assert replies[0] == replies[1] == {'progress_id':pid, 'view':view}
            finally:
                for proc in procs:
                    if proc.poll() is None:
                        proc.kill(); proc.wait(timeout=5)
            phase('live-http-restart-recovery')
            # Fresh marked fixtures keep this network proof separate from earlier withdrawal cases.
            network_a, network_b = fixture(), fixture()
            network_data = {
                key: {'username': value['actor'].username, 'password': value['password'],
                      'resource_id': str(value['resource'].pk)}
                for key, value in (('a', network_a), ('b', network_b))
            }
            prior_window = SyntheticLoginWindow.objects.filter(pk=1).values('window_start', 'attempts').first()
            proc = None
            try:
                SyntheticLoginWindow.objects.update_or_create(pk=1,
                    defaults={'window_start': timezone.now(), 'attempts': 0})
                http_listener_closed = False
                proc = subprocess.Popen(
                    [sys.executable, str(ROOT / 'backend/tests/teaching_alpha/http_account_journey.py')],
                    cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True)
                stdout, stderr = proc.communicate(json.dumps(network_data), timeout=90)
                for line in stderr.splitlines():
                    if line.startswith('http_account_case:') and line.split(':', 1)[1] in HTTP_CHECKS:
                        print(line, file=sys.stderr)
                assert proc.returncode == 0, 'network-helper-failed'
                HTTP_RESULT = json.loads(stdout)
                assert HTTP_RESULT == {'checks': list(HTTP_CHECKS), 'provider_calls': 'none'}
            finally:
                if proc is not None:
                    if proc.poll() is None:
                        proc.terminate()  # Helper handles TERM and stops/reaps its server.
                        try:
                            proc.wait(timeout=12)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=5)
                    import socket
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener_check:
                        listener_check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        listener_check.bind(('127.0.0.1', 5175))
                    http_listener_closed = True
                if prior_window is None:
                    SyntheticLoginWindow.objects.filter(pk=1).delete()
                else:
                    SyntheticLoginWindow.objects.filter(pk=1).update(**prior_window)
            phase('live-browser-restart-recovery')
            browser_a = fixture('fractions-same-denominator')
            browser_b = fixture('fractions-same-denominator')
            browser_data = {
                'a': {'username': browser_a['actor'].username, 'password': browser_a['password'],
                      'resource_id': str(browser_a['resource'].pk)},
                'b': {'username': browser_b['actor'].username, 'password': browser_b['password']},
            }
            prior_window = SyntheticLoginWindow.objects.filter(pk=1).values('window_start', 'attempts').first()
            proc = None
            try:
                SyntheticLoginWindow.objects.update_or_create(pk=1,
                    defaults={'window_start': timezone.now(), 'attempts': 0})
                http_listener_closed = False
                proc = subprocess.Popen(
                    [sys.executable, str(ROOT / 'backend/tests/teaching_alpha/browser_account_journey.py')],
                    cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True)
                stdout, stderr = proc.communicate(json.dumps(browser_data), timeout=120)
                from browser_diagnostics import accepted_line
                for diagnostic in stderr.splitlines():
                    if accepted_line(diagnostic):
                        print(diagnostic, file=sys.stderr)
                assert proc.returncode == 0, 'browser-helper-failed'
                BROWSER_RESULT = json.loads(stdout)
                assert BROWSER_RESULT == {'checks': ['hint-before-checkpoint', 'same-view-after-checkpoint',
                    'summary-after-relogin', 'owner-denial', 'authorized-source-and-independent-denial'], 'provider_calls': 'none',
                    'restart_deadline_preserved': True, 'owned_cleanup': True}
            finally:
                if proc is not None:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=12)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=5)
                    from browser_process_owner import cleanup_registry
                    cleanup_registry(os.environ['SEBAVERSE_BROWSER_PROCESS_REGISTRY'])
                    from http_account_journey import port_closed
                    port_closed()
                    http_listener_closed = True
                if prior_window is None:
                    SyntheticLoginWindow.objects.filter(pk=1).delete()
                else:
                    SyntheticLoginWindow.objects.filter(pk=1).update(**prior_window)
            phase('canonical-withdrawal-race')
            import select
            import time
            def read_line(proc):
                assert select.select([proc.stdout], [], [], 10)[0], 'child-marker-timeout'
                return json.loads(proc.stdout.readline())
            holder = reader = None
            before = bytes(OwnedLessonProgress.objects.get(pk=pid).payload)
            try:
                holder = subprocess.Popen([sys.executable, SCRIPT, 'withdraw-lock'], cwd=ROOT,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                holder.stdin.write(json.dumps({'learner_id':str(a['learner'].pk),
                    'guardian_id':a['guardian'].pk, 'consent_id':str(a['consent'].pk)})+'\n')
                holder.stdin.flush()
                locked = read_line(holder)
                assert locked['locked'] is True
                reader = subprocess.Popen([sys.executable, SCRIPT, 'race-read'], cwd=ROOT,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                reader.stdin.write(json.dumps(dict(credentials, progress_id=pid))+'\n')
                reader.stdin.close(); reader.stdin = None
                reading = read_line(reader)
                deadline_wait = time.monotonic()+5
                blocked = False
                while time.monotonic() < deadline_wait:
                    with connection.cursor() as cursor:
                        cursor.execute('SELECT %s = ANY(pg_blocking_pids(%s))',
                                       [locked['pid'], reading['pid']])
                        blocked = cursor.fetchone()[0]
                    if blocked:
                        break
                    time.sleep(0.05)
                assert blocked, 'learner-lock-not-observed'
                holder.stdin.write('release\n'); holder.stdin.close(); holder.stdin = None
                stdout, _ = holder.communicate(timeout=20)
                assert holder.returncode == 0 and json.loads(stdout) == {'ok':True}
                stdout, _ = reader.communicate(timeout=20)
                assert reader.returncode == 0 and json.loads(stdout) == {'denied':True}
                assert bytes(OwnedLessonProgress.objects.get(pk=pid).payload) == before
            finally:
                for proc in (holder, reader):
                    if proc is not None and proc.poll() is None:
                        proc.kill(); proc.wait(timeout=5)
            phase('persistent-login-rate-window')
            rate_window = SyntheticLoginWindow.objects.filter(pk=1).values('window_start', 'attempts').first()
            try:
                SyntheticLoginWindow.objects.update_or_create(pk=1,
                    defaults={'window_start':timezone.now(), 'attempts':20})
                assert child('rate-limited', credentials) == {'limited':True}
                assert SyntheticLoginWindow.objects.get(pk=1).attempts == 20
            finally:
                if rate_window is None:
                    SyntheticLoginWindow.objects.filter(pk=1).delete()
                else:
                    SyntheticLoginWindow.objects.filter(pk=1).update(**rate_window)
        phase(None)
        assert set(completed) == set(CASES) and len(completed) == len(CASES)
        return {'count':len(completed), 'checks':[name for name in CASES if name in completed], 'provider_calls':'none'}
    finally:
        if not http_listener_closed:
            # Fail closed; the outer owned process group and disposable DB teardown
            # handle leftovers before another workload may use the fixture state.
            from django.db import connections
            connections.close_all()
            raise RuntimeError('HTTP listener cleanup incomplete')
        # Explicit dependency order; never sweep unrelated synthetic/legacy rows.
        actor_ids = fixture_actor_ids(created)
        for actor, guardian, tenant in reversed(created):
            learner_ids = list(Learner.objects.filter(tenant=tenant).values_list('pk', flat=True))
            OwnedLessonProgress.objects.filter(learner_id__in=learner_ids).delete()
            ScopedResource.objects.filter(learner_id__in=learner_ids).delete()
            Entitlement.objects.filter(enrollment__learner_id__in=learner_ids).delete()
            Enrollment.objects.filter(learner_id__in=learner_ids).delete()
            Course.objects.filter(tenant=tenant).delete()
            from modules.operations.models import ConsentCleanupIntent
            ConsentCleanupIntent.objects.filter(learner_id__in=learner_ids).delete()
            ConsentRecord.objects.filter(relationship__learner_id__in=learner_ids).delete()
            GuardianRelationship.objects.filter(learner_id__in=learner_ids).delete()
            SyntheticLearner.objects.filter(learner_id__in=learner_ids).delete()
            Learner.objects.filter(pk__in=learner_ids).delete()
            Membership.objects.filter(tenant=tenant).delete()
            tenant.delete(); actor.delete(); guardian.delete()
        from django.contrib.sessions.models import Session
        for session in Session.objects.all():
            if session.get_decoded().get('_auth_user_id') in actor_ids:
                session.delete()
        assert not any(session.get_decoded().get('_auth_user_id') in actor_ids
                       for session in Session.objects.all())
        SyntheticLoginWindow.objects.all().delete()


if __name__ == '__main__':
    try:
        result = worker(sys.argv[1], json.loads(sys.stdin.readline())) if len(sys.argv) == 2 else main()
    except Exception:
        print('account_probe_case:' + (CURRENT if CURRENT in CASES else 'unknown'), file=sys.stderr)
        sys.exit(1)
    if len(sys.argv) == 1:
        receipt = ROOT / 'work/f2-security/authenticated-resume.json'
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
        if HTTP_RESULT is not None:
            (receipt.parent / 'account-http-recovery.json').write_text(
                json.dumps(HTTP_RESULT, indent=2, allow_nan=False) + '\n')
        if BROWSER_RESULT is not None:
            (receipt.parent / 'account-browser-recovery.json').write_text(
                json.dumps(BROWSER_RESULT, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result))
