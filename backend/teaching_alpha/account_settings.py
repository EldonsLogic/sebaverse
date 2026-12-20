"""Dedicated opt-in server settings for pre-provisioned synthetic learner accounts."""
import os
from django.core.exceptions import ImproperlyConfigured

if os.environ.get('SEBAVERSE_ENV') != 'local' or os.environ.get('SEBAVERSE_ENABLE_ACCOUNT_ALPHA') != '1':
    raise ImproperlyConfigured('Synthetic account alpha is disabled.')
if len(os.environ.get('DJANGO_SECRET_KEY', '').strip()) < 50:
    raise ImproperlyConfigured('Synthetic accounts require an independent environment secret.')

from config.settings import *  # noqa: F403,E402 -- same validated database/driver configuration.

if DATABASES['default']['ENGINE'] != 'django.db.backends.postgresql':
    raise ImproperlyConfigured('Synthetic accounts require explicit qualified PostgreSQL.')
SECRET_KEY = os.environ['DJANGO_SECRET_KEY']
ACCOUNT_ALPHA_ENABLED = True
ALPHA_PROGRESS_STORE = 'postgres'
DEBUG = False
ALLOWED_HOSTS = ['127.0.0.1']
ROOT_URLCONF = 'teaching_alpha.account_urls'
MIDDLEWARE = ['teaching_alpha.views.AlphaBoundary',
              'django.contrib.sessions.middleware.SessionMiddleware',
              'django.middleware.csrf.CsrfViewMiddleware',
              'django.contrib.auth.middleware.AuthenticationMiddleware']
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_NAME = 'account_session'
SESSION_COOKIE_PATH = '/api/alpha-account'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Strict'
SESSION_COOKIE_SECURE = False  # Exact loopback HTTP boundary; production startup forbidden above.
SESSION_COOKIE_AGE = 1800
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = False
CSRF_COOKIE_NAME = 'account_csrf'
CSRF_COOKIE_PATH = '/api/alpha-account'
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Strict'
CSRF_COOKIE_SECURE = False
CSRF_FAILURE_VIEW = 'teaching_alpha.views.csrf_denied'
CSRF_TRUSTED_ORIGINS = []
DATA_UPLOAD_MAX_MEMORY_SIZE = 4096
LOGGING = {'version': 1, 'disable_existing_loggers': True,
           'handlers': {'discard': {'class': 'logging.NullHandler'}},
           'root': {'handlers': ['discard']},
           'loggers': {'django': {'handlers': ['discard'], 'propagate': False}}}
