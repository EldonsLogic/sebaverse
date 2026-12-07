import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const base = 'http://127.0.0.1:5175';
const output = path.resolve('work/alpha-browser');
const apiPaths = new Set(['bootstrap', 'lessons', 'start', 'action', 'state', 'source', 'reset']);
const FRACTIONS = 'fractions-same-denominator';
const MELTING = 'melting-mass';
const results = [];
fs.mkdirSync(output, { recursive: true });

const browser = await chromium.launch({
  headless: true,
  executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  args: ['--disable-background-networking', '--disable-component-update', '--disable-sync', '--no-first-run'],
});

function endpoint(name) {
  return `${base}/api/alpha/${name}`;
}

async function payload(response, status = 200) {
  assert.equal(response.status(), status, new URL(response.url()).pathname);
  assert.match(response.headers()['content-type'] ?? '', /^application\/json\b/);
  return response.json();
}

async function denial(response, statuses) {
  assert(statuses.includes(response.status()), `Expected denial at ${new URL(response.url()).pathname}, received ${response.status()}`);
  const body = await payload(response, response.status());
  assert.deepEqual(Object.keys(body), ['error']);
  assert.match(body.error, /^[a-z_]{1,64}$/);
}

async function bootstrap(request) {
  const response = await request.get(endpoint('bootstrap'));
  const { csrf_token: token } = await payload(response);
  assert.equal(typeof token, 'string');
  assert(token.length >= 32);
  const cookie = response.headers()['set-cookie'] ?? '';
  assert.match(cookie, /\bHttpOnly\b/i);
  assert.match(cookie, /\bSameSite=Strict\b/i);
  return { Origin: base, 'X-CSRFToken': token };
}

async function openBrowser(width, height) {
  const context = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce', serviceWorkers: 'block' });
  const page = await context.newPage();
  const unexpected = [];
  const pageErrors = [];
  await instrument(page, unexpected, pageErrors);
  const response = await page.goto(base);
  assert.equal(response.status(), 200);
  assert.match(response.headers()['cache-control'] ?? '', /\bno-store\b/);
  assert.match(response.headers()['content-security-policy'] ?? '', /\bdefault-src\s+'none'/);
  assert.equal(await page.locator('html').getAttribute('lang'), 'ar');
  assert.equal(await page.locator('html').getAttribute('dir'), 'rtl');
  return { context, page, unexpected, pageErrors };
}

async function instrument(page, unexpected, pageErrors) {
  page.setDefaultTimeout(7_000);
  page.on('pageerror', error => pageErrors.push(error.name));
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    const relativeApi = url.pathname.slice('/api/alpha/'.length);
    const allowed = url.origin === base && (
      url.pathname === '/' || url.pathname === '/favicon.ico' || url.pathname.startsWith('/assets/') ||
      (url.pathname.startsWith('/api/alpha/') && apiPaths.has(relativeApi))
    );
    if (allowed) return route.continue();
    unexpected.push(url.origin + url.pathname);
    return route.abort();
  });
  await page.addInitScript(() => {
    window.alphaStorageWrites = [];
    const setItem = Storage.prototype.setItem;
    Storage.prototype.setItem = function (...args) {
      window.alphaStorageWrites.push('web-storage');
      return Reflect.apply(setItem, this, args);
    };
    const open = IDBFactory.prototype.open;
    IDBFactory.prototype.open = function (...args) {
      window.alphaStorageWrites.push('indexed-db');
      return Reflect.apply(open, this, args);
    };
  });
}

async function release(context) {
  // Free the server-side session slot (max 20 concurrent, 30 min TTL); any status is acceptable here.
  try {
    const token = (await (await context.request.get(endpoint('bootstrap'))).json()).csrf_token;
    await context.request.post(endpoint('reset'), { headers: { Origin: base, 'X-CSRFToken': token }, data: {} });
  } catch { /* context already closed or no session */ }
}

async function finishBrowser({ context, page, unexpected, pageErrors }) {
  await assertNoBrowserStorage(page);
  const cookies = await context.cookies();
  for (const cookie of cookies) {
    assert(['alpha_csrf', 'alpha_session'].includes(cookie.name), 'Only fixture CSRF/session cookies are used');
    assert.equal(cookie.httpOnly, true);
    assert.equal(cookie.sameSite, 'Strict');
    assert.equal(cookie.path, '/api/alpha');
    assert.equal(cookie.expires, -1);
  }
  assert.deepEqual(unexpected, [], 'No requests outside approved local routes');
  assert.deepEqual(pageErrors, [], 'No script exception');
  await release(context);
  await context.close();
}

async function assertNoBrowserStorage(page) {
  assert.deepEqual(await page.evaluate(() => ({ writes: window.alphaStorageWrites, local: localStorage.length, session: sessionStorage.length })), {
    writes: [], local: 0, session: 0,
  });
}

async function stage(page, expected, phase) {
  const suffix = phase ? `[data-alpha-phase="${phase}"]` : '';
  const main = page.locator(`main[data-alpha-stage="${expected}"]${suffix}`);
  await main.waitFor();
  return main;
}

async function scan(page, label) {
  const result = await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(requestAnimationFrame);
    const problems = [];
    const visible = element => {
      const rect = element.getBoundingClientRect();
      const style = getComputedStyle(element);
      return rect.width > 0 && rect.height > 0 && style.visibility === 'visible';
    };
    if (document.documentElement.scrollWidth > innerWidth + 1) problems.push('horizontal overflow');
    if (document.querySelectorAll('main').length !== 1 || document.querySelectorAll('h1').length !== 1) {
      problems.push('one main and h1 required');
    }
    for (const radio of document.querySelectorAll('input[type=radio]')) {
      if (!radio.labels.length || !radio.closest('fieldset')?.querySelector('legend')) problems.push('unlabelled radio/group');
    }
    for (const target of document.querySelectorAll('button:not(:disabled), a, summary, label:has(input)')) {
      if (!visible(target) || target.getBoundingClientRect().bottom < 0) continue;
      const { width, height } = target.getBoundingClientRect();
      if (width < 43.99 || height < 43.99) problems.push(`small target (${target.tagName})`);
    }
    let checkedMath = 0;
    for (const expression of document.querySelectorAll('.alpha-math')) {
      if (!visible(expression)) continue;
      const terms = Array.from(expression.querySelectorAll(':scope > bdi[dir=ltr]'));
      const positions = terms.map(term => term.getBoundingClientRect());
      checkedMath++;
      if (positions.length < 3 || positions.some((position, index) =>
        index > 0 && (position.left >= positions[index - 1].left || Math.abs(position.bottom - positions[0].bottom) > 1))) {
        problems.push('RTL expression order or wrapping');
      }
    }

    function rgb(value) {
      const channels = (value.match(/[\d.]+/g) ?? []).map(Number);
      if (value.startsWith('color(srgb')) return channels.map((channel, index) => index < 3 ? channel * 255 : channel);
      return channels;
    }
    function composite(foreground, background) {
      if (foreground.length < 3) return background;
      const alpha = foreground[3] ?? 1;
      return foreground.slice(0, 3).map((channel, index) => channel * alpha + background[index] * (1 - alpha));
    }
    function luminance(color) {
      return color.map(channel => channel / 255)
        .map(channel => channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4)
        .reduce((sum, channel, index) => sum + channel * [.2126, .7152, .0722][index], 0);
    }
    let checkedText = 0;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const element = node.parentElement;
      if (!node.textContent.trim() || !element || !visible(element) || element.closest('script,style')) continue;
      const bounds = element.getBoundingClientRect();
      if (bounds.width < 2 || bounds.height < 2 || bounds.bottom < 0) continue;
      const style = getComputedStyle(element);
      if (style.opacity === '0') continue;
      const ancestors = [];
      for (let ancestor = element; ancestor; ancestor = ancestor.parentElement) ancestors.unshift(ancestor);
      let backgrounds = [[255, 255, 255]];
      for (const ancestor of ancestors) {
        const decoration = getComputedStyle(ancestor);
        backgrounds = backgrounds.map(background => composite(rgb(decoration.backgroundColor), background));
        const stops = decoration.backgroundImage.match(/rgba?\([^)]+\)|color\(srgb[^)]+\)/g);
        if (stops) backgrounds = backgrounds.flatMap(background => stops.map(stop => composite(rgb(stop), background))).slice(0, 32);
      }
      const ratio = Math.min(...backgrounds.map(background => {
        const foreground = luminance(composite(rgb(style.color), background));
        const backdrop = luminance(background);
        return (Math.max(foreground, backdrop) + .05) / (Math.min(foreground, backdrop) + .05);
      }));
      const size = parseFloat(style.fontSize);
      const large = size >= 24 || (size >= 18.66 && parseInt(style.fontWeight, 10) >= 700);
      checkedText++;
      if (ratio < (large ? 3 : 4.5)) problems.push(`contrast (${element.tagName}, ${ratio.toFixed(2)})`);
    }
    return { problems: [...new Set(problems)], checkedText, checkedMath };
  });
  assert(result.checkedText > 0, `${label} text contrast was evaluated`);
  if (label.endsWith('-source')) assert.equal(result.checkedMath, 2, 'Worked equations in both cards are checked');
  if (label.endsWith('-guided-hint') || label.endsWith('-practice')) assert.equal(result.checkedMath, 1, 'Active question equation is checked');
  assert.deepEqual(result.problems, [], label);
  results.push({ label, checkedText: result.checkedText, checkedMath: result.checkedMath });
}

async function screenshot(page, width, label) {
  await scan(page, `${width}-${label}`);
  await page.screenshot({ path: path.join(output, `${width}-${label}.png`), fullPage: true });
}

async function state(page) {
  return payload(await page.request.get(endpoint('state')));
}

function questionView(view, { phase, hinted }) {
  assert.equal(view.stage, 'question');
  assert.equal(view.question.phase, phase);
  assert.equal(view.question.hint_used, hinted);
  assert.deepEqual(view.question.choices.map(choice => Object.keys(choice).sort()), [['id', 'label'], ['id', 'label'], ['id', 'label']]);
  assert.deepEqual(view.question.choices.map(choice => choice.id), ['a', 'b', 'c']);
  assert.equal(view.feedback, null);
  assert.equal(view.summary, null);
  if (!hinted) assert.deepEqual(view.question.hints, []);
}

async function accessibleChoices(page, choices) {
  for (const choice of choices) {
    const name = choice.label.replace('/', ' على ');
    const radio = page.getByRole('radio', { name, exact: true });
    assert.equal(await radio.getAttribute('value'), choice.id, 'Fraction radio has a meaningful accessible name');
  }
}

async function tabTo(page, selector) {
  const target = page.locator(selector);
  await target.waitFor();
  for (let tab = 0; tab < 16; tab++) {
    if (await target.evaluate(element => element === document.activeElement)) return;
    await page.keyboard.press('Tab');
  }
  throw new Error(`Keyboard did not reach ${selector}`);
}

async function activate(page, selector, keyboard) {
  if (!keyboard) return page.locator(selector).click();
  await tabTo(page, selector);
  const outline = await page.locator(selector).evaluate(element => getComputedStyle(element).outlineStyle);
  assert.notEqual(outline, 'none', 'Focused action has a visible outline');
  await page.keyboard.press('Enter');
}

async function answer(page, choice, keyboard) {
  if (!keyboard) return page.locator(`input[value="${choice}"]`).check();
  await tabTo(page, 'input[type=radio][value=a]');
  await page.keyboard.press('Space');
  for (let index = 0; index < ['a', 'b', 'c'].indexOf(choice); index++) await page.keyboard.press('ArrowDown');
  assert(await page.locator(`input[value="${choice}"]`).isChecked(), 'Native keyboard radio selection');
}

async function pickLesson(page, lessonId, keyboard) {
  // AUTH-056 picker shim: the first stage is now the lesson picker.
  await stage(page, 'picker');
  const button = `button[data-alpha-lesson="${lessonId}"]:not(:disabled)`;
  await page.locator(button).waitFor();
  if (keyboard) {
    await tabTo(page, button);
    await page.keyboard.press('Enter');
  } else {
    await page.locator(button).click();
  }
  await page.locator(`main[data-alpha-stage="intro"][data-alpha-lesson-id="${lessonId}"]`).waitFor();
}

async function journey(width, height) {
  const run = await openBrowser(width, height);
  const { page } = run;
  const keyboard = width === 390;
  const practiceCorrect = width !== 360;
  const primary = () => activate(page, '[data-alpha-primary]', keyboard);
  const expectStage = async (expected, phase) => {
    await stage(page, expected, phase);
    if (keyboard && expected !== 'intro') await page.waitForFunction(() => document.activeElement?.id === 'alpha-heading');
  };

  await stage(page, 'picker');
  if (keyboard) {
    await page.locator(`button[data-alpha-lesson="${FRACTIONS}"]:not(:disabled)`).waitFor();
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement?.getAttribute('href')), '#alpha-main');
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement?.id), 'alpha-main');
  }
  await pickLesson(page, FRACTIONS, keyboard);
  await expectStage('intro');
  await screenshot(page, width, 'intro');
  await primary();
  await expectStage('explanation');
  const initial = await state(page);
  assert.equal(initial.stage, 'explanation');
  assert.equal(initial.source_available, true);
  const sourceRead = page.waitForResponse(response => response.url() === endpoint('source') && response.request().method() === 'GET');
  await activate(page, '[data-alpha-source]', keyboard);
  const source = await payload(await sourceRead);
  assert.equal(typeof source.title, 'string');
  assert(source.text.length > 0);
  assert(Number.isSafeInteger(source.version) && source.version > 0);
  assert.equal(source.provenance, 'original-authored');
  assert.equal(await page.locator('[data-alpha-source]').getAttribute('aria-expanded'), 'true');
  assert((await page.locator('#alpha-source-panel').innerText()).includes(source.title));
  await screenshot(page, width, 'source');

  await primary();
  await expectStage('question', 'guided');
  const guided = await state(page);
  assert(guided.revision > initial.revision);
  questionView(guided, { phase: 'guided', hinted: false });
  await accessibleChoices(page, guided.question.choices);
  assert.equal(await page.locator('#alpha-hint-text p').count(), 0);
  await activate(page, '[data-alpha-hint]', keyboard);
  await page.locator('#alpha-hint-text p').waitFor();
  assert.equal(await page.locator('#alpha-hint-text').getAttribute('role'), 'status');
  const helped = await state(page);
  assert(helped.revision > guided.revision);
  questionView(helped, { phase: 'guided', hinted: true });
  await screenshot(page, width, 'guided-hint');
  await answer(page, 'b', keyboard);
  await primary();
  await expectStage('feedback', 'guided');
  assert.equal((await state(page)).feedback.correct, true);
  await screenshot(page, width, 'guided-feedback');

  await primary();
  await expectStage('question', 'practice');
  const practice = await state(page);
  questionView(practice, { phase: 'practice', hinted: false });
  await accessibleChoices(page, practice.question.choices);
  assert.equal(practice.question.hint_allowed, false);
  assert.equal(practice.source_available, false);
  assert.equal(await page.locator('[data-alpha-source], [data-alpha-hint]').count(), 0);
  await denial(await page.request.get(endpoint('source')), [403, 409]);
  await screenshot(page, width, 'practice');
  await answer(page, practiceCorrect ? 'c' : 'a', keyboard);
  await primary();
  await expectStage('feedback', 'practice');
  assert.equal((await state(page)).feedback.correct, practiceCorrect);
  await screenshot(page, width, 'practice-feedback');

  await primary();
  await expectStage('summary');
  const final = await state(page);
  assert.deepEqual(final.summary.first, { correct: true, assisted: true });
  assert.deepEqual(final.summary.practice, { correct: practiceCorrect, assisted: false });
  assert.equal(await page.locator('[data-alpha-first]').getAttribute('data-assisted'), 'true');
  assert.equal(await page.locator('[data-alpha-practice]').getAttribute('data-assisted'), 'false');
  assert.equal(await page.locator('[data-alpha-practice]').getAttribute('data-correct'), String(practiceCorrect));
  await screenshot(page, width, 'summary');
  await assertNoBrowserStorage(page);
  await page.reload();
  await stage(page, 'summary');
  assert.deepEqual(await state(page), final, 'Reload preserves only the active ephemeral session');
  await primary();
  await expectStage('intro');
  await denial(await page.request.get(endpoint('state')), [403, 410]);
  assert.equal(await page.locator('input:checked').count(), 0);
  results.push({ label: `${width}-journey`, practiceCorrect, keyboard });
  await finishBrowser(run);
}

async function transportRecovery() {
  const run = await openBrowser(390, 844);
  const { page } = run;
  const primary = page.locator('[data-alpha-primary]');
  await pickLesson(page, FRACTIONS, false);
  await stage(page, 'intro');
  await primary.click();
  await stage(page, 'explanation');
  const original = await state(page);
  let command;
  const firstFailure = page.waitForEvent('requestfailed', request => request.url() === endpoint('action'));
  await page.route(endpoint('action'), async route => {
    command = route.request().postDataJSON();
    await route.abort('connectionfailed');
  }, { times: 1 });
  await primary.click();
  await firstFailure;
  await page.locator('[data-alpha-error][role=alert]').waitFor();
  await stage(page, 'explanation');
  assert.deepEqual(await state(page), original, 'Failed transport did not apply a client-side transition');

  const retry = page.locator('[data-alpha-retry]');
  const lostAcknowledgment = page.waitForEvent('requestfailed', request => request.url() === endpoint('action'));
  await page.route(endpoint('action'), async route => {
    assert.deepEqual(route.request().postDataJSON(), command, 'Explicit retry preserves the request');
    await payload(await route.fetch());
    await route.abort('connectionfailed');
  }, { times: 1 });
  await retry.click();
  await lostAcknowledgment;
  await page.locator('[data-alpha-error][role=alert]').waitFor();
  const applied = await state(page);
  assert.equal(applied.stage, 'question');
  await stage(page, 'explanation');

  const replay = page.waitForRequest(request => request.url() === endpoint('action') && request.method() === 'POST');
  await retry.click();
  assert.deepEqual((await replay).postDataJSON(), command);
  await stage(page, 'question', 'guided');
  assert.deepEqual(await state(page), applied, 'Retry after lost acknowledgment converges without another transition');
  results.push({ label: 'backend-failure-and-exact-retry' });
  await finishBrowser(run);
}

async function apiBoundary() {
  const owner = await browser.newContext();
  const other = await browser.newContext();
  try {
    const headers = await bootstrap(owner.request);
    const others = await bootstrap(other.request);
    const replaced = await payload(await owner.request.post(endpoint('start'), { headers, data: { lesson_id: FRACTIONS } }));
    const startCookies = await owner.cookies();
    assert(startCookies.some(cookie => cookie.name === 'alpha_session' && cookie.httpOnly && cookie.sameSite === 'Strict' && cookie.expires === -1));
    const oldAction = { revision: replaced.revision, command_id: 'review-replaced-1', action: 'continue' };
    const initial = await payload(await owner.request.post(endpoint('start'), { headers, data: { lesson_id: FRACTIONS } }));
    assert(Number.isSafeInteger(initial.revision) && initial.revision > replaced.revision + 32);
    await denial(await owner.request.post(endpoint('action'), { headers, data: oldAction }), [409]);
    assert.deepEqual(await payload(await owner.request.get(endpoint('state'))), initial, 'Old action did not mutate the replacement session in the same browser');
    const command = { revision: initial.revision, command_id: 'review-fixed-1', action: 'continue' };

    await denial(await owner.request.post(endpoint('action'), { headers: { Origin: base }, data: command }), [403]);
    await denial(await owner.request.post(endpoint('action'), { headers: { ...headers, Origin: 'http://127.0.0.1:5174' }, data: command }), [403]);
    await denial(await owner.request.post(endpoint('action'), { headers: { 'X-CSRFToken': headers['X-CSRFToken'] }, data: command }), [403]);
    await denial(await other.request.post(endpoint('action'), { headers: others, data: command }), [403, 410]);
    await denial(await other.request.get(endpoint('source')), [403, 410]);
    await denial(await owner.request.post(endpoint('action'), { headers, data: { ...command, correct: true } }), [400]);
    await denial(await owner.request.post(endpoint('action'), { headers, data: { ...command, revision: initial.revision + 1 } }), [409]);
    await denial(await owner.request.post(endpoint('action'), { headers, data: { ...command, action: 'answer', choice: 'b' } }), [400, 409]);
    await denial(await owner.request.post(endpoint('action'), { headers, data: { ...command, command_id: 'x'.repeat(4200) } }), [413]);
    await denial(await owner.request.post(endpoint('action'), {
      headers: { ...headers, 'Content-Type': 'application/json' },
      data: JSON.stringify(command).replace('"continue"', '"answer","action":"continue"'),
    }), [400]);
    assert.deepEqual(await payload(await owner.request.get(endpoint('state'))), initial, 'Denied operations did not change server state');

    const applied = await payload(await owner.request.post(endpoint('action'), { headers, data: command }));
    assert(applied.revision > initial.revision);
    const replay = await owner.request.post(endpoint('action'), { headers, data: command });
    assert.deepEqual(await payload(replay), applied);
    await denial(await owner.request.post(endpoint('action'), { headers, data: { ...command, action: 'hint' } }), [409]);
    assert.deepEqual(await payload(await owner.request.get(endpoint('state'))), applied);

    async function apply(view, suffix, action, choice) {
      const data = { revision: view.revision, command_id: `review-fixed-${suffix}`, action };
      if (choice !== undefined) data.choice = choice;
      return payload(await owner.request.post(endpoint('action'), { headers, data }));
    }
    const first = await apply(applied, 2, 'answer', 'b');
    const staleReplay = await owner.request.post(endpoint('action'), { headers, data: command });
    if (staleReplay.ok()) assert.deepEqual(await payload(staleReplay), first);
    else await denial(staleReplay, [409]);
    assert.deepEqual(await payload(await owner.request.get(endpoint('state'))), first);
    const practice = await apply(first, 3, 'continue');
    const second = await apply(practice, 4, 'answer', 'c');
    const summary = await apply(second, 5, 'continue');
    assert.deepEqual(summary.summary.first, { correct: true, assisted: false });
    assert.deepEqual(summary.summary.practice, { correct: true, assisted: false });

    for (const isolated of ['/index.html', '/src/app/App.tsx', '/api/v1/health/', '/.env', '/admin/', '/assets/../package.json']) {
      assert.equal((await owner.request.get(base + isolated)).status(), 404, isolated);
    }
    const badHost = await owner.request.get(endpoint('bootstrap'), { headers: { Host: 'untrusted.invalid' } });
    assert([400, 403].includes(badHost.status()));
    assert(!(await badHost.text()).includes('untrusted.invalid'), 'Host rejection does not expose input');
    await payload(await owner.request.post(endpoint('reset'), { headers, data: {} }));
    await denial(await owner.request.get(endpoint('state')), [403, 410]);
    results.push({ label: 'http-authority-isolation-and-bounds' });
  } finally {
    await owner.close();
    await other.close();
  }
}

// ---- AUTH-056: picker, melting lesson and lesson switching ----

const AR = {
  reviewAiOnly: 'محتوى تجريبي اتراجع مراجعة آلية بالذكاء الاصطناعي بس، ومحدّش راجعه من المدرّسين ولا من المتحدثين الأصليين للعربي.',
  hint: 'عايز تلميح؟',
  hintAnother: 'عايز تلميح كمان؟',
  // Source after 19:49 (correction cycle): limit > 1 shows hintsAllShown; the 19:44 served build showed hintShown.
  hintsAllShown: 'استخدمت كل التلميحات',
  correct: 'إجابة صحيحة',
  incorrect: 'إجابة محتاجة تعديل',
  assisted: 'بتلميح',
  independent: 'من غير تلميح',
  stale: 'الجلسة اتغيّرت. حدّثها عشان تكمّل من مكانك.',
  meltingInputLabel: 'الكتلة بالجرام (رقم بس)',
  meltingNote: 'ده ملخّص المحاولتين في التجربة. المحاولات دي ما تقيسش الإتقان ولا بتتحفظ بعد انتهاء الجلسة.',
};
// Positive review/approval claims that must never appear while content is AI-reviewed only.
// (The AI-only note itself mentions teachers in a negation, so bare "مدرّس" is not forbidden.)
const APPROVAL_CLAIMS = ['راجعه مدرّس', 'راجعه متحدث', 'معتمد', 'اعتمده', 'اعتماد', 'موافقة المدرّس', 'approved', 'teacher-approved', 'certified'];
const MELTING_FEEDBACK = {
  a: 'التلج والمية نفس المادة',
  b: 'في التغيّر الكيميائي بتتكوّن مادة جديدة',
  correct: 'مظبوط. التلج بقى مية',
  incorrect: 'لما التلج يسيح في وعاء مقفول',
  unparseable: 'ما قدرناش نقرا الرقم ده',
};

async function pageChecks(page, label) {
  const facts = await page.evaluate(() => ({
    lang: document.documentElement.getAttribute('lang'),
    dir: document.documentElement.getAttribute('dir'),
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth,
    text: document.body.innerText,
  }));
  assert.equal(facts.lang, 'ar', `${label} html lang`);
  assert.equal(facts.dir, 'rtl', `${label} html dir`);
  assert(facts.scrollWidth <= facts.innerWidth, `${label} horizontal overflow ${facts.scrollWidth} > ${facts.innerWidth}`);
  for (const claim of APPROVAL_CLAIMS) assert(!facts.text.includes(claim), `${label} shows approval wording "${claim}"`);
}

async function headingFocused(page, label) {
  await page.waitForFunction(() => document.activeElement?.id === 'alpha-heading', null, { timeout: 3_000 })
    .catch(() => { throw new Error(`${label}: focus did not move to #alpha-heading`); });
}

async function enter(page, expected, phase, label) {
  await stage(page, expected, phase);
  await headingFocused(page, label);
  await pageChecks(page, label);
}

async function pickerChecks(page, width) {
  await stage(page, 'picker');
  await page.locator('button[data-alpha-lesson]:not(:disabled)').first().waitFor();
  const { lessons } = await payload(await page.request.get(endpoint('lessons')));
  assert.deepEqual(lessons.map(lesson => lesson.id), [FRACTIONS, MELTING]);
  const items = page.locator('li.alpha-lesson-option');
  assert.equal(await items.count(), 2, 'Both lessons listed');
  for (const [index, lesson] of lessons.entries()) {
    const item = items.nth(index);
    assert.equal((await item.locator('.alpha-subject').innerText()).trim(), lesson.subject, `${lesson.id} subject`);
    assert.equal((await item.locator('h2').innerText()).trim(), lesson.title, `${lesson.id} title`);
    assert((await item.innerText()).includes(lesson.summary), `${lesson.id} summary`);
    assert.deepEqual(lesson.review, { status: lesson.review.status, ai_reviewed: true, educator_reviewed: false, native_speaker_reviewed: false });
    const note = item.locator('[data-alpha-review]');
    assert(await note.isVisible(), `${lesson.id} review note visible`);
    assert.equal((await note.innerText()).trim(), AR.reviewAiOnly, `${lesson.id} review note says AI-reviewed only`);
    assert.equal(await item.locator(`button[data-alpha-lesson="${lesson.id}"]`).count(), 1);
  }
  await pageChecks(page, `${width}-picker`);
  await screenshot(page, width, 'picker');
}

async function radioFor(page, view, choice) {
  const option = view.question.choices.find(entry => entry.id === choice);
  const radio = page.getByRole('radio', { name: option.label, exact: true });
  assert.equal(await radio.getAttribute('value'), choice, 'Melting radio has its label as accessible name');
  return option.label;
}

async function meltingPass(page, width, { keyboard, hints, choice, value, shots }) {
  const primary = () => activate(page, '[data-alpha-primary]', keyboard);
  const tag = `${width}-melting`;
  await page.locator(`main[data-alpha-stage="intro"][data-alpha-lesson-id="${MELTING}"]`).waitFor();
  await headingFocused(page, `${tag}-intro`);
  await pageChecks(page, `${tag}-intro`);
  assert.equal((await page.locator('#alpha-heading').innerText()).trim(), 'التلج لما يسيح');
  assert.equal(await page.locator('.alpha-art').count(), 0, 'Melting has no fractions figure');
  if (shots) await screenshot(page, width, 'melting-intro');

  await primary();
  await enter(page, 'explanation', undefined, `${tag}-explanation`);
  const explanation = await state(page);
  assert.equal(explanation.lesson.id, MELTING);
  assert.equal(explanation.source_available, true);
  assert(explanation.body.includes('انصهار'));
  const sourceRead = page.waitForResponse(response => response.url() === endpoint('source') && response.request().method() === 'GET');
  await activate(page, '[data-alpha-source]', keyboard);
  const source = await payload(await sourceRead);
  assert.equal(source.provenance, 'original-authored');
  const panel = await page.locator('#alpha-source-panel').innerText();
  assert(panel.includes(source.title) && panel.includes('وعاء مقفول'), 'Source card text present');
  if (shots) await screenshot(page, width, 'melting-explanation');

  await primary();
  await enter(page, 'question', 'guided', `${tag}-guided`);
  const guided = await state(page);
  assert.equal(guided.question.answer_kind, 'choice');
  assert.equal(guided.question.input, null);
  assert.equal(guided.question.hint_limit, 2);
  assert.deepEqual(guided.question.hints, []);
  assert.deepEqual(guided.question.choices.map(entry => entry.id), ['a', 'b', 'c']);
  assert.equal(await page.locator('#alpha-hint-text p').count(), 0);
  assert.equal(await page.locator('[data-alpha-hint-progress]').count(), 0);
  assert.equal((await page.locator('[data-alpha-hint]').innerText()).trim(), AR.hint);
  let hinted = guided;
  if (hints) {
    await activate(page, '[data-alpha-hint]', keyboard);
    await page.locator('#alpha-hint-text p').first().waitFor();
    assert.equal(await page.locator('#alpha-hint-text p').count(), 1, 'Exactly one hint after first request');
    assert.equal((await page.locator('[data-alpha-hint-progress]').innerText()).trim(), 'تلميح ١ من ٢');
    assert.equal((await page.locator('[data-alpha-hint]').innerText()).trim(), AR.hintAnother);
    assert.equal(await page.locator('[data-alpha-hint]').getAttribute('aria-disabled'), 'false');
    const one = await state(page);
    assert.equal(one.question.hints.length, 1);
    assert.equal(one.question.hint_allowed, true);
    const firstHint = (await page.locator('#alpha-hint-text p').first().innerText()).trim();
    if (shots) await screenshot(page, width, 'melting-hint-1');

    await activate(page, '[data-alpha-hint]', keyboard);
    await page.locator('#alpha-hint-text p').nth(1).waitFor();
    assert.equal(await page.locator('#alpha-hint-text p').count(), 2);
    assert.equal((await page.locator('#alpha-hint-text p').first().innerText()).trim(), firstHint, 'First hint unchanged');
    assert.equal((await page.locator('[data-alpha-hint-progress]').innerText()).trim(), 'تلميح ٢ من ٢');
    assert.equal((await page.locator('[data-alpha-hint]').innerText()).trim(), AR.hintsAllShown, 'Hint button states all hints were used');
    assert.equal(await page.locator('[data-alpha-hint]').getAttribute('aria-disabled'), 'true', 'Hint button disabled after second');
    hinted = await state(page);
    assert.equal(hinted.question.hints.length, 2);
    assert.equal(hinted.question.hint_allowed, false);
    assert.equal(hinted.question.hint_used, true);
    await pageChecks(page, `${tag}-hint-2`);
    if (shots) await screenshot(page, width, 'melting-hint-2');
  }
  const chosenLabel = await radioFor(page, hinted, choice);
  await answer(page, choice, keyboard);
  await primary();
  await enter(page, 'feedback', 'guided', `${tag}-choice-feedback`);
  const choiceFeedback = (await state(page)).feedback;
  assert.equal(choiceFeedback.answer_kind, 'choice');
  assert.equal(choiceFeedback.correct, choice === 'a');
  assert.equal(choiceFeedback.chosen_label, chosenLabel);
  assert((await page.locator('[data-alpha-feedback]').innerText()).startsWith(MELTING_FEEDBACK[choice]));
  assert.equal((await page.locator('#alpha-outcome').innerText()).trim(), choice === 'a' ? AR.correct : AR.incorrect);
  if (shots || choice === 'b') await screenshot(page, width, `melting-choice-${choice}`);

  await primary();
  await enter(page, 'question', 'practice', `${tag}-numeric`);
  const numeric = await state(page);
  assert.equal(numeric.question.answer_kind, 'numeric');
  assert.equal(numeric.question.choices, null);
  assert.deepEqual(numeric.question.input, { label: AR.meltingInputLabel, max_length: 16 });
  assert.equal(numeric.question.hint_allowed, false);
  assert.equal(numeric.source_available, false);
  assert.equal(await page.locator('input[type=radio], [data-alpha-hint], [data-alpha-source]').count(), 0);
  const input = page.getByLabel(AR.meltingInputLabel, { exact: true });
  assert.equal(await input.getAttribute('id'), 'alpha-answer-input', 'Numeric input has a label');
  assert.notEqual(await input.getAttribute('data-alpha-answer-input'), null);
  assert.equal(await input.getAttribute('inputmode'), 'decimal');
  assert.equal(await input.getAttribute('dir'), 'ltr');
  assert.equal(await input.getAttribute('maxlength'), '16');
  assert(await page.locator('[data-alpha-primary]').isDisabled(), 'Submit disabled while empty');
  await input.fill('   ');
  assert(await page.locator('[data-alpha-primary]').isDisabled(), 'Submit disabled for whitespace only');
  await input.fill('');
  if (shots) await screenshot(page, width, 'melting-numeric');
  if (keyboard) {
    await tabTo(page, '#alpha-answer-input');
    await page.keyboard.type(value);
  } else {
    await input.fill(value);
  }
  assert.equal(await input.inputValue(), value);
  assert(await page.locator('[data-alpha-primary]').isEnabled(), 'Submit enabled after typing');
  await primary();
  await enter(page, 'feedback', 'practice', `${tag}-numeric-feedback`);
  const numericFeedback = (await state(page)).feedback;
  const kind = value === '٥٠' ? 'correct' : value === '49' ? 'incorrect' : 'unparseable';
  assert.equal(numericFeedback.answer_kind, 'numeric');
  assert.equal(numericFeedback.correct, kind === 'correct');
  assert.equal(numericFeedback.chosen_label, value.trim());
  const shown = page.locator('.alpha-chosen bdi[dir=ltr]');
  assert.equal((await shown.innerText()).trim(), value.trim(), 'Feedback shows the submitted value');
  assert((await page.locator('[data-alpha-feedback]').innerText()).startsWith(MELTING_FEEDBACK[kind]), `${kind} feedback text`);
  assert.equal((await page.locator('#alpha-outcome').innerText()).trim(), kind === 'correct' ? AR.correct : AR.incorrect);
  await screenshot(page, width, `melting-numeric-${kind}`);

  await primary();
  await enter(page, 'summary', undefined, `${tag}-summary`);
  const final = await state(page);
  assert.deepEqual(final.summary.first, { correct: choice === 'a', assisted: hints });
  assert.deepEqual(final.summary.practice, { correct: kind === 'correct', assisted: false });
  assert.equal(final.summary.note, AR.meltingNote);
  assert.equal((await page.locator('.alpha-note').innerText()).trim(), AR.meltingNote, 'No-mastery note shown');
  const first = page.locator('[data-alpha-first]');
  const practice = page.locator('[data-alpha-practice]');
  assert.equal(await first.getAttribute('data-assisted'), String(hints));
  assert.equal(await practice.getAttribute('data-assisted'), 'false');
  assert((await first.innerText()).includes(hints ? AR.assisted : AR.independent), 'Item 1 labelled assisted/independent');
  assert((await practice.innerText()).includes(AR.independent), 'Item 2 labelled independent');
  await screenshot(page, width, hints ? 'melting-summary-assisted' : `melting-summary-independent-${kind}`);
  return final;
}

async function meltingJourney(width, height) {
  const run = await openBrowser(width, height);
  const { page } = run;
  const keyboard = width === 390;
  await pickerChecks(page, width);
  // Keyboard selection of a lesson (Tab and Enter) at every width.
  await pickLesson(page, MELTING, true);
  await headingFocused(page, `${width}-picker-to-intro`);
  // Back to the picker from the intro, by keyboard.
  await activate(page, '[data-alpha-picker]', true);
  await enter(page, 'picker', undefined, `${width}-back-to-picker`);
  assert.equal(await page.locator('main').getAttribute('data-alpha-lesson-id'), null);
  await pickLesson(page, MELTING, true);

  // Pass A: two hints, choice b at 360 (wrong) and a elsewhere, numeric ٥٠ (correct).
  const choice = width === 360 ? 'b' : 'a';
  await meltingPass(page, width, { keyboard, hints: true, choice, value: '٥٠', shots: true });
  await activate(page, '[data-alpha-primary]', keyboard); // ابدأ من جديد -> same lesson intro
  // Pass B: no hints, the other choice, numeric 49 (incorrect); item 1 is independent.
  await meltingPass(page, width, { keyboard, hints: false, choice: choice === 'a' ? 'b' : 'a', value: '49', shots: false });
  // Back to the picker from the summary ends the session.
  await activate(page, '[data-alpha-picker]', keyboard);
  await enter(page, 'picker', undefined, `${width}-summary-to-picker`);
  await denial(await page.request.get(endpoint('state')), [403, 410]);
  await pickLesson(page, MELTING, keyboard);
  // Pass C: no hints, numeric "5 0" (unparseable).
  await meltingPass(page, width, { keyboard, hints: false, choice: 'a', value: '5 0', shots: false });
  await activate(page, '[data-alpha-primary]', keyboard);
  await enter(page, 'intro', undefined, `${width}-melting-restart`);
  results.push({ label: `${width}-melting-journey`, keyboard, firstChoice: choice, numeric: ['٥٠', '49', '5 0'] });
  await finishBrowser(run);
}

async function lessonSwitch() {
  const run = await openBrowser(390, 844);
  const { context, page } = run;
  const oldTab = await context.newPage();
  const oldUnexpected = [];
  const oldErrors = [];
  await instrument(oldTab, oldUnexpected, oldErrors);
  try {
    // Start melting and answer item 1.
    await pickLesson(page, MELTING, false);
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'explanation');
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'question', 'guided');
    await page.locator('input[value="a"]').check();
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'feedback', 'guided');
    const meltingFeedback = await state(page);
    assert.equal(meltingFeedback.lesson.id, MELTING);
    const midLessonPickerControls = await page.locator('[data-alpha-picker]').count();

    // An old tab in the same browser resumes the melting session at item-1 feedback.
    await oldTab.goto(base);
    await stage(oldTab, 'feedback', 'guided');
    assert.equal(await oldTab.locator('main').getAttribute('data-alpha-lesson-id'), MELTING);

    // In the active tab: finish, go back to the picker, start fractions.
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'question', 'practice');
    await page.locator('#alpha-answer-input').fill('50');
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'feedback', 'practice');
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'summary');
    await page.locator('[data-alpha-picker]').click();
    await stage(page, 'picker');
    await headingFocused(page, 'switch-picker');
    await pickLesson(page, FRACTIONS, true);
    assert.equal((await page.locator('#alpha-heading').innerText()).trim(), 'جمع الكسور اللي ليها نفس المقام');
    assert.equal(await page.locator('.alpha-art').count(), 1, 'Fractions figure shown');
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'explanation');
    const fresh = await state(page);
    assert.equal(fresh.lesson.id, FRACTIONS, 'Fresh fractions session');
    assert.equal(fresh.stage, 'explanation', 'Fractions at its first stage');
    assert.equal(fresh.source_available, true);
    assert(fresh.revision > meltingFeedback.revision, 'Replacement revision is newer');
    assert.equal(await page.locator('main').getAttribute('data-alpha-lesson-id'), FRACTIONS);

    // The old tab's stale continue is refused and does not touch the fractions session.
    const refused = oldTab.waitForResponse(response => response.url() === endpoint('action'));
    await oldTab.locator('[data-alpha-primary]').click();
    const refusal = await refused;
    await denial(refusal, [409]);
    const alert = oldTab.locator('[data-alpha-error][role=alert]');
    await alert.waitFor();
    assert.equal((await alert.innerText()).trim(), AR.stale);
    assert.deepEqual(await state(page), fresh, 'Stale old-tab action did not mutate the new session');
    // Same pattern over HTTP: an exact old-session command is refused.
    const token = (await payload(await context.request.get(endpoint('bootstrap')))).csrf_token;
    const headers = { Origin: base, 'X-CSRFToken': token };
    await denial(await context.request.post(endpoint('action'), {
      headers, data: { revision: meltingFeedback.revision, command_id: 'switch-stale-1', action: 'continue' },
    }), [409]);
    assert.deepEqual(await state(page), fresh);
    // Refreshing the old tab shows the fractions session.
    await oldTab.locator('[data-alpha-retry]').click();
    await oldTab.locator(`main[data-alpha-stage="explanation"][data-alpha-lesson-id="${FRACTIONS}"]`).waitFor();
    assert.deepEqual(oldUnexpected, [], 'Old tab made no unapproved requests');
    assert.deepEqual(oldErrors, [], 'Old tab had no script exception');

    // Mid-lesson replacement over HTTP: a melting session at item-1 feedback replaced by a fractions start.
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'question', 'guided');
    const midMelting = await payload(await context.request.post(endpoint('start'), { headers, data: { lesson_id: MELTING } }));
    const meltingQuestion = await payload(await context.request.post(endpoint('action'), {
      headers, data: { revision: midMelting.revision, command_id: 'switch-mid-1', action: 'continue' } }));
    const meltingAnswered = await payload(await context.request.post(endpoint('action'), {
      headers, data: { revision: meltingQuestion.revision, command_id: 'switch-mid-2', action: 'answer', choice: 'a' } }));
    assert.equal(meltingAnswered.stage, 'feedback');
    const replacement = await payload(await context.request.post(endpoint('start'), { headers, data: { lesson_id: FRACTIONS } }));
    assert.equal(replacement.lesson.id, FRACTIONS);
    assert.equal(replacement.stage, 'explanation');
    await denial(await context.request.post(endpoint('action'), {
      headers, data: { revision: meltingAnswered.revision, command_id: 'switch-mid-3', action: 'continue' } }), [409]);
    assert.deepEqual(await state(page), replacement, 'Replaced mid-lesson session cannot act');
    results.push({ label: 'lesson-switch-fresh-session-and-stale-tab', midLessonPickerControls });
  } finally {
    await oldTab.close().catch(() => {});
  }
  await finishBrowser(run);
}

let problem;
try {
  await apiBoundary();
  for (const [width, height] of [[360, 900], [390, 844], [768, 1024], [1440, 1080]]) await journey(width, height);
  await transportRecovery();
  for (const [width, height] of [[360, 900], [390, 844], [768, 1024], [1440, 1080]]) await meltingJourney(width, height);
  await lessonSwitch();
} catch (error) {
  problem = error;
} finally {
  fs.writeFileSync(path.join(output, 'report.json'), `${JSON.stringify({
    status: problem ? 'fail' : 'pass',
    results,
    failure: problem?.message,
    scope: 'Authored loopback HTTP and targeted browser accessibility checks.',
  }, null, 2)}\n`);
  for (const context of browser.contexts()) await release(context);
  await browser.close();
}
if (problem) throw problem;
console.log(JSON.stringify({ status: 'pass', checks: results.length, report: path.join(output, 'report.json') }));
