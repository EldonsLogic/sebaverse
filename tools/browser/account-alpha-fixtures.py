"""Emit authored synthetic presentation fixtures; no account, database or model run."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
for name in ('POSTGRES_DB', 'POSTGRES_USER', 'POSTGRES_PASSWORD', 'POSTGRES_HOST', 'POSTGRES_PORT'):
    os.environ.pop(name, None)
os.environ.update(SEBAVERSE_ENV='local', DJANGO_DEBUG='1', DJANGO_SETTINGS_MODULE='config.settings')
import django

django.setup()
from teaching_alpha import service

cookie, view = service.start(None, 'fractions-same-denominator')
views = [view]
for action, choice in [('continue', None), ('hint', None), ('answer', 'b'),
                       ('continue', None), ('answer', 'c'), ('continue', None)]:
    view = service.act(cookie, view['revision'], 'fixture' + str(len(views)), action, choice)
    views.append(view)
print(json.dumps({'lesson': next(row for row in service.lesson_list()['lessons']
                                if row['id'] == 'fractions-same-denominator'),
                  'views': views, 'source': service.source(cookie)}, ensure_ascii=False))
