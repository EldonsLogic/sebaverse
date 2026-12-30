"""HTTP boundary for marked synthetic learners; account identifiers confer no authority."""
from datetime import timedelta
from functools import wraps
import os
from uuid import UUID
from pathlib import Path

from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.db import connection, transaction
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.conf import settings
from django.utils import timezone

from . import lessons, service, views


def _endpoint(method):
    def decorate(fn):
        @wraps(fn)
        def guarded(request, *args, **kwargs):
            if (getattr(settings, 'ACCOUNT_ALPHA_ENABLED', False) is not True
                    or os.environ.get('SEBAVERSE_ENV') != 'local'
                    or getattr(settings, 'ALPHA_PROGRESS_STORE', None) != 'postgres'
                    or connection.vendor != 'postgresql'):
                return JsonResponse({'error': 'not_found'}, status=404)
            if request.method != method:
                return views._method_error(method)
            try:
                return fn(request, *args, **kwargs)
            except service.AlphaError as exc:
                return JsonResponse({'error': exc.code}, status=exc.status)
            except Exception:
                return JsonResponse({'error': 'service_unavailable'}, status=503)
        return guarded
    return decorate


def _marked(actor):
    from .models import SyntheticLearner
    return bool(actor.is_authenticated and actor.is_active and not actor.is_staff and not actor.is_superuser
                and SyntheticLearner.objects.filter(learner__actor_id=actor.pk, learner__active=True,
                                                     learner__tenant__active=True, enabled=True).exists())


def _actor(request):
    if not _marked(request.user) or not request.session.session_key:
        raise service.AlphaError('unauthenticated', 401)
    return request.user


def _uuid(value):
    try:
        if type(value) is not str or str(UUID(value)) != value:
            raise ValueError
        return UUID(value)
    except (ValueError, AttributeError):
        raise service.AlphaError('invalid_request', 400) from None


def _take_login_attempt():
    from .models import SyntheticLoginWindow
    now = timezone.now()
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            cursor.execute("SET LOCAL statement_timeout = '5s'")
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [736382016])
        row, _ = SyntheticLoginWindow.objects.get_or_create(pk=1, defaults={'window_start': now})
        if row.window_start > now:
            raise service.AlphaError('rate_limited', 429)
        if now >= row.window_start + timedelta(minutes=5):
            row.window_start, row.attempts = now, 0
        if row.attempts >= 20:
            raise service.AlphaError('rate_limited', 429)
        row.attempts += 1
        row.save(update_fields=['window_start', 'attempts'])


@_endpoint('GET')
def bootstrap(request):
    return JsonResponse({'authenticated': _marked(request.user), 'csrf_token': get_token(request)})


@_endpoint('POST')
def login(request):
    data = views._parse_body(request)
    if (set(data) != {'username', 'password'} or type(data['username']) is not str
            or not 1 <= len(data['username']) <= 64 or type(data['password']) is not str
            or not 1 <= len(data['password']) <= 128
            or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in data['username'] + data['password'])):
        raise service.AlphaError('invalid_request', 400)
    _take_login_attempt()
    actor = authenticate(request, username=data['username'], password=data['password'])
    if actor is None or not _marked(actor):
        raise service.AlphaError('invalid_credentials', 401)
    auth_login(request, actor)
    request.session.set_expiry(1800)
    return JsonResponse({'authenticated': True, 'csrf_token': get_token(request)})


@_endpoint('POST')
def logout(request):
    _actor(request)
    if views._parse_body(request) != {}:
        raise service.AlphaError('invalid_request', 400)
    auth_logout(request)
    return JsonResponse({'authenticated': False, 'csrf_token': get_token(request)})


def _owned_store(request, **kwargs):
    from .owned_progress import OwnedProgressStore
    actor = _actor(request)
    return OwnedProgressStore(actor.pk, request.session.session_key, **kwargs)


@_endpoint('GET')
def lesson_list(request):
    actor = _actor(request)
    from modules.access.models import ScopedResource
    public = {entry['id']: entry for entry in service.lesson_list()['lessons']}
    resources = list(ScopedResource.objects.filter(learner__actor_id=actor.pk, kind='course',
                                                   purpose='tutoring').order_by('pk').values_list('pk', flat=True)[:20])
    result = []
    for resource_id in resources:
        store = _owned_store(request, resource_id=resource_id)
        try:
            with service._using_adapter(store):
                with service._operation():
                    session = store.current()
                    if session is not None:
                        service._view(session, service._checked_scope(session), service._utc_now())
                    item = {**public[store.lesson.lesson_id], 'resource_id': str(resource_id),
                                   'progress_id': str(store.progress_id) if session else None,
                                   'status': 'complete' if session and session.core.state == 'done' else
                                             'saved' if session else 'not_started'}
            result.append(item)
        except service.AlphaError as exc:
            # Only this resource disappeared or lost authorization. A failed
            # session or store invalidates the entire list, including earlier rows.
            if exc.status not in (403, 404, 410):
                raise
    return JsonResponse({'authenticated': True, 'lessons': result})


@_endpoint('POST')
def start(request):
    data = views._parse_body(request)
    if set(data) != {'resource_id'}:
        raise service.AlphaError('invalid_request', 400)
    store = _owned_store(request, resource_id=_uuid(data['resource_id']))
    with service._using_adapter(store):
        with service._operation():
            saved = store.current()
            if saved is None:
                if store.count() >= service._SESSION_LIMIT:
                    raise service.AlphaError('session_limit', 429)
                saved = service._initial_session(store.lesson, started=service.monotonic(),
                                                 revision=service._allocate_revision())
                view = service._view(saved, service._checked_scope(saved), service._utc_now())
                store.put(store.handle, saved)
            else:
                view = service._view(saved, service._checked_scope(saved), service._utc_now())
            result = {'progress_id': str(store.progress_id), 'view': view}
    return JsonResponse(result)


@_endpoint('GET')
def state(request, progress_id):
    store = _owned_store(request, progress_id=progress_id)
    with service._using_adapter(store):
        result = service.state(store.handle)
    return JsonResponse(result)


@_endpoint('GET')
def source(request, progress_id):
    store = _owned_store(request, progress_id=progress_id)
    with service._using_adapter(store):
        result = service.source(store.handle)
    return JsonResponse(result)


@_endpoint('POST')
def action(request, progress_id):
    revision, command_id, command, choice, value = views._action_body(request)
    store = _owned_store(request, progress_id=progress_id)
    with service._using_adapter(store):
        result = service.act(store.handle, revision, command_id, command, choice, value)
    return JsonResponse(result)


@_endpoint('POST')
def ask(request, progress_id):
    revision, command_id, query = views._ask_body(request)
    store = _owned_store(request, progress_id=progress_id)
    with service._using_adapter(store):
        result = service.ask(store.handle, revision, command_id, query)
    return JsonResponse(result)


_ACCOUNT_BUILD = Path(__file__).resolve().parents[2] / 'web' / 'account-alpha-dist'


@_endpoint('GET')
def index(request):
    try:
        return HttpResponse(views._asset_bytes('index.html', build_dir=_ACCOUNT_BUILD),
                            content_type='text/html; charset=utf-8')
    except (OSError, ValueError):
        return views.unavailable(request)


@_endpoint('GET')
def asset(request, name):
    match = views._ASSET.fullmatch(name)
    if match is None:
        return views.not_found(request)
    try:
        return HttpResponse(views._asset_bytes(name, in_assets=True, build_dir=_ACCOUNT_BUILD),
                            content_type=views._ASSET_TYPES[match[1]])
    except (OSError, ValueError):
        return views.not_found(request)
