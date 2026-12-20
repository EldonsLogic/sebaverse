"""Explicitly enabled Django settings for the synthetic loopback alpha."""

import os

from django.core.exceptions import ImproperlyConfigured


if os.environ.get('SEBAVERSE_ENV') != 'local' or os.environ.get('SEBAVERSE_ENABLE_TEACHING_ALPHA') != '1':
    raise ImproperlyConfigured('Teaching alpha is disabled.')
SECRET_KEY = os.environ.get('SEBAVERSE_ALPHA_SECRET', '')
if len(SECRET_KEY) < 32:
    raise ImproperlyConfigured('Teaching alpha requires an ephemeral process secret.')

DEBUG = False
ALLOWED_HOSTS = ['127.0.0.1']
INSTALLED_APPS = []
DATABASES = {'default': {'ENGINE': 'django.db.backends.dummy'}}
ROOT_URLCONF = 'teaching_alpha.urls'
MIDDLEWARE = ['teaching_alpha.views.AlphaBoundary', 'django.middleware.csrf.CsrfViewMiddleware']
DATA_UPLOAD_MAX_MEMORY_SIZE = 4096
USE_TZ = True
TIME_ZONE = 'UTC'
USE_I18N = False

CSRF_FAILURE_VIEW = 'teaching_alpha.views.csrf_denied'
CSRF_COOKIE_NAME = 'alpha_csrf'
CSRF_COOKIE_AGE = None
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Strict'
CSRF_COOKIE_PATH = '/api/alpha'
CSRF_TRUSTED_ORIGINS = []

LOGGING = {
    'version': 1,
    'disable_existing_loggers': True,
    'handlers': {'discard': {'class': 'logging.NullHandler'}},
    'root': {'handlers': ['discard']},
    'loggers': {'django': {'handlers': ['discard'], 'propagate': False}},
}

ALPHA_PROGRESS_STORE = os.environ.get('SEBAVERSE_ALPHA_PROGRESS', 'memory')
if ALPHA_PROGRESS_STORE not in ('memory', 'postgres'):
    raise ImproperlyConfigured('Unknown teaching alpha progress store.')
if ALPHA_PROGRESS_STORE == 'postgres':
    from config.environment import load_environment
    config = load_environment({**os.environ, 'DJANGO_DEBUG': '1'})
    if config['database']['ENGINE'] != 'django.db.backends.postgresql':
        raise ImproperlyConfigured('Saved progress needs explicit synthetic PostgreSQL configuration.')
    DATABASES = {'default': config['database']}
    INSTALLED_APPS = ['teaching_alpha']
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
