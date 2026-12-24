"""Synthetic PostgreSQL alpha persistence checks; invoked only by the gated test.

Child protocol uses stdin/stdout pipes, never command arguments, for bearer cookies.
Only fixed case IDs and counts leave the coordinator. No provider is dispatched.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = str(Path(__file__).resolve())
MODES = frozenset(('create', 'recover', 'complete', 'state', 'isolated', 'duplicate',
                   'write-failure', 'commit-failure', 'reset-rollback', 'navigation-rollback',
                   'replacement-rollback', 'scope-withdrawn', 'version-drift', 'source-withdrawn',
                   'payload-swap', 'direct-hint', 'conflicting-command', 'capacity', 'start-only',
                   'corrupt', 'expired', 'cleanup', 'empty-migration-roundtrip'))
CURRENT = 'empty-migration-roundtrip'


def child(mode, data):
    global CURRENT
    assert mode in MODES
    CURRENT = mode
    result = subprocess.run([sys.executable, SCRIPT, mode], input=json.dumps(data),
                            capture_output=True, text=True, cwd=ROOT, timeout=15)
    if result.returncode:
        raise AssertionError('synthetic-child-failed')
    return json.loads(result.stdout)


def worker(mode, data):
    sys.path.insert(0, str(ROOT / 'backend'))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    import django
    django.setup()
    from django.apps import apps
    from django.db import connection, DatabaseError
    from django.test import override_settings
    from teaching_alpha import service, lessons
    from teaching_alpha.progress_store import PostgresStore
    from unittest.mock import patch
    from hashlib import sha256
    from datetime import datetime, timedelta, timezone
    from dataclasses import replace
    Model = next(m for m in apps.get_models() if m.__name__ == 'SavedAlphaSession')
    cookie = data.get('cookie')

    def act(view, action, **kw):
        return service.act(cookie, view['revision'], 'probe-' + action + str(view['revision']), action,
                           kw.get('choice'), kw.get('value'))

    def denied(call):
        try:
            call()
        except (service.AlphaError, DatabaseError):
            return
        raise AssertionError('expected-denial')

    with override_settings(ALPHA_PROGRESS_STORE='postgres'):
        if mode == 'empty-migration-roundtrip':
            from django.db.migrations.executor import MigrationExecutor
            Counter = next(m for m in apps.get_models() if m.__name__ == 'AlphaProgressCounter')
            alpha_models = list(apps.get_app_config(Model._meta.app_label).get_models())
            assert all(model.objects.count() == 0 for model in alpha_models)
            tables_before = set(connection.introspection.table_names())
            alpha_tables = {model._meta.db_table for model in alpha_models}
            assert alpha_tables <= tables_before
            executor = MigrationExecutor(connection)
            reverse = [(Model._meta.app_label, None)]
            assert all(migration.app_label == Model._meta.app_label and backwards
                       for migration, backwards in executor.migration_plan(reverse))
            executor.migrate(reverse)
            assert set(connection.introspection.table_names()) == tables_before - alpha_tables
            executor = MigrationExecutor(connection)
            forward = executor.loader.graph.leaf_nodes(Model._meta.app_label)
            assert all(migration.app_label == Model._meta.app_label and not backwards
                       for migration, backwards in executor.migration_plan(forward))
            executor.migrate(forward)
            assert set(connection.introspection.table_names()) == tables_before
            assert all(model.objects.count() == 0 for model in alpha_models)
            return {'ok': True}
        if mode == 'start-only':
            try:
                created, view = service.start(None, 'melting-mass')
                return {'cookie': created, 'revision': view['revision']}
            except service.AlphaError as exc:
                assert exc.code == 'session_limit' and exc.status == 429
                return {'denial': 'session_limit', 'status': 429}
        if mode == 'capacity':
            owned = []
            revisions = []
            procs = []
            try:
                initial_count = Model.objects.count()
                assert 0 < initial_count < 19
                for _ in range(19 - initial_count):
                    created, view = service.start(None, 'melting-mass')
                    owned.append(created)
                    revisions.append(view['revision'])
                assert Model.objects.count() == 19
                procs = [subprocess.Popen([sys.executable, SCRIPT, 'start-only'],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, cwd=ROOT) for _ in range(2)]
                for proc in procs:
                    proc.stdin.write('{}')
                    proc.stdin.close()
                    proc.stdin = None
                replies = []
                for proc in procs:
                    out, _ = proc.communicate(timeout=10)
                    assert proc.returncode == 0
                    reply = json.loads(out)
                    replies.append(reply)
                    if 'cookie' in reply:
                        owned.append(reply['cookie'])
                        revisions.append(reply['revision'])
                assert sum('cookie' in reply for reply in replies) == 1
                assert sum(reply.get('denial') == 'session_limit' and reply.get('status') == 429
                           for reply in replies) == 1
                assert Model.objects.count() == 20
                assert len(revisions) == len(set(revisions))
                assert service.state(cookie) == data['view']
                return {'ok': True}
            finally:
                for proc in procs:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
                for secret in owned:
                    Model.objects.filter(pk=sha256(secret.encode()).hexdigest()).delete()
        if mode == 'cleanup':
            for secret in data['cookies']:
                Model.objects.filter(pk=sha256(secret.encode()).hexdigest()).delete()
            return {'ok': True}
        if mode == 'create':
            cookie, view = service.start(None, 'melting-mass')
            view = act(view, 'continue')
            revision = view['revision']
            view = service.ask(cookie, revision, 'probe-guided', 'إيه الإجابة؟')
            assert len(view['question']['hints']) == 1
            deadline = Model.objects.get(pk=sha256(cookie.encode()).hexdigest()).expires_at.isoformat()
            return {'cookie': cookie, 'view': view, 'revision': revision, 'deadline': deadline}
        if mode == 'conflicting-command':
            try:
                service.ask(cookie, data['revision'], 'probe-guided', 'عاصمة مصر إيه؟')
            except service.AlphaError as exc:
                assert exc.code == 'conflicting_command' and exc.status == 409
            else:
                raise AssertionError('expected-conflict')
            assert service.state(cookie) == data['view']
            return {'ok': True}
        if mode == 'recover':
            assert Model.objects.get(pk=sha256(cookie.encode()).hexdigest()).expires_at.isoformat() == data['deadline']
            assert service.state(cookie) == data['view']
            assert service.ask(cookie, data['revision'], 'probe-guided', 'إيه الإجابة؟') == data['view']
            assert Model.objects.get(pk=sha256(cookie.encode()).hexdigest()).expires_at.isoformat() == data['deadline']
            assert service._sessions == {}, 'postgres must not populate fallback memory'
            return {'ok': True}
        if mode == 'complete':
            view = service.state(cookie)
            for action, kw in [('answer', {'choice': 'a'}), ('continue', {}),
                               ('answer', {'choice': 'c'}), ('continue', {}),
                               ('answer', {'value': '50'}), ('continue', {}),
                               ('answer', {'choice': 'b'}), ('continue', {})]:
                view = act(view, action, **kw)
            assert view['summary']['support']['first'] == 'hint_and_tutor'
            return {'cookie': cookie, 'view': view}
        if mode == 'state':
            assert service.state(cookie) == data['view']
            return {'ok': True}
        if mode == 'isolated':
            other, view = service.start(None, 'fractions-same-denominator')
            assert other != cookie and view['revision'] != data['view']['revision']
            assert service.state(cookie) == data['view']
            service.reset(other)
            return {'ok': True}
        if mode == 'direct-hint':
            prior = data['view']['tutor_reply']
            view = act(service.state(cookie), 'hint')
            assert len(view['question']['hints']) == 2
            assert view['tutor_reply'] == prior
            assert service.state(cookie) == view
            return {'cookie': cookie, 'view': view}
        if mode == 'duplicate':
            view = service.ask(cookie, data['view']['revision'], 'probe-concurrent', 'إيه الإجابة؟')
            assert Model.objects.get(pk=sha256(cookie.encode()).hexdigest()).expires_at.isoformat() == data['deadline']
            return view
        row = Model.objects.get(pk=sha256(cookie.encode()).hexdigest())
        before = bytes(row.payload)
        if mode in ('write-failure', 'commit-failure', 'reset-rollback', 'navigation-rollback', 'replacement-rollback'):
            operation = {'reset-rollback': lambda: service.reset(cookie),
                         'navigation-rollback': lambda: service.navigate(cookie, 'picker'),
                         'replacement-rollback': lambda: service.start(cookie, 'fractions-same-denominator')}.get(
                             mode, lambda: service.ask(cookie, data['view']['revision'], 'probe-failure', 'إيه الإجابة؟'))
            target, attribute = (connection, 'commit') if mode != 'write-failure' else (PostgresStore, 'put')
            with patch.object(target, attribute, side_effect=DatabaseError('synthetic')):
                denied(operation)
            row.refresh_from_db()
            assert bytes(row.payload) == before
            assert service.state(cookie) == data['view']
            assert service._sessions == {}
            return {'ok': True}
        if mode == 'corrupt':
            Model.objects.filter(pk=row.pk).update(payload=b'{}')
            denied(lambda: service.state(cookie))
        elif mode == 'expired':
            Model.objects.filter(pk=row.pk).update(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
            denied(lambda: service.state(cookie))
        elif mode == 'scope-withdrawn':
            original = service._scope
            with patch.object(service, '_scope', side_effect=lambda *args: replace(original(*args), consent_valid=False)):
                denied(lambda: service.state(cookie))
                denied(lambda: service.source(cookie))
                denied(lambda: service.ask(cookie, data['revision'], 'probe-guided', 'إيه الإجابة؟'))
        elif mode == 'source-withdrawn':
            lesson = lessons.get('melting-mass')
            material = next(r for r in lesson.bundle['records'] if r['kind'] == 'material')
            with patch.dict(material, {'status': 'withdrawn'}):
                denied(lambda: service.source(cookie))
                denied(lambda: service.ask(cookie, data['revision'], 'probe-guided', 'إيه الإجابة؟'))
        elif mode == 'payload-swap':
            other, _ = service.start(None, 'melting-mass')
            try:
                other_row = Model.objects.get(pk=sha256(other.encode()).hexdigest())
                Model.objects.filter(pk=other_row.pk).update(payload=before)
                denied(lambda: service.state(other))
                assert service.state(cookie) == data['view']
            finally:
                Model.objects.filter(pk=sha256(other.encode()).hexdigest()).delete()
        elif mode == 'version-drift':
            original = lessons.get
            with patch.object(lessons, 'get', side_effect=lambda key: replace(original(key), version=999)):
                denied(lambda: service.state(cookie))
        else:
            raise AssertionError('unknown-mode')
        return {'ok': True}


def main():
    if len(sys.argv) == 2:
        print(json.dumps(worker(sys.argv[1], json.load(sys.stdin))))
        return
    child('empty-migration-roundtrip', {})
    checks = ['empty-migration-roundtrip']
    cookies = []
    saved = child('create', {})
    cookies.append(saved['cookie'])
    try:
        child('recover', saved)
        checks.append('restart-hinted-guided-replay')
        direct = child('create', {})
        cookies.append(direct['cookie'])
        direct = child('direct-hint', direct)
        child('state', direct)
        checks.append('ask-direct-hint-restart')
        child('isolated', saved)
        checks.append('learner-isolation-revision-uniqueness')
        for mode in ('write-failure', 'commit-failure', 'reset-rollback', 'navigation-rollback', 'replacement-rollback', 'scope-withdrawn', 'version-drift', 'source-withdrawn', 'payload-swap', 'conflicting-command', 'capacity'):
            child(mode, saved)
            checks.append(mode)
        global CURRENT
        CURRENT = 'duplicate'
        payload = json.dumps(saved)
        procs = [subprocess.Popen([sys.executable, SCRIPT, 'duplicate'], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=ROOT) for _ in range(2)]
        try:
            for proc in procs:
                proc.stdin.write(payload)
                proc.stdin.close()
                proc.stdin = None
            outputs = [proc.communicate(timeout=15) for proc in procs]
            assert all(proc.returncode == 0 for proc in procs)
            first, second = [json.loads(out) for out, _ in outputs]
            assert first == second and len(first['question']['hints']) == 2
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
        checks.append('concurrent-duplicate')
        summary = child('complete', saved)
        child('state', summary)
        checks.append('restart-summary-assistance')
        child('corrupt', summary)
        checks.append('corrupt-denied')
        expired = child('create', {})
        cookies.append(expired['cookie'])
        child('expired', expired)
        checks.append('expired-denied')
        print(json.dumps({'checks': checks, 'count': len(checks), 'provider_calls': 'none'}))
    finally:
        failed_stage = CURRENT
        try:
            child('cleanup', {'cookies': cookies})
        finally:
            CURRENT = failed_stage


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        stage = sys.argv[1] if len(sys.argv) == 2 and sys.argv[1] in MODES else CURRENT
        sys.stderr.write('progress_probe_case:' + stage + '\n')
        sys.stderr.write('progress_probe_exception:' + type(exc).__name__ + '\n')
        sys.exit(1)
