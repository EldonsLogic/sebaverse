import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const base = 'http://127.0.0.1:5175';
const output = path.resolve('work/alpha-browser');
const apiPaths = new Set(['bootstrap', 'lessons', 'start', 'action', 'ask', 'state', 'source', 'navigate', 'reset']);
const FRACTIONS = 'fractions-same-denominator';
const MELTING = 'melting-mass';
// Correct options of the melting transfer (item 2) and reason (item 4) questions. The server never sends answer keys,
// so these mirror lessons/melting.py; a content change to either item must update its constant.
const MELTING_TRANSFER_CORRECT = 'c';
const MELTING_REASON_CORRECT = 'b';
const CHOICE_IDS = ['a', 'b', 'c'];
const MELTING_TRANSFER_WRONG = CHOICE_IDS.filter(id => id !== MELTING_TRANSFER_CORRECT);
const MELTING_REASON_WRONG = CHOICE_IDS.filter(id => id !== MELTING_REASON_CORRECT);
const MELTING_TRANSFER_OPTIONS = ['أكتر من ٣٥٠ جرام', 'أقل من ٣٥٠ جرام', '٣٥٠ جرام بالظبط'];
// Expected transfer support when a melting run is restarted through the UI ("ابدأ من جديد" or "ارجع لقائمة الدروس" and
// pick melting again) after an earlier melting run in the same browser context. Those controls call POST /api/alpha/navigate
// and keep the session's answered-items set forward. Only an explicit API reset or expiry clears it (see transferRestart).
const TRANSFER_AFTER_UI_RESET = 'after_explanation';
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
  assert(!(await page.locator('main').innerText()).includes('لوحدك'), 'Fractions intro does not say لوحدك');
  const introState = await state(page);
  assert.equal(introState.stage, 'intro');
  assert.equal(introState.lesson.id, FRACTIONS);
  await page.reload();
  await expectStage('intro');
  assert.equal(await page.locator('main').getAttribute('data-alpha-lesson-id'), FRACTIONS);
  assert.deepEqual(await state(page), introState, 'Reload after picking a lesson keeps intro and server state agrees');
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
  const guidedFeedback = (await state(page)).feedback;
  assert.equal(guidedFeedback.correct, true);
  assert.equal(guidedFeedback.has_next, true);
  assert.equal((await page.locator('[data-alpha-primary]').innerText()).trim(), AR.nextQuestion, 'Fractions item 1 feedback leads to the next question');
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
  const practiceFeedback = (await state(page)).feedback;
  assert.equal(practiceFeedback.correct, practiceCorrect);
  assert.equal(practiceFeedback.has_next, false);
  assert.equal((await page.locator('[data-alpha-primary]').innerText()).trim(), AR.viewSummary, 'Fractions item 2 feedback leads to the summary');
  await screenshot(page, width, 'practice-feedback');

  await primary();
  await expectStage('summary');
  const final = await state(page);
  assert.deepEqual(final.summary.first, { correct: true, assisted: true });
  assert.deepEqual(final.summary.practice, { correct: practiceCorrect, assisted: false });
  assert.deepEqual(Object.keys(final.summary), ['first', 'practice', 'note', 'support'], 'Fractions summary has no reason row');
  assert.equal(await page.locator('[data-alpha-reason]').count(), 0, 'Fractions summary shows no reason row');
  assert.equal(await page.locator('[data-alpha-first]').getAttribute('data-assisted'), 'true');
  assert.equal(await page.locator('[data-alpha-practice]').getAttribute('data-assisted'), 'false');
  assert.equal(await page.locator('[data-alpha-practice]').getAttribute('data-correct'), String(practiceCorrect));
  await summaryChecks(page, final, {
    first: { correct: true, support: 'hint' },
    practice: { correct: practiceCorrect, support: 'after_explanation' },
  }, `${width}-fractions-summary`);
  await screenshot(page, width, 'summary');
  await assertNoBrowserStorage(page);
  await page.reload();
  await stage(page, 'summary');
  assert.deepEqual(await state(page), final, 'Reload preserves only the active ephemeral session');
  await primary();
  await expectStage('intro');
  const restartedState = await state(page);
  assert.equal(restartedState.stage, 'intro');
  assert.equal(restartedState.lesson.id, FRACTIONS);
  await page.reload();
  await expectStage('intro');
  assert.equal(await page.locator('main').getAttribute('data-alpha-lesson-id'), FRACTIONS);
  assert.deepEqual(await state(page), restartedState, 'Reload after ابدأ من جديد keeps intro and server state agrees');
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
    assert.deepEqual(Object.keys(summary.summary), ['first', 'practice', 'note', 'support']);
    assert.deepEqual(summary.summary.support, { first: 'after_explanation', practice: 'after_explanation' });
    assert.deepEqual(Object.keys(summary.summary.support), ['first', 'practice']);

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
  // AUTH-058 support labels (messages.ts copy.support). Compared exactly: 'من غير تلميح' alone is a substring of two.
  support: {
    hint: 'بتلميح',
    tutor_question: 'بسؤال للمساعد، بعد الشرح',
    hint_and_tutor: 'بتلميح وسؤال للمساعد',
    after_explanation: 'من غير تلميح، بعد شرح أو تصحيح لنفس الفكرة',
    fresh_unassisted: 'موقف جديد بعد الشرح، من غير تلميح',
  },
  askNotice: 'ردود معدّة مسبقًا ومرتبطة بمصدر الدرس من غير ذكاء اصطناعي خارجي.',
  askKind: {
    grounded_answer: 'من مصدر الدرس',
    guided_step: 'توجيه للسؤال',
    unsupported_boundary: 'برّه حدود الدرس',
  },
  askCitationLabel: 'المصدر المرجعي',
  rowTitles: { first: 'السؤال الأول', transfer: 'سؤال الموقف الجديد', practice: 'السؤال الجديد', reason: 'سؤال السبب' },
  // AUTH-058 correction cycle 1: the melting practice row is the prediction; fractions keeps 'السؤال الجديد'.
  predictionAttempt: 'سؤال التوقّع',
  offline: 'الاتصال بالخادم المحلي انقطع. شغّله تاني وجرّب نفس الخطوة.',
  pickerBody: 'كل درس فيه شرح، وبعده سؤال تقدر تاخد فيه تلميح، وبعده أسئلة تانية.',
  transferStage: 'سؤال الموقف الجديد',
  stale: 'الجلسة اتغيّرت. حدّثها عشان تكمّل من مكانك.',
  meltingInputLabel: 'الكتلة بالجرام (رقم بس)',
  // AUTH-057: the summary note wording is read from the API state; only the no-mastery phrase is fixed here.
  noMastery: 'ما تقيسش الإتقان',
  nextQuestion: 'جرّب السؤال الجديد',
  viewSummary: 'شوف الملخّص',
  reasonStage: 'سؤال السبب',
  reasonAttempt: 'سؤال السبب',
};
// Positive review/approval claims that must never appear while content is AI-reviewed only.
// (The AI-only note itself mentions teachers in a negation, so bare "مدرّس" is not forbidden.)
const APPROVAL_CLAIMS = ['راجعه مدرّس', 'راجعه متحدث', 'معتمد', 'اعتمده', 'اعتماد', 'موافقة المدرّس', 'approved', 'teacher-approved', 'certified'];
// Item 1 (guided) feedback openings only. Transfer, prediction and reason text may change after content review, so it is read from state.
const MELTING_FEEDBACK = {
  a: 'التلج والمية نفس المادة',
  b: 'في التغيّر الكيميائي بتتكوّن مادة جديدة',
};
const squash = text => text.replace(/\s+/g, ' ').trim();
const SUMMARY_ROWS = ['first', 'transfer', 'practice', 'reason'];

// AUTH-058: every summary row, in state and DOM, against its expected correctness and support category.
async function summaryChecks(page, final, expected, label) {
  const rows = Object.keys(expected);
  assert.deepEqual(Object.keys(final.summary), [...rows, 'note', 'support'], `${label} summary keys and order`);
  assert.deepEqual(Object.keys(final.summary.support), rows, `${label} support keys in row order`);
  const rendered = await page.locator('.alpha-recap > div').evaluateAll((elements, names) =>
    elements.map(element => names.find(name => element.hasAttribute(`data-alpha-${name}`)) ?? null), SUMMARY_ROWS);
  assert.deepEqual(rendered, rows, `${label} rows render in server order`);
  // A summary with a transfer row (melting v3) titles its practice row as the prediction, as TeachingAlpha.tsx does.
  const titles = rows.includes('transfer') ? { ...AR.rowTitles, practice: AR.predictionAttempt } : AR.rowTitles;
  for (const row of rows) {
    const { correct, support } = expected[row];
    assert(Object.hasOwn(AR.support, support), `${label} ${row} expected support is a known category`);
    const assisted = support === 'hint' || support === 'tutor_question' || support === 'hint_and_tutor';
    assert.deepEqual(final.summary[row], { correct, assisted }, `${label} ${row} state row`);
    assert.equal(final.summary.support[row], support, `${label} ${row} state support`);
    const element = page.locator(`[data-alpha-${row}]`);
    assert.equal(await element.count(), 1, `${label} ${row} row shown once`);
    assert.equal(await element.getAttribute('data-assisted'), String(assisted), `${label} ${row} data-assisted`);
    assert.equal(await element.getAttribute('data-correct'), String(correct), `${label} ${row} data-correct`);
    assert.equal(await element.getAttribute('data-support'), support, `${label} ${row} data-support`);
    assert.equal(squash(await element.locator('dt').innerText()), titles[row], `${label} ${row} title`);
    assert.equal(squash(await element.locator('[data-alpha-support]').innerText()), AR.support[support], `${label} ${row} support label`);
  }
  for (const row of SUMMARY_ROWS.filter(name => !rows.includes(name))) {
    assert.equal(await page.locator(`[data-alpha-${row}]`).count(), 0, `${label} shows no ${row} row`);
  }
}

async function apiHintRefused(page, label) {
  const before = await state(page);
  const token = (await payload(await page.request.get(endpoint('bootstrap')))).csrf_token;
  await denial(await page.request.post(endpoint('action'), {
    headers: { Origin: base, 'X-CSRFToken': token },
    data: { revision: before.revision, command_id: `hint-refused-${label}-${before.revision}`, action: 'hint' },
  }), [409]);
  assert.deepEqual(await state(page), before, `${label}: refused hint changed nothing`);
}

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
  assert(squash(await page.locator('main').innerText()).includes(AR.pickerBody), 'Picker copy: explanation, a question with hints, then questions');
  const items = page.locator('li.alpha-lesson-option');
  assert.equal(await items.count(), 2, 'Both lessons listed');
  for (const [index, lesson] of lessons.entries()) {
    const item = items.nth(index);
    assert(!lesson.summary.includes('لوحدك') && !lesson.intro_body.includes('لوحدك'), `${lesson.id} copy does not say لوحدك`);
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

async function meltingPass(page, width, { keyboard, hints, choice, transferChoice, transferSupport, value, reasonChoice, shots }) {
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
  assert.equal(choiceFeedback.has_next, true, 'Item 1 is followed by the transfer item');
  assert.equal((await page.locator('[data-alpha-primary]').innerText()).trim(), AR.nextQuestion, 'Item 1 feedback leads to the next question');
  if (shots || choice === 'b') await screenshot(page, width, `melting-choice-${choice}`);

  // AUTH-058 item 2: transfer question in a new situation; choice, no hints, no explanation card.
  await primary();
  await enter(page, 'question', 'transfer', `${tag}-transfer`);
  const transfer = await state(page);
  assert.equal(transfer.question.phase, 'transfer');
  assert.equal(transfer.question.answer_kind, 'choice');
  assert.equal(transfer.question.input, null);
  assert.equal(transfer.question.hint_allowed, false);
  assert.equal(transfer.question.hint_limit, 0);
  assert.equal(transfer.question.hint_used, false);
  assert.deepEqual(transfer.question.hints, []);
  assert.equal(transfer.source_available, false, 'Explanation card unavailable on the transfer');
  assert.deepEqual(transfer.question.choices.map(entry => entry.id), CHOICE_IDS);
  assert.deepEqual(transfer.question.choices.map(entry => squash(entry.label)), MELTING_TRANSFER_OPTIONS, 'Transfer options in reviewed order');
  assert.equal((await page.locator('.alpha-context span').first().innerText()).trim(), AR.transferStage, 'Transfer stage label');
  assert.equal(squash(await page.locator('legend').innerText()), squash(transfer.question.prompt), 'Transfer prompt matches state');
  assert.equal(await page.locator('[data-alpha-hint], [data-alpha-source], #alpha-source-panel, #alpha-answer-input').count(), 0,
    'No hint, explanation card or text input on the transfer');
  const transferTexts = await page.locator('.alpha-choice span').allInnerTexts();
  assert.deepEqual(transferTexts.map(squash), MELTING_TRANSFER_OPTIONS, 'Transfer options shown in order');
  await denial(await page.request.get(endpoint('source')), [403, 409]);
  await apiHintRefused(page, `${tag}-transfer`);
  if (shots) {
    await page.mouse.move(0, 0); // no :hover border in the unanswered transfer screenshot
    await screenshot(page, width, 'melting-transfer');
  }
  const transferLabel = await radioFor(page, transfer, transferChoice);
  await answer(page, transferChoice, keyboard);
  await primary();
  await enter(page, 'feedback', 'transfer', `${tag}-transfer-feedback`);
  const transferFeedback = (await state(page)).feedback;
  assert.equal(transferFeedback.answer_kind, 'choice');
  assert.equal(transferFeedback.correct, transferChoice === MELTING_TRANSFER_CORRECT);
  assert.equal(transferFeedback.chosen_label, transferLabel);
  assert.equal(transferFeedback.has_next, true, 'Transfer is followed by the prediction item');
  assert.equal(squash(await page.locator('[data-alpha-feedback]').innerText()), squash(transferFeedback.text), 'Transfer feedback text matches state');
  assert.equal((await page.locator('#alpha-outcome').innerText()).trim(), transferChoice === MELTING_TRANSFER_CORRECT ? AR.correct : AR.incorrect);
  assert.equal((await page.locator('[data-alpha-primary]').innerText()).trim(), AR.nextQuestion, 'Transfer feedback leads to the next question');
  if (shots) await screenshot(page, width, `melting-transfer-${transferChoice}`);

  await primary();
  await enter(page, 'question', 'practice', `${tag}-numeric`);
  const numeric = await state(page);
  assert.equal(numeric.question.answer_kind, 'numeric');
  assert.equal(numeric.question.choices, null);
  assert.deepEqual(numeric.question.input, { label: AR.meltingInputLabel, max_length: 16 });
  assert.equal(numeric.question.hint_allowed, false);
  assert.equal(numeric.source_available, false);
  assert.equal(await page.locator('input[type=radio], [data-alpha-hint], [data-alpha-source]').count(), 0);
  assert.equal(numeric.question.hint_limit, 0);
  assert.equal(squash(await page.locator('legend').innerText()), squash(numeric.question.prompt), 'Prediction prompt matches state');
  await apiHintRefused(page, `${tag}-numeric`);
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
  assert.equal(typeof numericFeedback.text, 'string');
  assert(numericFeedback.text.length > 0);
  assert.equal(squash(await page.locator('[data-alpha-feedback]').innerText()), squash(numericFeedback.text), `${kind} feedback text matches state`);
  assert.equal((await page.locator('#alpha-outcome').innerText()).trim(), kind === 'correct' ? AR.correct : AR.incorrect);
  assert.equal(numericFeedback.has_next, true, 'Prediction is followed by the reason item');
  assert.equal((await page.locator('[data-alpha-primary]').innerText()).trim(), AR.nextQuestion, 'Prediction feedback leads to the next question');
  await screenshot(page, width, `melting-numeric-${kind}`);

  // AUTH-057 reason item (item 4 since AUTH-058): reason choice, no hints, no source card.
  await primary();
  await enter(page, 'question', 'reason', `${tag}-reason`);
  const reason = await state(page);
  assert.equal(reason.question.phase, 'reason');
  assert.equal(reason.question.answer_kind, 'choice');
  assert.equal(reason.question.input, null);
  assert.equal(reason.question.hint_allowed, false);
  assert.equal(reason.question.hint_limit, 0);
  assert.equal(reason.question.hint_used, false);
  assert.deepEqual(reason.question.hints, []);
  assert.equal(reason.source_available, false);
  assert.deepEqual(reason.question.choices.map(entry => entry.id), ['a', 'b', 'c']);
  assert.equal((await page.locator('.alpha-context span').first().innerText()).trim(), AR.reasonStage, 'Reason stage label');
  assert.equal(squash(await page.locator('legend').innerText()), squash(reason.question.prompt), 'Reason prompt matches state');
  assert.equal(await page.locator('[data-alpha-hint], [data-alpha-source], #alpha-answer-input').count(), 0, 'No hint, source or text input on the reason item');
  const optionTexts = await page.locator('.alpha-choice span').allInnerTexts();
  assert.deepEqual(optionTexts.map(squash), reason.question.choices.map(entry => squash(entry.label)), 'Reason options match state in order');
  await apiHintRefused(page, `${tag}-reason`);
  if (shots) {
    await page.mouse.move(0, 0); // no :hover border in the unanswered reason screenshot
    await screenshot(page, width, 'melting-reason');
  }
  const reasonLabel = await radioFor(page, reason, reasonChoice);
  await answer(page, reasonChoice, keyboard);
  await primary();
  await enter(page, 'feedback', 'reason', `${tag}-reason-feedback`);
  const reasonFeedback = (await state(page)).feedback;
  assert.equal(reasonFeedback.answer_kind, 'choice');
  assert.equal(reasonFeedback.correct, reasonChoice === MELTING_REASON_CORRECT);
  assert.equal(reasonFeedback.chosen_label, reasonLabel);
  assert.equal(reasonFeedback.has_next, false, 'The reason item is the last item');
  assert.equal(squash(await page.locator('[data-alpha-feedback]').innerText()), squash(reasonFeedback.text), 'Reason feedback text matches state');
  assert.equal((await page.locator('#alpha-outcome').innerText()).trim(), reasonChoice === MELTING_REASON_CORRECT ? AR.correct : AR.incorrect);
  assert.equal((await page.locator('[data-alpha-primary]').innerText()).trim(), AR.viewSummary, 'Reason feedback leads to the summary');
  await screenshot(page, width, `melting-reason-${reasonChoice}`);

  await primary();
  await enter(page, 'summary', undefined, `${tag}-summary`);
  const final = await state(page);
  assert.deepEqual(Object.keys(final.summary), ['first', 'transfer', 'practice', 'reason', 'note', 'support']);
  assert.deepEqual(final.summary.first, { correct: choice === 'a', assisted: hints });
  assert.deepEqual(final.summary.practice, { correct: kind === 'correct', assisted: false });
  assert.deepEqual(final.summary.reason, { correct: reasonChoice === MELTING_REASON_CORRECT, assisted: false });
  assert(final.summary.note.includes(AR.noMastery), 'Summary note makes no mastery claim');
  assert.equal((await page.locator('.alpha-note').innerText()).trim(), final.summary.note, 'No-mastery note shown');
  const first = page.locator('[data-alpha-first]');
  const practice = page.locator('[data-alpha-practice]');
  const reasonRow = page.locator('[data-alpha-reason]');
  assert.equal(await first.getAttribute('data-assisted'), String(hints));
  assert.equal(await first.getAttribute('data-correct'), String(choice === 'a'));
  assert.equal(await practice.getAttribute('data-assisted'), 'false');
  assert.equal(await practice.getAttribute('data-correct'), String(kind === 'correct'));
  assert.equal(await reasonRow.count(), 1, 'Reason row shown');
  assert.equal(await reasonRow.getAttribute('data-assisted'), 'false');
  assert.equal(await reasonRow.getAttribute('data-correct'), String(reasonChoice === MELTING_REASON_CORRECT));
  assert.equal(squash(await first.locator('[data-alpha-support]').innerText()), hints ? AR.support.hint : AR.support.after_explanation,
    'Item 1 labelled hint/after explanation');
  assert.equal(squash(await practice.locator('[data-alpha-support]').innerText()), AR.support.after_explanation, 'Prediction labelled after explanation');
  assert((await reasonRow.innerText()).includes(AR.reasonAttempt), 'Reason row titled');
  assert.equal(squash(await reasonRow.locator('[data-alpha-support]').innerText()), AR.support.after_explanation, 'Reason labelled after explanation');
  await summaryChecks(page, final, {
    first: { correct: choice === 'a', support: hints ? 'hint' : 'after_explanation' },
    transfer: { correct: transferChoice === MELTING_TRANSFER_CORRECT, support: transferSupport },
    practice: { correct: kind === 'correct', support: 'after_explanation' },
    reason: { correct: reasonChoice === MELTING_REASON_CORRECT, support: 'after_explanation' },
  }, `${tag}-summary`);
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
  assert.deepEqual(await state(page), { stage: 'picker', lesson: null }, 'Back to picker updates server state');
  await page.reload();
  await stage(page, 'picker');
  assert.deepEqual(await state(page), { stage: 'picker', lesson: null }, 'Reload after back to picker keeps picker');
  await pickLesson(page, MELTING, true);

  // Pass A (first melting run in this new browser context, so the transfer is fresh): two hints, choice b at 360 (wrong)
  // and a elsewhere; transfer wrong at 360 (phone) and 1440 (wide), right at 390 (phone) and 768 (wide), so a fresh
  // transfer row is asserted right and wrong at a phone and at a wide width; numeric ٥٠ (correct); reason correct.
  const choice = width === 360 ? 'b' : 'a';
  const transferA = width === 360 || width === 1440 ? MELTING_TRANSFER_WRONG[0] : MELTING_TRANSFER_CORRECT;
  const transferB = transferA === MELTING_TRANSFER_CORRECT ? MELTING_TRANSFER_WRONG[0] : MELTING_TRANSFER_CORRECT;
  await meltingPass(page, width, { keyboard, hints: true, choice, transferChoice: transferA, transferSupport: 'fresh_unassisted',
    value: '٥٠', reasonChoice: MELTING_REASON_CORRECT, shots: true });
  await activate(page, '[data-alpha-primary]', keyboard); // ابدأ من جديد -> same lesson intro, session kept
  await stage(page, 'intro');
  const afterRestart = await state(page);
  assert.equal(afterRestart.stage, 'intro');
  assert.equal(afterRestart.lesson.id, MELTING);
  await page.reload();
  await stage(page, 'intro');
  assert.equal(await page.locator('main').getAttribute('data-alpha-lesson-id'), MELTING);
  assert.deepEqual(await state(page), afterRestart, 'Reload after ابدأ من جديد keeps melting intro');
  // Pass B (same context, after pass A): no hints, the other choice, the other transfer outcome, numeric 49 (incorrect),
  // a wrong reason; item 1 and the transfer are after explanation.
  await meltingPass(page, width, { keyboard, hints: false, choice: choice === 'a' ? 'b' : 'a', transferChoice: transferB,
    transferSupport: TRANSFER_AFTER_UI_RESET, value: '49', reasonChoice: MELTING_REASON_WRONG[0], shots: false });
  // Back to the picker from the summary navigates to picker on the server while keeping answered_before.
  await activate(page, '[data-alpha-picker]', keyboard);
  await enter(page, 'picker', undefined, `${width}-summary-to-picker`);
  assert.deepEqual(await state(page), { stage: 'picker', lesson: null }, 'Back to lessons sets server state to picker');
  await page.reload();
  await stage(page, 'picker');
  assert.deepEqual(await state(page), { stage: 'picker', lesson: null }, 'Reload after back to lessons keeps picker');
  await pickLesson(page, MELTING, keyboard);
  // Pass C (same context, after passes A and B; back to lessons and pick melting again): transfer wrong (the other
  // wrong option) and after explanation, numeric "5 0" (unparseable), the other wrong reason.
  await meltingPass(page, width, { keyboard, hints: false, choice: 'a', transferChoice: MELTING_TRANSFER_WRONG[1],
    transferSupport: TRANSFER_AFTER_UI_RESET, value: '5 0', reasonChoice: MELTING_REASON_WRONG[1], shots: false });
  await activate(page, '[data-alpha-primary]', keyboard);
  await enter(page, 'intro', undefined, `${width}-melting-restart`);
  const endIntro = await state(page);
  assert.equal(endIntro.stage, 'intro');
  assert.equal(endIntro.lesson.id, MELTING);
  await page.reload();
  await stage(page, 'intro');
  assert.equal(await page.locator('main').getAttribute('data-alpha-lesson-id'), MELTING);
  assert.deepEqual(await state(page), endIntro, 'Reload after final ابدأ من جديد keeps melting intro');
  results.push({ label: `${width}-melting-journey`, keyboard, firstChoice: choice, transfer: [transferA, transferB, MELTING_TRANSFER_WRONG[1]],
    numeric: ['٥٠', '49', '5 0'], reason: [MELTING_REASON_CORRECT, ...MELTING_REASON_WRONG] });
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
    await stage(page, 'question', 'transfer');
    await page.locator(`input[value="${MELTING_TRANSFER_CORRECT}"]`).check();
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'feedback', 'transfer');
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'question', 'practice');
    await page.locator('#alpha-answer-input').fill('50');
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'feedback', 'practice');
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'question', 'reason');
    await page.locator(`input[value="${MELTING_REASON_CORRECT}"]`).check();
    await page.locator('[data-alpha-primary]').click();
    await stage(page, 'feedback', 'reason');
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

// ---- AUTH-058: restarting the same lesson makes the transfer after_explanation (contract §4 and §6 "Restart") ----

async function walkMeltingFromExplanation(page, transferChoice) {
  const next = () => page.locator('[data-alpha-primary]').click();
  await next();
  await stage(page, 'question', 'guided');
  await page.locator('input[value="a"]').check();
  await next();
  await stage(page, 'feedback', 'guided');
  await next();
  await stage(page, 'question', 'transfer');
  await page.locator(`input[value="${transferChoice}"]`).check();
  await next();
  await stage(page, 'feedback', 'transfer');
  await next();
  await stage(page, 'question', 'practice');
  await page.locator('#alpha-answer-input').fill('50');
  await next();
  await stage(page, 'feedback', 'practice');
  await next();
  await stage(page, 'question', 'reason');
  await page.locator(`input[value="${MELTING_REASON_CORRECT}"]`).check();
  await next();
  await stage(page, 'feedback', 'reason');
  await next();
  await stage(page, 'summary');
  return state(page);
}

async function transferRestart() {
  const run = await openBrowser(390, 844);
  const { context, page } = run;
  const expected = transferSupport => ({
    first: { correct: true, support: 'after_explanation' },
    transfer: { correct: true, support: transferSupport },
    practice: { correct: true, support: 'after_explanation' },
    reason: { correct: true, support: 'after_explanation' },
  });
  // Run 1 in a new browser: the transfer is a fresh application.
  await pickLesson(page, MELTING, false);
  await page.locator('[data-alpha-primary]').click();
  await stage(page, 'explanation');
  const firstRun = await walkMeltingFromExplanation(page, MELTING_TRANSFER_CORRECT);
  await summaryChecks(page, firstRun, expected('fresh_unassisted'), 'restart-run-1');
  // Restart the same lesson over HTTP while the session is live: start() replaces it and carries the answered-items set.
  const token = (await payload(await context.request.get(endpoint('bootstrap')))).csrf_token;
  const restarted = await payload(await context.request.post(endpoint('start'), {
    headers: { Origin: base, 'X-CSRFToken': token }, data: { lesson_id: MELTING } }));
  assert.equal(restarted.lesson.id, MELTING);
  assert.equal(restarted.stage, 'explanation');
  assert(restarted.revision > firstRun.revision, 'Restarted revision is newer');
  await page.reload();
  await page.locator(`main[data-alpha-stage="explanation"][data-alpha-lesson-id="${MELTING}"]`).waitFor();
  const secondRun = await walkMeltingFromExplanation(page, MELTING_TRANSFER_CORRECT);
  await summaryChecks(page, secondRun, expected('after_explanation'), 'restart-run-2');
  await screenshot(page, 390, 'melting-summary-restart');
  results.push({ label: 'melting-restart-transfer-after-explanation', firstRun: 'fresh_unassisted', secondRun: 'after_explanation' });

  // DOCUMENTED RESIDUAL GAP (contract §4): an explicit API reset deletes the session and its answered-items set, so the
  // next start cannot know the transfer was answered before and it is fresh_unassisted again. This asserts the gap as
  // it is; it is not a claim that the third run is a fresh application.
  const resetToken = (await payload(await context.request.get(endpoint('bootstrap')))).csrf_token;
  const resetHeaders = { Origin: base, 'X-CSRFToken': resetToken };
  await payload(await context.request.post(endpoint('reset'), { headers: resetHeaders, data: {} }));
  await denial(await context.request.get(endpoint('state')), [410]);
  const afterReset = await payload(await context.request.post(endpoint('start'), { headers: resetHeaders, data: { lesson_id: MELTING } }));
  assert.equal(afterReset.stage, 'explanation');
  await page.reload();
  await page.locator(`main[data-alpha-stage="explanation"][data-alpha-lesson-id="${MELTING}"]`).waitFor();
  const thirdRun = await walkMeltingFromExplanation(page, MELTING_TRANSFER_CORRECT);
  await summaryChecks(page, thirdRun, expected('fresh_unassisted'), 'residual-gap-api-reset-run-3');
  results.push({ label: 'residual-gap-api-reset-transfer-fresh-again', thirdRun: 'fresh_unassisted' });
  await finishBrowser(run);
}

// ---- AUTH-058 correction cycle 1: the client validator rejects tampered summaries (code review finding 2) ----

async function tamperedSummaries() {
  const run = await openBrowser(390, 844);
  const { page } = run;
  await pickLesson(page, MELTING, false);
  await page.locator('[data-alpha-primary]').click();
  await stage(page, 'explanation');
  const real = await walkMeltingFromExplanation(page, MELTING_TRANSFER_CORRECT);
  const { first, transfer, practice, reason, note, support } = real.summary;
  assert.deepEqual(Object.keys(real.summary), ['first', 'transfer', 'practice', 'reason', 'note', 'support']);
  assert.equal(support.first, 'after_explanation', 'Tamper base: item 1 answered without a hint');
  assert.equal(first.assisted, false);
  // Each case is built from the real server summary; object literals fix the key order that reaches the client.
  const cases = {
    'unknown-support-value': { first, transfer, practice, reason, note, support: { ...support, transfer: 'independent' } },
    'misordered-top-level-keys': { transfer, first, practice, reason, note, support },
    'misordered-support-keys': { first, transfer, practice, reason, note,
      support: { transfer: support.transfer, first: support.first, practice: support.practice, reason: support.reason } },
    'transfer-without-reason': { first, transfer, practice, note,
      support: { first: support.first, transfer: support.transfer, practice: support.practice } },
    'support-missing-a-row': { first, transfer, practice, reason, note,
      support: { first: support.first, transfer: support.transfer, practice: support.practice } },
    'unassisted-row-labelled-hint': { first: { ...first, assisted: false }, transfer, practice, reason, note,
      support: { ...support, first: 'hint' } },
  };
  async function served(summary) {
    await page.route(endpoint('state'), route => route.fulfill({
      status: 200, contentType: 'application/json', headers: { 'Cache-Control': 'no-store' },
      body: JSON.stringify({ ...real, summary }),
    }), { times: 1 });
    const read = page.waitForResponse(response => response.url() === endpoint('state'));
    await page.reload();
    await read;
  }
  // Control: the untampered summary served the same way renders, so a rejection below comes from the validator.
  await served(real.summary);
  await stage(page, 'summary');
  await summaryChecks(page, real, {
    first: { correct: true, support: 'after_explanation' },
    transfer: { correct: true, support: 'fresh_unassisted' },
    practice: { correct: true, support: 'after_explanation' },
    reason: { correct: true, support: 'after_explanation' },
  }, 'tamper-control');
  results.push({ label: 'tamper-control-untampered-summary-renders' });
  for (const [name, summary] of Object.entries(cases)) {
    await served(summary);
    const alert = page.locator('[data-alpha-error][role=alert]');
    await alert.waitFor();
    assert.equal(squash(await alert.innerText()), AR.offline, `${name}: rejected reply shows the error alert`);
    assert.notEqual(await page.locator('main').getAttribute('data-alpha-stage'), 'summary', `${name}: no summary stage`);
    assert.equal(await page.locator('.alpha-recap, .alpha-note').count(), 0, `${name}: no summary shown`);
    assert.equal(await page.locator(SUMMARY_ROWS.map(row => `[data-alpha-${row}]`).join(', ')).count(), 0, `${name}: no summary rows`);
    results.push({ label: `tamper-rejected-${name}` });
  }
  // The real server state is unchanged and renders again.
  await page.reload();
  await stage(page, 'summary');
  assert.deepEqual(await state(page), real, 'Tampered replies changed no server state');
  await finishBrowser(run);
}

// ---- AUTH-057: choice layout (stacked below 768 px, multi-column at 768 px and wider; reason choices stacked at every width) ----
// AUTH-058: transfer choices are stacked at every width too.

async function choiceLayout(page, width, label) {
  await page.mouse.move(0, 0); // keep :hover off the options while styles are compared
  const facts = await page.evaluate(() => {
    const options = Array.from(document.querySelectorAll('.alpha-options .alpha-choice'));
    const boxes = options.map(option => option.getBoundingClientRect());
    const styles = options.map(option => {
      const style = getComputedStyle(option);
      return { checked: option.querySelector('input').checked, borderWidth: style.borderTopWidth, background: style.backgroundColor };
    });
    return {
      scrollWidth: document.documentElement.scrollWidth, innerWidth,
      boxes: boxes.map(box => ({ left: box.left, right: box.right, top: box.top, height: box.height })), styles,
    };
  });
  assert.equal(facts.boxes.length, 3, `${label} has three options`);
  assert(facts.scrollWidth <= facts.innerWidth, `${label} horizontal overflow ${facts.scrollWidth} > ${facts.innerWidth}`);
  for (const [index, box] of facts.boxes.entries()) assert(box.height >= 43.99, `${label} option ${index} height ${box.height} < 44`);
  const stacked = width < 768 || label.endsWith('-reason') || label.endsWith('-transfer');
  if (stacked) {
    for (const [index, box] of facts.boxes.entries()) {
      assert(Math.abs(box.left - facts.boxes[0].left) <= 0.5 && Math.abs(box.right - facts.boxes[0].right) <= 0.5,
        `${label} option ${index} shares the inline position`);
      if (index > 0) assert(box.top > facts.boxes[index - 1].top + facts.boxes[index - 1].height - 0.5, `${label} option ${index} is below the previous one`);
    }
  } else {
    for (const box of facts.boxes) assert(Math.abs(box.top - facts.boxes[0].top) <= 0.5, `${label} options share the first row`);
    assert.equal(new Set(facts.boxes.map(box => Math.round(box.left))).size, 3, `${label} options are in three columns`);
  }
  const checked = facts.styles.filter(style => style.checked);
  const unchecked = facts.styles.filter(style => !style.checked);
  assert.equal(checked.length, 1, `${label} exactly one option checked`);
  for (const other of unchecked) {
    // Not colour alone: the checked border is thicker, and the fill differs as well.
    assert.notEqual(checked[0].borderWidth, other.borderWidth, `${label} checked border width differs`);
    assert.notEqual(checked[0].background, other.background, `${label} checked background differs`);
  }
  results.push({ label: `${width}-${label}-layout`, stacked, heights: facts.boxes.map(box => Math.round(box.height)),
    checkedBorder: checked[0].borderWidth, uncheckedBorder: unchecked[0].borderWidth });
}

async function layoutJourney(width, height) {
  const run = await openBrowser(width, height);
  const { page } = run;
  const shots = width < 768;
  const next = () => page.locator('[data-alpha-primary]').click();

  await pickLesson(page, FRACTIONS, false);
  await next();
  await stage(page, 'explanation');
  await next();
  await stage(page, 'question', 'guided');
  await page.locator('input[value="b"]').check();
  await choiceLayout(page, width, 'fractions-guided');
  if (shots) await screenshot(page, width, 'fractions-choices-checked');
  await next();
  await stage(page, 'feedback', 'guided');
  await next();
  await stage(page, 'question', 'practice');
  await page.locator('input[value="c"]').check();
  await choiceLayout(page, width, 'fractions-practice');
  // AUTH-058: fractions without a hint reaches the summary in the browser; both rows are after_explanation.
  await next();
  await stage(page, 'feedback', 'practice');
  await next();
  await stage(page, 'summary');
  await summaryChecks(page, await state(page), {
    first: { correct: true, support: 'after_explanation' },
    practice: { correct: true, support: 'after_explanation' },
  }, `${width}-fractions-summary-no-hint`);
  if (shots) await screenshot(page, width, 'fractions-summary-no-hint');
  await finishBrowser(run);

  const meltingRun = await openBrowser(width, height);
  const meltingPage = meltingRun.page;
  await meltingLayout(meltingPage, width, shots);
  await finishBrowser(meltingRun);
}

async function meltingLayout(page, width, shots) {
  const next = () => page.locator('[data-alpha-primary]').click();
  await pickLesson(page, MELTING, false);
  await next();
  await stage(page, 'explanation');
  await next();
  await stage(page, 'question', 'guided');
  await page.locator('input[value="a"]').check();
  await choiceLayout(page, width, 'melting-guided');
  if (shots) await screenshot(page, width, 'melting-choices-checked');
  await next();
  await stage(page, 'feedback', 'guided');
  await next();
  await stage(page, 'question', 'transfer');
  await page.locator(`input[value="${MELTING_TRANSFER_CORRECT}"]`).check();
  await choiceLayout(page, width, 'melting-transfer');
  if (shots) await screenshot(page, width, 'melting-transfer-checked');
  await next();
  await stage(page, 'feedback', 'transfer');
  await next();
  await stage(page, 'question', 'practice');
  await page.locator('#alpha-answer-input').fill('50');
  await next();
  await stage(page, 'feedback', 'practice');
  await next();
  await stage(page, 'question', 'reason');
  await page.locator(`input[value="${MELTING_REASON_CORRECT}"]`).check();
  await choiceLayout(page, width, 'melting-reason');
  await screenshot(page, width, 'melting-reason-checked');
}

async function askTutor(page, text) {
  const responsePromise = page.waitForResponse(
    response => response.url() === endpoint('ask') && response.request().method() === 'POST',
  );
  await page.locator('[data-alpha-ask-input]').fill(text);
  await page.locator('[data-alpha-ask-submit]').click();
  const view = await payload(await responsePromise);
  assert(view.tutor_reply !== null, 'Ask response includes tutor_reply');
  return view;
}

async function narrowExhaustedHelpScreenshot() {
  const run = await openBrowser(360, 900);
  const { page } = run;
  await pickLesson(page, FRACTIONS, false);
  await page.locator('[data-alpha-primary]').click();
  await stage(page, 'explanation');
  await page.locator('[data-alpha-primary]').click();
  await stage(page, 'question', 'guided');
  await askTutor(page, 'إيه الإجابة؟');
  await page.locator('[data-alpha-ask][data-alpha-help-mode="exhausted"]').waitFor();
  await screenshot(page, 360, 'help-guided-exhausted');
  await finishBrowser(run);
}

async function tamperedHelpStates() {
  const run = await openBrowser(390, 844);
  const { page } = run;
  await pickLesson(page, FRACTIONS, false);
  await page.locator('[data-alpha-primary]').click();
  await stage(page, 'explanation');
  const real = await state(page);
  const cases = {
    missing: undefined,
    unknownMode: { ...real.help, mode: 'answer' },
    negative: { ...real.help, remaining_hints: -1 },
    fractional: { ...real.help, remaining_hints: 0.5 },
    wrongSuggestions: { ...real.help, suggestions: [42] },
    noExplanationSuggestions: { ...real.help, suggestions: [] },
    oneExplanationSuggestion: { ...real.help, suggestions: real.help.suggestions.slice(0, 1) },
    extraField: { ...real.help, leaked_hint: 'hidden' },
    inconsistentMode: { mode: 'hint', remaining_hints: 1, suggestions: [] },
    unavailableWithHints: { mode: 'unavailable', remaining_hints: 1, suggestions: [] },
    unavailableWithSuggestions: { mode: 'unavailable', remaining_hints: 0, suggestions: ['إيه الإجابة؟'] },
  };
  for (const [name, help] of Object.entries(cases)) {
    await page.route(endpoint('state'), route => route.fulfill({
      status: 200, contentType: 'application/json', headers: { 'Cache-Control': 'no-store' },
      body: JSON.stringify({ ...real, help }),
    }), { times: 1 });
    await page.reload();
    await page.locator('[data-alpha-error][role=alert]').waitFor();
    assert.equal(await page.locator('[data-alpha-ask]').count(), 0, `${name} malformed help fails closed`);
    results.push({ label: `tamper-help-rejected-${name}` });
  }
  // A valid unavailable state (for example a server budget boundary) renders disabled help.
  for (const snapshot of [real]) {
    await page.route(endpoint('state'), route => route.fulfill({
      status: 200, contentType: 'application/json', headers: { 'Cache-Control': 'no-store' },
      body: JSON.stringify({ ...snapshot, help: { mode: 'unavailable', remaining_hints: 0, suggestions: [] } }),
    }), { times: 1 });
    await page.reload();
    await stage(page, 'explanation');
    await page.locator('[data-alpha-ask][data-alpha-help-mode="unavailable"]').waitFor();
    assert.equal(await page.locator('[data-alpha-ask-input]').isDisabled(), true);
    assert.equal(await page.locator('[data-alpha-ask-submit]').isDisabled(), true);
    assert.equal(await page.locator('[data-alpha-error]').count(), 0);
  }
  await page.reload();
  await stage(page, 'explanation');
  assert.deepEqual(await state(page), real);
  await page.locator('[data-alpha-primary]').click();
  await stage(page, 'question', 'guided');
  const guided = await state(page);
  await page.route(endpoint('state'), route => route.fulfill({
    status: 200, contentType: 'application/json', headers: { 'Cache-Control': 'no-store' },
    body: JSON.stringify({ ...guided, help: { mode: 'unavailable', remaining_hints: 0, suggestions: [] } }),
  }), { times: 1 });
  await page.reload();
  await stage(page, 'question', 'guided');
  await page.locator('[data-alpha-ask][data-alpha-help-mode="unavailable"]').waitFor();
  assert.equal(await page.locator('[data-alpha-ask-input]').isDisabled(), true);
  assert.equal(await page.locator('[data-alpha-error]').count(), 0);
  results.push({ label: 'valid-help-unavailable-budget-explanation-and-guided' });
  await finishBrowser(run);
}

async function groundedTutorJourney() {
  for (const [width, height] of [[360, 900], [390, 844], [768, 1024], [1440, 1080]]) {
    const run = await openBrowser(width, height);
    const { page } = run;
    const next = () => page.locator('[data-alpha-primary]').click();

    await stage(page, 'picker');
    assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on picker');
    await pickLesson(page, FRACTIONS, false);
    assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on intro');
    await next();
    await stage(page, 'explanation');

    await page.locator('[data-alpha-ask]').waitFor();
    assert.equal(await page.locator('[data-alpha-ask]').getAttribute('data-alpha-help-mode'), 'explanation');
    const suggestions = page.locator('[data-alpha-ask-suggestion]');
    assert.equal(await suggestions.count(), 2, 'Two server-authored explanation questions');
    const beforeSuggestion = await state(page);
    const suggestedQuery = (await suggestions.first().innerText()).trim();
    await suggestions.first().focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('[data-alpha-ask-input]').inputValue(), suggestedQuery);
    assert.equal(await page.locator('[data-alpha-ask-input]').evaluate(element => element === document.activeElement), true);
    assert.deepEqual(await state(page), beforeSuggestion, 'Suggestion fills and focuses without dispatch');
    const explainView = await askTutor(page, suggestedQuery);
    assert.equal(explainView.tutor_reply.kind, 'grounded_answer');
    assert.equal(explainView.tutor_reply.responder_mode, 'scripted_offline');
    assert(explainView.tutor_reply.citations.length > 0, 'Grounded answer includes citation');
    assert.equal(squash(await page.locator('[data-alpha-ask-kind="grounded_answer"]').innerText()), AR.askKind.grounded_answer);
    assert(await page.locator('[data-alpha-ask-citations] li').count() > 0, 'Citation item rendered');
    assert((await page.locator('[data-alpha-ask-citations]').innerText()).includes(AR.askCitationLabel));
    await scan(page, `${width}-ask-explanation`);
    if (width === 360 || width === 1440) await screenshot(page, width, 'help-explanation-suggestions');

    await next();
    await stage(page, 'question', 'guided');
    await page.locator('[data-alpha-ask]').waitFor();
    assert.equal(await page.locator('[data-alpha-ask]').getAttribute('data-alpha-help-mode'), 'hint');
    assert.equal(await page.locator('[data-alpha-ask]').getAttribute('data-alpha-help-remaining'), '1');
    const offLesson = await askTutor(page, '١/٢ + ١/٣');
    assert.equal(offLesson.help.remaining_hints, 1, 'Unsupported question leaves quota intact');
    assert.equal(offLesson.tutor_reply.kind, 'unsupported_boundary');
    assert.deepEqual(offLesson.tutor_reply.citations, []);
    assert.equal(squash(await page.locator('[data-alpha-ask-kind="unsupported_boundary"]').innerText()), AR.askKind.unsupported_boundary);
    assert.equal(await page.locator('[data-alpha-ask-citations]').count(), 0);

    if (width === 360) {
      // Off-lesson / unsupported_boundary query must NOT mark guided assisted.
      await page.locator('input[value="b"]').check();
      await next();
      await stage(page, 'feedback', 'guided');
      assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on feedback');
      await next();
      await stage(page, 'question', 'practice');
      assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on melting practice');
      await page.locator('input[value="c"]').check();
      await next();
      await stage(page, 'feedback', 'practice');
      await next();
      await stage(page, 'summary');
      assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on summary');
      await summaryChecks(page, await state(page), {
        first: { correct: true, support: 'after_explanation' },
        practice: { correct: true, support: 'after_explanation' },
      }, `${width}-ask-unsupported-unassisted`);
    } else {
      const guidedView = await askTutor(page, 'ليه المقام ما بيتجمعش؟');
      assert.equal(guidedView.tutor_reply.kind, 'guided_step');
      assert.equal(guidedView.tutor_reply.responder_mode, 'scripted_offline');
      assert(!guidedView.tutor_reply.text.includes('3/5') && !guidedView.tutor_reply.text.includes('٣/٥'), 'Guided step does not reveal answer');
      assert.equal(squash(await page.locator('[data-alpha-ask-kind="guided_step"]').innerText()), AR.askKind.guided_step);
      assert.equal(guidedView.help.remaining_hints, 0);
      await page.locator('[data-alpha-ask][data-alpha-help-mode="exhausted"]').waitFor();
      assert.equal(await page.locator('[data-alpha-ask-input]').isDisabled(), true);
      assert.equal(await page.locator('[data-alpha-ask-submit]').isDisabled(), true);
      assert.equal(await page.locator('[data-alpha-ask-suggestion]').count(), 0);
      assert((await page.locator('[data-alpha-ask]').innerText()).trim().length > 0, 'Exhaustion has visible copy');
      await scan(page, `${width}-ask-guided`);
      if (width === 1440) await screenshot(page, width, 'help-guided-exhausted');

      await page.locator('input[value="b"]').check();
      await next();
      await stage(page, 'feedback', 'guided');
      assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on feedback');
      await next();
      await stage(page, 'question', 'practice');
      assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on melting practice');
      await page.locator('input[value="c"]').check();
      await next();
      await stage(page, 'feedback', 'practice');
      await next();
      await stage(page, 'summary');
      assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on summary');
      await summaryChecks(page, await state(page), {
        first: { correct: true, support: 'hint_and_tutor' },
        practice: { correct: true, support: 'after_explanation' },
      }, `${width}-ask-guided-tutor-question`);
    }
    await finishBrowser(run);
  }

  // Verify Q&A is NOT rendered on melting transfer, practice, or reason stages.
  const meltingRun = await openBrowser(390, 844);
  const { page } = meltingRun;
  const next = () => page.locator('[data-alpha-primary]').click();
  await pickLesson(page, MELTING, false);
  await next();
  await stage(page, 'explanation');
  await next();
  await stage(page, 'question', 'guided');
  assert.equal(await page.locator('[data-alpha-ask]').getAttribute('data-alpha-help-remaining'), '2');
  const firstHelp = await askTutor(page, 'إيه الإجابة؟');
  assert.equal(firstHelp.help.remaining_hints, 1);
  await page.locator('[data-alpha-ask][data-alpha-help-remaining="1"]').waitFor();
  await page.locator('[data-alpha-hint]').click();
  await page.locator('[data-alpha-ask][data-alpha-help-mode="exhausted"]').waitFor();
  assert.equal(await page.locator('[data-alpha-ask-input]').isDisabled(), true);
  await scan(page, '390-melting-shared-help-exhausted');
  await page.locator('input[value="a"]').check();
  await next();
  await stage(page, 'feedback', 'guided');
  await next();
  await stage(page, 'question', 'transfer');
  assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on transfer');
  await page.locator(`input[value="${MELTING_TRANSFER_CORRECT}"]`).check();
  await next();
  await stage(page, 'feedback', 'transfer');
  await next();
  await stage(page, 'question', 'practice');
  assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on transfer');
  await page.locator('#alpha-answer-input').fill('50');
  await next();
  await stage(page, 'feedback', 'practice');
  await next();
  await stage(page, 'question', 'reason');
  assert.equal(await page.locator('[data-alpha-ask]').count(), 0, 'No Q&A on reason');
  await finishBrowser(meltingRun);
}

let problem;
try {
  await apiBoundary();
  for (const [width, height] of [[360, 900], [390, 844], [768, 1024], [1440, 1080]]) await journey(width, height);
  await transportRecovery();
  for (const [width, height] of [[360, 900], [390, 844], [768, 1024], [1440, 1080]]) await meltingJourney(width, height);
  await lessonSwitch();
  await transferRestart();
  await tamperedSummaries();
  for (const [width, height] of [[360, 900], [390, 844], [768, 1024], [1440, 1080]]) await layoutJourney(width, height);
  await tamperedHelpStates();
  await groundedTutorJourney();
  await narrowExhaustedHelpScreenshot();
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
