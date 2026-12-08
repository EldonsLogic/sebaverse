"""AUTH-058: read-only probe of every learner-visible response before and at the melting transfer question,
from the running local alpha (127.0.0.1:5175). Adapted from the AUTH-057 reason-exposure probe."""
import json, http.cookiejar, urllib.request, itertools, sys
BASE = 'http://127.0.0.1:5175'
ids = itertools.count(1)

class Learner:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.token = self.get('bootstrap')['csrf_token']
        self.view = None
    def get(self, path):
        with self.op.open(f'{BASE}/api/alpha/{path}') as r:
            return json.load(r)
    def post(self, path, body):
        req = urllib.request.Request(f'{BASE}/api/alpha/{path}', json.dumps(body).encode(), method='POST',
            headers={'Content-Type': 'application/json', 'Origin': BASE, 'X-CSRFToken': self.token})
        try:
            with self.op.open(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)
    def start(self, lesson):
        s, self.view = self.post('start', {'lesson_id': lesson}); assert s == 200
    def act(self, action, **f):
        s, v = self.post('action', {'revision': self.view['revision'], 'command_id': f'p-{next(ids)}', 'action': action, **f})
        assert s == 200, (s, v); self.view = v; return v

def snap(label, v, out, learner):
    entry = {'label': label, 'stage': v['stage'], 'title': v['title'], 'body': v['body'],
             'source_available': v['source_available'], 'question': v['question'], 'feedback': v['feedback'],
             'summary': v['summary']}
    if v['source_available']:
        entry['source_card'] = learner.get('source')
    out.append(entry)


def to_question(L, out, record):
    """Continue until a question stage, snapshotting each stage on the way."""
    while L.view['stage'] != 'question':
        v = L.act('continue')
        if record:
            snap(f"stage-{v['stage']}", v, out, L)
    return L.view

out = []
lessons = Learner().get('lessons')
out.append({'label': 'picker', 'lessons': lessons})
for c1 in 'abc':
    L = Learner(); L.start('melting-mass')
    first = c1 == 'a'
    if first:
        snap('start-' + L.view['stage'], L.view, out, L)
    to_question(L, out, first)
    if first:
        v = L.act('hint'); snap('item1-hint1', v, out, L)
        v = L.act('hint'); snap('item1-hint2', v, out, L)
    v = L.act('answer', choice=c1); snap(f'item1-feedback-{c1}', v, out, L)
    v = L.act('continue'); snap(f'transfer-question-after-item1-{c1}', v, out, L)
for ct in 'abc':
    L = Learner(); L.start('melting-mass'); to_question(L, out, False)
    L.act('answer', choice='a'); L.act('continue')
    v = L.act('answer', choice=ct); snap(f'transfer-feedback-{ct}', v, out, L)
    if ct == 'c':
        v = L.act('continue'); snap('prediction-question', v, out, L)
        v = L.act('answer', value='50'); snap('prediction-feedback-correct', v, out, L)
        v = L.act('continue'); snap('reason-question', v, out, L)
        v = L.act('answer', choice='b'); snap('reason-feedback-b', v, out, L)
        v = L.act('continue'); snap('summary-melting-transfer-right', v, out, L)
json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
