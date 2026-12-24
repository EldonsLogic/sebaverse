"""Constrained same-origin HTTP boundary around the alpha service."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import stat
import unicodedata

from django.core.exceptions import RequestDataTooBig
from django.http import HttpResponse, JsonResponse, UnreadablePostError
from django.middleware.csrf import get_token

from . import lessons, service
from .lessons.types import CHOICE_IDS, NUMERIC_MAX_CHARS


HOST = '127.0.0.1:5175'
ORIGIN = f'http://{HOST}'
_COOKIE = 'alpha_session'
_COOKIE_PATH = '/api/alpha'
_BODY_LIMIT = 4096
_ASK_MAX_CHARS = 300
_COMMAND_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
_CONTENT_LENGTH = re.compile(r'[0-9]+')
ALPHA_BUILD_DIR = Path(__file__).resolve().parents[2] / 'web' / 'alpha-dist'
_ASSET = re.compile(r'[a-zA-Z0-9_-]{1,80}-[a-zA-Z0-9_-]{8,32}\.(js|css|svg)')
_ASSET_TYPES = {'js': 'application/javascript', 'css': 'text/css', 'svg': 'image/svg+xml'}
_ASSET_LIMIT = 1024 * 1024
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def _error(code, status):
    return JsonResponse({'error': code}, status=status)


def _secure(response):
    response['Cache-Control'] = 'no-store'
    response['Content-Security-Policy'] = _CSP
    response['X-Content-Type-Options'] = 'nosniff'
    response['X-Frame-Options'] = 'DENY'
    response['Referrer-Policy'] = 'no-referrer'
    response['Cross-Origin-Resource-Policy'] = 'same-origin'
    return response


class AlphaBoundary:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        denial = self._preflight(request)
        return _secure(self.get_response(request) if denial is None else denial)

    @staticmethod
    def _preflight(request):
        if request.META.get('HTTP_HOST') != HOST or request.META.get('REMOTE_ADDR') != '127.0.0.1':
            return _error('invalid_host', 403)
        if request.META.get('QUERY_STRING'):
            return _error('invalid_request', 400)
        if request.method == 'POST':
            if request.META.get('HTTP_ORIGIN') != ORIGIN:
                return _error('invalid_origin', 403)
            if request.META.get('CONTENT_TYPE') != 'application/json' or 'HTTP_TRANSFER_ENCODING' in request.META:
                return _error('invalid_request', 400)
            length = request.META.get('CONTENT_LENGTH', '')
            if not _CONTENT_LENGTH.fullmatch(length):
                return _error('invalid_request', 400)
            if len(length) > len(str(_BODY_LIMIT)) or int(length) > _BODY_LIMIT:
                return _error('body_too_large', 413)
            if int(length) == 0:
                return _error('invalid_request', 400)
        return None

    @staticmethod
    def process_exception(_request, exception):
        if isinstance(exception, service.AlphaError):
            return _error(exception.code, exception.status)
        return _error('service_unavailable', 503)


def csrf_denied(_request, reason=''):
    return _error('csrf_denied', 403)


def bad_request(_request, exception):
    return _error('invalid_request', 400)


def forbidden(_request, exception):
    return _error('scope_denied', 403)


def not_found(_request, exception=None):
    return _error('not_found', 404)


def unavailable(_request):
    return _error('service_unavailable', 503)


def _method_error(method):
    response = _error('invalid_method', 405)
    response['Allow'] = method
    return response


def _unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _integer(token):
    if len(token) > 16:
        raise ValueError
    return int(token)


def _reject_number(_token):
    raise ValueError


def _parse_body(request):
    try:
        raw = request.body
        if len(raw) != int(request.META['CONTENT_LENGTH']):
            raise ValueError
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_members, parse_int=_integer,
                           parse_float=_reject_number, parse_constant=_reject_number)
        if type(value) is not dict:
            raise ValueError
        return value
    except RequestDataTooBig:
        raise service.AlphaError('body_too_large', 413) from None
    except (UnreadablePostError, ValueError, RecursionError):
        raise service.AlphaError('invalid_request', 400) from None


def _empty_body(request):
    if _parse_body(request):
        raise service.AlphaError('invalid_request', 400)


def _start_body(request):
    value = _parse_body(request)
    lesson_id = value.get('lesson_id')
    if value.keys() != {'lesson_id'} or type(lesson_id) is not str or lessons.get(lesson_id) is None:
        raise service.AlphaError('invalid_request', 400)
    return lesson_id


def _navigate_body(request):
    value = _parse_body(request)
    screen = value.get('screen')
    if screen == 'picker' and value.keys() == {'screen'}:
        return 'picker', None
    lesson_id = value.get('lesson_id')
    if (
        screen == 'intro' and value.keys() == {'screen', 'lesson_id'}
        and type(lesson_id) is str and lessons.get(lesson_id) is not None
    ):
        return 'intro', lesson_id
    raise service.AlphaError('invalid_request', 400)


def _numeric_value(value):
    """1..16 characters and not whitespace-only (the grader would raise, a 503); a lone surrogate also breaks the
    core's UTF-8 command digest, so it is refused here. Every other string, control characters included, is graded."""
    return (
        type(value) is str and 0 < len(value) <= NUMERIC_MAX_CHARS and bool(value.strip())
        and not any(unicodedata.category(char) == 'Cs' for char in value)
    )


def _action_body(request):
    value = _parse_body(request)
    action = value.get('action')
    keys = {'revision', 'command_id', 'action'}
    answer_fields = value.keys() & {'choice', 'value'}
    if action == 'answer':
        keys |= answer_fields
    revision, command_id = value.get('revision'), value.get('command_id')
    choice, numeric = value.get('choice'), value.get('value')
    if (
        value.keys() != keys or type(action) is not str or action not in ('continue', 'hint', 'answer')
        or type(revision) is not int or not 0 <= revision <= service.MAX_REVISION
        or type(command_id) is not str or not _COMMAND_ID.fullmatch(command_id)
        or (action == 'answer' and (
            len(answer_fields) != 1
            or ('choice' in answer_fields and (type(choice) is not str or choice not in CHOICE_IDS))
            or ('value' in answer_fields and not _numeric_value(numeric))
        ))
    ):
        raise service.AlphaError('invalid_request', 400)
    return revision, command_id, action, choice, numeric


def _ask_body(request):
    value = _parse_body(request)
    revision, command_id, query = value.get('revision'), value.get('command_id'), value.get('query')
    if (
        value.keys() != {'revision', 'command_id', 'query'}
        or type(revision) is not int or not 0 <= revision <= service.MAX_REVISION
        or type(command_id) is not str or not _COMMAND_ID.fullmatch(command_id)
        or type(query) is not str or not query.strip() or len(query) > _ASK_MAX_CHARS
        or any(unicodedata.category(char) in ('Cc', 'Cs') for char in query)
    ):
        raise service.AlphaError('invalid_request', 400)
    return revision, command_id, query


def _asset_bytes(name, *, in_assets=False, build_dir=None):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        directory = os.open(ALPHA_BUILD_DIR if build_dir is None else build_dir, flags)
        stack.callback(os.close, directory)
        if in_assets:
            directory = os.open('assets', flags, dir_fd=directory)
            stack.callback(os.close, directory)
        stream = stack.enter_context(os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                                       dir_fd=directory), 'rb'))
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > _ASSET_LIMIT:
            raise ValueError
        data = stream.read(_ASSET_LIMIT + 1)
        if len(data) > _ASSET_LIMIT:
            raise ValueError
        return data


def index(request):
    if request.method != 'GET':
        return _method_error('GET')
    try:
        return HttpResponse(_asset_bytes('index.html'), content_type='text/html; charset=utf-8')
    except (OSError, ValueError):
        return unavailable(request)


def asset(request, name):
    if request.method != 'GET':
        return _method_error('GET')
    match = _ASSET.fullmatch(name)
    if match is None:
        return not_found(request)
    try:
        return HttpResponse(_asset_bytes(name, in_assets=True), content_type=_ASSET_TYPES[match[1]])
    except (OSError, ValueError):
        return not_found(request)


def bootstrap(request):
    if request.method != 'GET':
        return _method_error('GET')
    return JsonResponse({'csrf_token': get_token(request)})


def lesson_list(request):
    if request.method != 'GET':
        return _method_error('GET')
    return JsonResponse(service.lesson_list())


def _set_cookie(response, value, *, max_age=None):
    response.set_cookie(_COOKIE, value, max_age=max_age, path=_COOKIE_PATH, httponly=True, samesite='Strict')
    return response


def start(request):
    if request.method != 'POST':
        return _method_error('POST')
    lesson_id = _start_body(request)
    cookie, view = service.start(request.COOKIES.get(_COOKIE), lesson_id)
    return _set_cookie(JsonResponse(view), cookie)


def navigate(request):
    if request.method != 'POST':
        return _method_error('POST')
    screen, lesson_id = _navigate_body(request)
    cookie, view = service.navigate(request.COOKIES.get(_COOKIE), screen, lesson_id)
    response = JsonResponse(view)
    return _set_cookie(response, cookie) if cookie is not None else response


def state(request):
    if request.method != 'GET':
        return _method_error('GET')
    return JsonResponse(service.state(request.COOKIES.get(_COOKIE)))


def source(request):
    if request.method != 'GET':
        return _method_error('GET')
    return JsonResponse(service.source(request.COOKIES.get(_COOKIE)))


def action(request):
    if request.method != 'POST':
        return _method_error('POST')
    return JsonResponse(service.act(request.COOKIES.get(_COOKIE), *_action_body(request)))


def ask(request):
    if request.method != 'POST':
        return _method_error('POST')
    return JsonResponse(service.ask(request.COOKIES.get(_COOKIE), *_ask_body(request)))


def reset(request):
    if request.method != 'POST':
        return _method_error('POST')
    _empty_body(request)
    try:
        service.reset(request.COOKIES.get(_COOKIE))
        response = JsonResponse({'reset': True})
    except service.AlphaError as exc:
        response = _error(exc.code, exc.status)
    return _set_cookie(response, '', max_age=0)
