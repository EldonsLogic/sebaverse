import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const base = 'http://127.0.0.1:5175';
const output = path.resolve('work/alpha-browser');
const apiPaths = new Set(['bootstrap', 'start', 'action', 'state', 'source', 'reset']);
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
  page.setDefaultTimeout(7_000);
  const unexpected = [];
  const pageErrors = [];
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
  const response = await page.goto(base);
  assert.equal(response.status(), 200);
  assert.match(response.headers()['cache-control'] ?? '', /\bno-store\b/);
  assert.match(response.headers()['content-security-policy'] ?? '', /\bdefault-src\s+'none'/);
  assert.equal(await page.locator('html').getAttribute('lang'), 'ar');
  assert.equal(await page.locator('html').getAttribute('dir'), 'rtl');
  return { context, page, unexpected, pageErrors };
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
  if (!hinted) assert.equal(view.question.hint, null);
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

  await expectStage('intro');
  await screenshot(page, width, 'intro');
  if (keyboard) {
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement?.getAttribute('href')), '#alpha-main');
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement?.id), 'alpha-main');
  }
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
    const replaced = await payload(await owner.request.post(endpoint('start'), { headers, data: {} }));
    const startCookies = await owner.cookies();
    assert(startCookies.some(cookie => cookie.name === 'alpha_session' && cookie.httpOnly && cookie.sameSite === 'Strict' && cookie.expires === -1));
    const oldAction = { revision: replaced.revision, command_id: 'review-replaced-1', action: 'continue' };
    const initial = await payload(await owner.request.post(endpoint('start'), { headers, data: {} }));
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

let problem;
try {
  await apiBoundary();
  for (const [width, height] of [[360, 900], [390, 844], [768, 1024], [1440, 1080]]) await journey(width, height);
  await transportRecovery();
} catch (error) {
  problem = error;
} finally {
  fs.writeFileSync(path.join(output, 'report.json'), `${JSON.stringify({
    status: problem ? 'fail' : 'pass',
    results,
    failure: problem?.message,
    scope: 'Authored loopback HTTP and targeted browser accessibility checks.',
  }, null, 2)}\n`);
  await browser.close();
}
if (problem) throw problem;
console.log(JSON.stringify({ status: 'pass', checks: results.length, report: path.join(output, 'report.json') }));
