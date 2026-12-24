/** Unwired proof preparation. The future coordinator owns runtime admission and processes. */
import { isDeepStrictEqual } from 'node:util';

const origin = 'http://127.0.0.1:5175';
const base = '/api/alpha-account/';
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function allowedRequest(request) {
  const url = new URL(request.url());
  if (url.origin !== origin || url.username || url.password || url.search || url.hash) return false;
  const endpoint = url.pathname;
  if (request.method() === 'GET') return endpoint === '/' || endpoint === '/favicon.ico'
    || /^\/assets\/[A-Za-z0-9_-]+\.(js|css|svg|woff2)$/.test(endpoint)
    || [base + 'bootstrap', base + 'lessons'].includes(endpoint)
    || new RegExp('^' + base + 'progress/' + uuid.source.slice(1, -1) + '/(state|source)$').test(endpoint);
  if (request.method() === 'POST') return ['login', 'logout', 'start'].some(name => endpoint === base + name)
    || new RegExp('^' + base + 'progress/' + uuid.source.slice(1, -1) + '/(action|ask)$').test(endpoint);
  return false;
}
const checks = ['hint-before-checkpoint', 'same-view-after-checkpoint', 'summary-after-relogin', 'owner-denial', 'authorized-source-and-independent-denial'];
const require = value => { if (!value) throw new Error('assertion'); };
const object = value => value && typeof value === 'object' && !Array.isArray(value);
function fixturesValid(value) {
  return object(value) && Object.keys(value).sort().join('|') === 'a|b'
    && Object.entries(value).every(([key, actor]) => object(actor)
      && Object.keys(actor).sort().join('|') === (key === 'a' ? 'password|resource_id|username' : 'password|username')
      && typeof actor.username === 'string' && /^[A-Za-z0-9._-]{1,64}$/.test(actor.username)
      && typeof actor.password === 'string' && actor.password.length >= 8 && actor.password.length <= 128
      && (key !== 'a' || (typeof actor.resource_id === 'string' && uuid.test(actor.resource_id))))
    && value.a.username !== value.b.username;
}

// Serialized by Playwright. Keep all state inside the handle for one click.
export function armLessonCapture({endpoint, method: expectedMethod}) {
  const progress = /^\/api\/alpha-account\/progress\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\/(action|source)$/.exec(endpoint);
  const requiredMethod = endpoint === '/api/alpha-account/start' || progress?.[1] === 'action'
    ? 'POST' : progress?.[1] === 'source' ? 'GET' : null;
  if (window.location.origin !== 'http://127.0.0.1:5175' || typeof endpoint !== 'string' || !requiredMethod || requiredMethod !== expectedMethod) {
    throw new Error('invalid capture target');
  }
  const original = window.fetch;
  const expected = window.location.origin + endpoint;
  let count = 0, taken = false, closed = false, reader, pending, timer;
  function cancel() {
    if (reader) void reader.cancel().catch(() => {});
  }
  async function boundedCopy(response) {
    if (closed || count !== 1 || response.url !== expected || response.redirected) return null;
    reader = response.clone().body.getReader();
    const bytes = new Uint8Array(16384);
    let size = 0;
    try {
      while (!closed) {
        const {done, value} = await reader.read();
        if (done) return Array.from(bytes.subarray(0, size));
        if (value.byteLength > bytes.length - size) {
          cancel();
          return 'oversize';
        }
        bytes.set(value, size);
        size += value.byteLength;
      }
      return null;
    } finally {
      reader.releaseLock();
      reader = undefined;
    }
  }
  function observed(input, init) {
    const request = input instanceof Request;
    const url = new URL(request ? input.url : input, window.location.origin);
    const method = init?.method ?? (request ? input.method : 'GET');
    const result = original.apply(window, arguments);
    if (!closed && method === expectedMethod && url.href === expected && ++count === 1) {
      // Register the clone before application code can consume the original.
      pending = result.then(boundedCopy).catch(() => null);
    }
    return result;
  }
  window.fetch = observed;
  return {
    async take() {
      if (closed || taken || count !== 1) return null;
      taken = true;
      try {
        const bytes = await Promise.race([pending, new Promise(resolve => {
          timer = setTimeout(() => { cancel(); resolve(null); }, 5000);
        })]);
        return !closed && count === 1 ? bytes : null;
      } finally { clearTimeout(timer); }
    },
    close() {
      closed = true;
      cancel();
      pending = undefined;
      if (window.fetch !== observed) return false;
      window.fetch = original;
      return count === 1;
    },
  };
}

export async function runAccountJourney(browser, fixtures, checkpoint, { signal, timeoutMs = 90000 } = {}) {
  const contexts = [];
  const lifetime = new AbortController();
  let stage = 'fixture';
  let ended = false;
  let stopped = '';
  let timer;
  let onAbort;
  let releaseCapture;
  let failure;
  let result;
  let networkFailed = false;
  let pageFailed = false;
  const active = () => { require(!ended && !signal?.aborted); };
  const step = async operation => { active(); const value = await operation(); active(); return value; };
  async function boundedClose(operation) {
    let deadline;
    try {
      return await Promise.race([
        Promise.resolve().then(operation).then(() => true, () => false),
        new Promise(resolve => { deadline = setTimeout(() => resolve(false), 3000); }),
      ]);
    } finally { clearTimeout(deadline); }
  }
  async function makeContext() {
    active();
    const context = await browser.newContext({ viewport: { width: 390, height: 1000 }, serviceWorkers: 'block' });
    contexts.push(context);
    if (ended || signal?.aborted) { await boundedClose(() => context.close()); active(); }
    await step(() => context.route('**/*', async route => {
      let allowed = false;
      try { allowed = allowedRequest(route.request()); }
      catch { /* A malformed URL is a fixed refusal, never a log entry. */ }
      if (!allowed) { networkFailed = true; await route.abort().catch(() => {}); }
      else await route.continue().catch(() => { if (!ended) networkFailed = true; });
    }));
    const page = await step(() => context.newPage());
    page.setDefaultTimeout(Math.min(timeoutMs, 5000));
    page.on('pageerror', () => { if (!ended) pageFailed = true; });
    return { context, page };
  }
  async function login(page, actor, navigate = true) {
    if (navigate) await step(() => page.goto(origin));
    await step(() => page.locator('[data-account-username]').fill(actor.username));
    await step(() => page.locator('[data-account-password]').fill(actor.password));
    await step(() => page.locator('[data-account-login]').click());
    await step(() => page.locator('[data-account-auth="signed_in"]').waitFor());
  }
  async function readResponse(operation, page, endpoint, click, method = 'POST') {
    const previous = stage;
    stage = operation + '_missing';
    active();
    const capture = await page.evaluateHandle(armLessonCapture, {endpoint, method});
    // A response waiter can outlive the journey. Share cleanup with the timeout path.
    let closing;
    const release = () => closing ??= (async () => {
      const restored = await capture.evaluate(handle => handle.close()).catch(() => false);
      const disposed = await capture.dispose().then(() => true, () => false);
      return restored && disposed;
    })();
    releaseCapture = release;
    let complete = false;
    try {
      const result = await observe();
      complete = true;
      return result;
    } finally {
      const released = await release();
      if (releaseCapture === release) releaseCapture = undefined;
      if (complete) {
        stage = operation + '_body';
        require(released);
        stage = previous;
      }
    }

    async function observe() {
      active();
      // Attach a rejection handler immediately so a failed click cannot leak a later SDK error.
      const waiting = page.waitForResponse(response => {
        try { return response.url() === origin + endpoint && response.request().method() === method; }
        catch { return false; }
      }).then(response => response, () => null);
      stage = operation + '_click';
      await step(click);
      stage = operation + '_missing';
      const response = await step(() => waiting);
      require(response);
      stage = operation + '_status';
      require(response.status() === 200);
      const value = await decodeResponse(response, operation, capture);
      stage = previous;
      return value;
    }
  }
  async function decodeResponse(response, operation, capture) {
    // Direct denial/state probes retain their own stage.
    if (operation) stage = operation + '_type';
    require(response.headers()['content-type']?.split(';', 1)[0] === 'application/json');
    if (operation) stage = operation + '_body';
    let bytes;
    if (operation) {
      require(capture);
      const copy = await step(() => capture.evaluate(handle => handle.take()));
      require(copy !== null);
      stage = operation + '_size';
      require(Array.isArray(copy) && copy.length <= 16384
        && copy.every(byte => Number.isInteger(byte) && byte >= 0 && byte <= 255));
      bytes = Buffer.from(copy);
    } else {
      bytes = await step(() => response.body());
    }
    if (operation) stage = operation + '_size';
    require(Buffer.isBuffer(bytes) && bytes.length <= 16384);
    if (operation) stage = operation + '_json';
    return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  }
  async function open(page) {
    const value = await readResponse('open', page, base + 'start', () => page.locator(`[data-account-open="${fixtures.a.resource_id}"]`).click());
    require(object(value) && Object.keys(value).sort().join('|') === 'progress_id|view'
      && typeof value.progress_id === 'string' && uuid.test(value.progress_id)
      && object(value.view) && ['explanation', 'question', 'feedback', 'summary'].includes(value.view.stage));
    await step(() => page.locator(`[data-alpha-stage="${value.view.stage}"]`).waitFor());
    return value;
  }
  async function summaryVisible(page, summary, prefix = 'summary') {
    stage = `${prefix}_support`;
    require(object(summary.support) && summary.support.first === 'hint' && typeof summary.support.practice === 'string');
    for (const row of ['first', 'practice']) {
      stage = `${prefix}_dom_${row}`;
      const node = page.locator(`[data-alpha-${row}]`);
      require(await step(() => node.getAttribute('data-assisted')) === String(summary[row].assisted));
      require(await step(() => node.getAttribute('data-correct')) === String(summary[row].correct));
      require(await step(() => node.getAttribute('data-support')) === summary.support[row]);
    }
  }
  const normalizeText = text => text.replace(/\s*([+−=÷×])\s*/g, '$1').replace(/\s+/g, ' ').trim();
  async function visibleSource(page, progress, expectedText, expectedSource = null) {
    const value = await readResponse('source', page, base + `progress/${progress}/source`,
      () => page.locator('[data-alpha-source]').click(), 'GET');
    require(object(value) && Object.keys(value).sort().join('|') === 'provenance|text|title|version'
      && value.version === 1 && value.provenance === 'original-authored'
      && typeof value.title === 'string' && value.title.length > 0 && value.title.length <= 256
      && typeof value.text === 'string' && value.text === expectedText
      && (expectedSource === null || isDeepStrictEqual(value, expectedSource)));
    await step(() => page.locator('[data-alpha-source][aria-expanded="true"]').waitFor());
    require(await step(() => page.locator('#alpha-source-panel h2').textContent()) === value.title);
    const visible = await step(() => page.locator('#alpha-source-panel > p:last-child').textContent());
    require(typeof visible === 'string' && normalizeText(visible) === normalizeText(value.text));
    require((await step(() => page.locator('#alpha-source-panel .alpha-source__meta bdi').textContent()))?.trim()
      === new Intl.NumberFormat('ar-EG', { useGrouping: false }).format(value.version));
    await step(() => page.locator('[data-alpha-source]').click());
    await step(() => page.locator('[data-alpha-source][aria-expanded="false"]').waitFor());
    return value;
  }
  const primary = page => page.locator('[data-alpha-primary]').click();
  const waitStage = (page, value) => step(() => page.locator(`[data-alpha-stage="${value}"]`).waitFor());
  async function work() {
    stage = 'hint';
    const a = await makeContext();
    stage = 'hint_login';
    await login(a.page, fixtures.a);
    stage = 'hint_open';
    const started = await open(a.page);
    require(started.view.stage === 'explanation' && started.view.lesson?.id === 'fractions-same-denominator');
    require(started.view.source_available === true && typeof started.view.body === 'string' && started.view.body.length > 0);
    stage = 'hint_source';
    const originalSource = await visibleSource(a.page, started.progress_id, started.view.body);
    stage = 'hint_continue';
    await step(() => primary(a.page));
    stage = 'hint_dom_wait';
    await waitStage(a.page, 'question');
    const endpoint = base + `progress/${started.progress_id}/action`;
    const hinted = await readResponse('hint', a.page, endpoint, () => a.page.locator('[data-alpha-hint]').click());
    stage = 'hint_payload';
    require(hinted.stage === 'question' && hinted.question?.phase === 'guided' && hinted.question?.hint_used === true
      && Array.isArray(hinted.question.hints) && hinted.question.hints.length === 1 && typeof hinted.question.hints[0] === 'string');
    stage = 'hint_dom';
    require((await step(() => a.page.locator('#alpha-hint-text p').textContent()))?.trim() === hinted.question.hints[0]);

    stage = 'checkpoint';
    // Only the future coordinator can prove an actual restart/deadline/process boundary.
    await step(() => checkpoint({ kind: 'restart', progress_id: started.progress_id }, { signal: lifetime.signal }));
    await step(() => a.page.reload());
    const resumed = await open(a.page);
    require(resumed.progress_id === started.progress_id && isDeepStrictEqual(resumed.view, hinted));
    require(resumed.view.source_available === true);
    await visibleSource(a.page, started.progress_id, started.view.body, originalSource);
    require((await step(() => a.page.locator('#alpha-hint-text p').textContent()))?.trim() === hinted.question.hints[0]);

    stage = 'summary_first_answer';
    await step(() => a.page.locator('input[type=radio][value=b]').check());
    await step(() => primary(a.page)); await waitStage(a.page, 'feedback');
    stage = 'summary_practice_open';
    const practice = await readResponse('practice', a.page, endpoint, () => primary(a.page));
    require(practice.stage === 'question' && practice.source_available === false);
    stage = 'practice_dom_wait';
    await waitStage(a.page, 'question');
    stage = 'summary_source_hidden';
    require(await step(() => a.page.locator('[data-alpha-source]').count()) === 0);
    stage = 'summary_source_denial';
    const deniedSource = await step(() => a.context.request.get(origin + base + `progress/${started.progress_id}/source`, { timeout: 5000, maxRedirects: 0 }));
    require(deniedSource.status() === 403 && isDeepStrictEqual(await decodeResponse(deniedSource), { error: 'source_denied' }));
    stage = 'summary_state_unchanged';
    const unchangedState = await step(() => a.context.request.get(origin + base + `progress/${started.progress_id}/state`, { timeout: 5000, maxRedirects: 0 }));
    require(unchangedState.status() === 200 && isDeepStrictEqual(await decodeResponse(unchangedState), practice));
    stage = 'summary_practice_answer';
    await step(() => a.page.locator('input[type=radio][value=c]').check());
    await step(() => primary(a.page)); await waitStage(a.page, 'feedback');
    stage = 'summary_response';
    const summary = await readResponse('summary', a.page, endpoint, () => primary(a.page));
    stage = 'summary_payload';
    require(summary.stage === 'summary' && summary.summary?.first?.assisted === true && summary.summary?.practice?.assisted === false
      && summary.summary?.first?.correct === true && summary.summary?.practice?.correct === true);
    stage = 'summary_dom_wait';
    await waitStage(a.page, 'summary');
    await summaryVisible(a.page, summary.summary);
    stage = 'summary_logout';
    await step(() => a.page.locator('[data-account-logout]').click());
    await step(() => a.page.locator('[data-account-login]').waitFor());
    require(await step(() => a.page.locator('[data-alpha-stage]').count()) === 0);
    stage = 'summary_relogin';
    await login(a.page, fixtures.a, false);
    const returned = await open(a.page);
    require(returned.progress_id === started.progress_id && isDeepStrictEqual(returned.view, summary));
    await summaryVisible(a.page, summary.summary, 'summary_relogin');

    stage = 'owner';
    const b = await makeContext(); await login(b.page, fixtures.b);
    require(await step(() => b.page.locator('[data-alpha-stage]').count()) === 0
      && await step(() => b.page.locator(`[data-account-open="${fixtures.a.resource_id}"]`).count()) === 0);
    for (const kind of ['state', 'source']) {
      const response = await step(() => b.context.request.get(origin + base + `progress/${started.progress_id}/${kind}`, { timeout: 5000, maxRedirects: 0 }));
      require(response.status() === 404);
      require(isDeepStrictEqual(await decodeResponse(response), { error: 'progress_not_found' }));
    }
    require(!networkFailed && !pageFailed);
    return { checks: [...checks], provider_calls: 'none' };
  }
  try {
    require(fixturesValid(fixtures) && typeof checkpoint === 'function'
      && Number.isInteger(timeoutMs) && timeoutMs > 0 && timeoutMs <= 90000
      && (signal === undefined || signal instanceof AbortSignal));
    if (signal?.aborted) { stopped = 'cancelled'; throw new Error('stopped'); }
    active();
    const interrupted = new Promise((_, reject) => {
      onAbort = () => { ended = true; lifetime.abort(); stopped = 'cancelled'; reject(new Error('stopped')); };
      signal?.addEventListener('abort', onAbort, { once: true });
      timer = setTimeout(() => { ended = true; lifetime.abort(); stopped = 'timeout'; reject(new Error('stopped')); }, timeoutMs);
    });
    result = await Promise.race([work(), interrupted]);
  } catch { failure = new Error('combined_account_case:' + (stopped || stage)); }
  finally {
    ended = true; lifetime.abort(); clearTimeout(timer);
    if (onAbort) signal?.removeEventListener('abort', onAbort);
    const cleanup = contexts.map(context => () => context.close());
    if (releaseCapture) cleanup.unshift(releaseCapture);
    const closed = await Promise.all(cleanup.map(boundedClose));
    if (closed.some(value => !value)) failure = new Error('combined_account_case:cleanup');
  }
  if (failure) throw failure;
  return result;
}
