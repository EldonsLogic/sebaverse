"""Read-only probe of learner-visible responses from the running local alpha (127.0.0.1:5175)."""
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

out = []
lessons = Learner().get('lessons')
out.append({'label': 'picker', 'lessons': lessons})
# Path 1: two hints, item1 for each option over separate sessions; item 2 each feedback kind; item 3 shown.
for c1 in 'abc':
    L = Learner(); L.start('melting-mass'); snap(f'intro', L.view, out, L) if c1 == 'a' else None
    v = L.act('continue');
    if c1 == 'a': snap('explanation', v, out, L)
    if c1 == 'a':
        snap('item1-question', v, out, L)
        v = L.act('hint'); snap('item1-hint1', v, out, L)
        v = L.act('hint'); snap('item1-hint2', v, out, L)
    v = L.act('answer', choice=c1); snap(f'item1-feedback-{c1}', v, out, L)
    if c1 == 'a':
        v = L.act('continue'); snap('item2-question', v, out, L)
for val, tag in (('50', 'correct'), ('230', 'incorrect'), ('5 0', 'unparseable')):
    L = Learner(); L.start('melting-mass'); L.act('continue'); L.act('answer', choice='a'); L.act('continue')
    v = L.act('answer', value=val); snap(f'item2-feedback-{tag}', v, out, L)
    if tag == 'correct':
        v = L.act('continue'); snap('item3-question', v, out, L)
        v = L.act('answer', choice='b'); snap('item3-feedback-b', v, out, L)
        v = L.act('continue'); snap('summary', v, out, L)
json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
