/** Routed browser proof: synthetic fixtures, no listening server or external requests. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { chromium } from 'playwright';
const fixture = JSON.parse(execFileSync('backend/.venv/bin/python', ['tools/browser/account-alpha-fixtures.py'], {encoding:'utf8',timeout:30000,maxBuffer:262144}));
const dist = path.resolve('web/account-alpha-dist');
const output = path.resolve('work/account-alpha-browser');
fs.mkdirSync(output, {recursive:true});
const origin = 'http://127.0.0.1:5175';
const resource = '11111111-1111-4111-8111-111111111111';
const duplicate = '22222222-2222-4222-8222-222222222222';
const progress = '33333333-3333-4333-8333-333333333333';
const results = [];
const contrastReadings = [];
const accessibilityChecks = [];
const browser = await chromium.launch({headless:true, executablePath:process.platform==='darwin'?'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome':undefined, args:['--disable-background-networking','--disable-component-update','--disable-sync','--no-first-run']});
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
async function waitUntil(check) {
  const deadline = Date.now() + 5000;
  while (!check()) { assert(Date.now() < deadline, 'held request did not arrive'); await pause(10); }
}
async function environment(width=390, authenticated=false, holdBootstrap=false) {
  const context = await browser.newContext({viewport:{width,height:1000}, reducedMotion:'reduce', serviceWorkers:'block'});
  const page = await context.newPage();
  page.setDefaultTimeout(7000);
  const state = { authenticated, actor: 'synthetic-a', index:0, saved:false, requests:[], errors:[], actionFailure:null, sourceFailure:null, bootstrapFailure:false, logoutFailure:false, holdStart:false, releaseStart:null, holdAction:false, holdBootstrap, release:null, releaseBootstrap:null };
  page.on('pageerror', error => state.errors.push(error.message));
  await context.route('**/*', async route => {
    const request = route.request(); const url = new URL(request.url());
    assert.equal(url.origin, origin, 'all browser requests stay on routed synthetic origin');
    if (url.pathname.startsWith('/api/alpha-account/')) {
      const endpoint = url.pathname.slice('/api/alpha-account/'.length);
      const body = request.postDataJSON(); state.requests.push({endpoint,body});
      const reply = (value,status=200) => route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)}).catch(()=>{});
      const auth = () => ({authenticated:state.authenticated,csrf_token:(state.authenticated?'b':'a').repeat(64)});
      const lessons = () => (state.actor === 'synthetic-b' ? [] : [resource,duplicate]).map(id => ({...fixture.lesson,resource_id:id,progress_id:state.saved?progress:null,status:state.saved?(state.index===6?'complete':'saved'):'not_started'}));
      if (endpoint==='bootstrap') { if(state.bootstrapFailure)return reply({error:'service_unavailable'},503);const captured=auth(); if(state.holdBootstrap) await new Promise(resolve=>state.releaseBootstrap=resolve); return reply(captured); }
      if (endpoint==='login') { state.actor=body.username;state.authenticated=true; return reply(auth()); }
      if (endpoint==='logout') { if(state.logoutFailure){state.logoutFailure=false;return reply({error:'service_unavailable'},503);}state.authenticated=false;return reply(auth()); }
      if (endpoint==='lessons') return reply({authenticated:true,lessons:lessons()});
      if (endpoint==='start') { if(state.holdStart) await new Promise(resolve=>state.releaseStart=resolve);assert([resource,duplicate].includes(body.resource_id));state.saved=true;return reply({progress_id:progress,view:fixture.views[state.index]}); }
      if (endpoint.endsWith('/source')) { if(state.sourceFailure) return reply({error:state.sourceFailure},state.sourceFailure==='authentication_required'?401:state.sourceFailure==='progress_not_found'?404:410);return reply(fixture.source); }
      if (endpoint.endsWith('/state')) return reply(fixture.views[state.index]);
      if (endpoint.endsWith('/action')) {
        if(state.holdAction) await new Promise(resolve=>state.release=resolve);
        if(state.actionFailure){const error=state.actionFailure;state.actionFailure=null;return reply({error},error==='csrf_denied'?403:['stale_revision','conflicting_command'].includes(error)?409:503);}
        state.index=Math.min(state.index+1,6);return reply(fixture.views[state.index]);
      }
      throw new Error('Unhandled account endpoint '+endpoint);
    }
    let file = path.join(dist, url.pathname==='/'?'index.html':url.pathname);
    assert(file.startsWith(dist+path.sep));
    if(!fs.existsSync(file)) throw new Error('Unrouted static file '+file);
    const mime = file.endsWith('.html')?'text/html':file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':file.endsWith('.svg')?'image/svg+xml':'application/octet-stream';
    return route.fulfill({contentType:mime,body:fs.readFileSync(file)});
  });
  await page.goto(origin);
  return {context,page,state};
}
async function login(e, keyboard = false) {
  await e.page.locator('[data-account-username]').fill('synthetic-a');
  await e.page.locator('[data-account-password]').fill('synthetic-test-only');
  if (keyboard) await e.page.locator('[data-account-password]').press('Enter');
  else await e.page.locator('[data-account-login]').click();
  await e.page.locator('[data-account-resource]').first().waitFor();
  if (keyboard) await e.page.waitForFunction(() => document.activeElement?.tagName === 'H1');
  assert.equal(e.state.requests.find(r=>r.endpoint==='login').body.password,'synthetic-test-only');
  assert.equal(await e.page.locator('[data-account-password]').count(),0);
}
async function open(e) { await e.page.locator(`[data-account-open="${resource}"]`).click(); await e.page.locator('[data-alpha-stage]').waitFor(); }
async function stage(e,value){await e.page.locator(`[data-alpha-stage="${value}"]`).waitFor();}
async function done(e,name) { assert.deepEqual(e.state.errors,[]);results.push(name);await e.context.close(); }
// Inspect only roles/names; AX values and trees never enter evidence or logs.
async function accessibleState(e, mode) {
  const cdp = await e.context.newCDPSession(e.page);
  try {
    const { nodes } = await cdp.send('Accessibility.getFullAXTree');
    const visible = nodes.filter(node => !node.ignored);
    const named = (role, name) => visible.filter(node => node.role?.value === role && node.name?.value === name);
    assert.equal(visible.filter(node => node.role?.value === 'main').length, 1, `${mode}: exactly one main landmark`);
    assert.equal(visible.filter(node => node.role?.value === 'heading'
      && node.properties?.some(property => property.name === 'level' && property.value?.value === 1)).length,
    1, `${mode}: exactly one level-one heading`);
    if (mode === 'sign-in' || mode === 'logout') {
      assert.equal(named('textbox', 'اسم الحساب التجريبي').length, 1, 'username has accessible name');
      assert.equal(named('textbox', 'كلمة المرور').length, 1, 'password has accessible name');
      assert.equal(named('button', 'ادخل').length, 1, 'login has accessible name');
      assert.equal(named('button', 'اخرج من الحساب').length, 0, 'logout absent while signed out');
      for (const name of [fixture.lesson.title, ...fixture.views.map(view => view.title),
        ...fixture.views.flatMap(view => view.question?.hints ?? [])]) {
        assert(!visible.some(node => node.name?.value === name), 'prior learner content absent from signed-out AX tree');
      }
    } else {
      assert.equal(named('button', 'اخرج من الحساب').length, 1, `${mode}: logout has accessible name`);
      assert.equal(named('textbox', 'كلمة المرور').length, 0, `${mode}: password absent after login`);
    }
    accessibilityChecks.push({width: e.page.viewportSize().width, state: mode, checks: ['single-main-and-h1', 'named-account-controls', 'signed-out-content-hidden-when-applicable']});
  } finally {
    await cdp.detach();
  }
}
async function contrast(e, screen) {
  const values = await e.page.locator('.account-card h1, .account-card p, .account-card label, .account-card button').evaluateAll(nodes => {
    const rgb = color => (color.match(/[\d.]+/g) ?? []).map(Number);
    const luminance = channels => channels.slice(0,3).map(v => v/255).map(v => v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[0.2126,0.7152,0.0722][i],0);
    return nodes.filter(n=>n.getBoundingClientRect().height>0).map(n=>{
      const style=getComputedStyle(n);let parent=n;let background=[255,255,255];
      while(parent){ const candidate=rgb(getComputedStyle(parent).backgroundColor);if(candidate.length===3 || candidate[3]===1){background=candidate;break;}parent=parent.parentElement; }
      const foreground=luminance(rgb(style.color)), back=luminance(background);
      const ratio=(Math.max(foreground,back)+0.05)/(Math.min(foreground,back)+0.05);
      const size=parseFloat(style.fontSize);const large=size>=24 || (size>=18.66 && parseInt(style.fontWeight)>=700);
      return {text:n.textContent.trim().slice(0,60),ratio,minimum:large?3:4.5};
    });
  });
  assert(values.length>0);
  assert(values.every(v=>v.ratio>=v.minimum), `${screen} text contrast: ${JSON.stringify(values.filter(v=>v.ratio<v.minimum))}`);
  contrastReadings.push({screen, values});
  return Math.min(...values.map(v=>v.ratio));
}
try {
  for(const width of [360,390,768,1440]) {
    const e=await environment(width);
    await e.page.locator('[data-account-login]').waitFor();
    await accessibleState(e, 'sign-in');
    await e.page.locator('[data-account-username]').focus();
    await e.page.keyboard.press('Tab');
    assert(await e.page.locator('[data-account-password]').evaluate(node=>node===document.activeElement),'Tab reaches password');
    await e.page.keyboard.press('Tab');
    assert(await e.page.locator('[data-account-login]').evaluate(node=>node===document.activeElement),'Tab reaches login button');
    if([360,1440].includes(width)) {
      await e.page.screenshot({path:path.join(output,`login-${width}.png`),fullPage:true});
      await contrast(e,`login ${width}`);
    }
    await login(e, width === 360);
    await accessibleState(e, 'list');
    if([360,1440].includes(width)) {
      await e.page.screenshot({path:path.join(output,`list-${width}.png`),fullPage:true});
      await contrast(e,`list ${width}`);
    }
    assert.equal(await e.page.locator('[data-account-resource]').count(),2,'duplicate lessons retain resource-keyed rows');
    await open(e);await stage(e,'explanation');
    await accessibleState(e, 'lesson');
    assert.equal(await e.page.locator('html').getAttribute('dir'),'rtl');
    assert(await e.page.evaluate(()=>localStorage.length===0 && sessionStorage.length===0),'no browser persistence');
    assert(await e.page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'RTL layout overflows');
    await e.page.locator('[data-alpha-primary]').click();await stage(e,'question');
    await e.page.locator('[data-alpha-hint]').click();await e.page.locator('#alpha-hint-text p').waitFor();
    await e.page.screenshot({path:path.join(output,`hint-${width}.png`),fullPage:true});
    const dimensions=await e.page.locator('button:visible').evaluateAll(nodes=>nodes.map(n=>({text:n.textContent,rect:n.getBoundingClientRect().toJSON()})));
    assert(dimensions.every(n=>n.rect.height>=44 && n.rect.width>=44),'button touch targets >=44px');
    await e.page.keyboard.press('Tab');
    assert(await e.page.evaluate(()=>document.activeElement!==document.body),'keyboard focus reaches controls');
    await e.page.reload();await open(e);await e.page.locator('#alpha-hint-text p').waitFor();
    await e.page.locator('[data-account-logout]').click();await e.page.locator('[data-account-login]').waitFor();
    assert.equal(await e.page.locator('[data-alpha-stage]').count(),0);
    await accessibleState(e, 'logout');
    await login(e);await open(e);await e.page.locator('#alpha-hint-text p').waitFor();
    if (width === 360) {
      await e.page.waitForFunction(() => document.activeElement?.id === 'alpha-heading');
      await e.page.keyboard.press('Tab');
      assert(await e.page.locator('input[type=radio][value=a]').evaluate(node => node === document.activeElement), 'Tab reaches first radio from heading');
      await e.page.keyboard.press('ArrowDown');
      assert(await e.page.locator('input[type=radio][value=b]').isChecked(), 'ArrowDown selects second choice');
      await e.page.keyboard.press('Enter');
      await stage(e, 'feedback');
      const command = e.state.requests.filter(request => request.endpoint.endsWith('/action')).at(-1);
      assert.equal(command.body.action, 'answer', 'Enter submits answer form');
      assert.equal(command.body.choice, 'b', 'keyboard-selected answer reaches transport');
    } else {
      await e.page.locator('input[type=radio][value=b]').check();
      await e.page.locator('[data-alpha-primary]').click();
      await stage(e,'feedback');
    }
    await e.page.locator('[data-alpha-primary]').click();await stage(e,'question');
    await e.page.locator('input[type=radio]').first().check();await e.page.locator('[data-alpha-primary]').click();await stage(e,'feedback');
    await e.page.locator('[data-alpha-primary]').click();await stage(e,'summary');
    await e.page.screenshot({path:path.join(output,`summary-${width}.png`),fullPage:true});
    await e.page.reload();await open(e);await stage(e,'summary');
    await e.page.locator('[data-alpha-primary]').click();await e.page.locator('[data-account-resource]').first().waitFor();
    assert.equal(e.state.index,6,'summary navigation preserves attempt');
    await done(e,`width${width}: login/duplicate-resource/hint/logout-resume/summary-reload/RTL/overflow/touch/keyboard`);
  }
  {
    const e=await environment(390,false,true);
    await waitUntil(() => e.state.releaseBootstrap);
    const releaseOld=e.state.releaseBootstrap;
    e.state.authenticated=true;e.state.holdBootstrap=false;
    await e.page.reload();await e.page.locator('[data-account-resource]').first().waitFor();
    releaseOld();await pause(150);
    assert.equal(await e.page.locator('[data-account-login]').count(),0);
    assert.equal(await e.page.locator('[data-account-resource]').count(),2);
    await done(e,'stale initial signed-out bootstrap after reload cannot regress authenticated new epoch');
  }
  {
    const e = await environment(390, true);
    await e.page.locator('[data-account-resource]').first().waitFor();
    e.state.holdStart = true;
    await e.page.locator(`[data-account-open="${resource}"]`).click();
    await waitUntil(() => e.state.releaseStart);
    await e.page.locator('[data-account-working]').waitFor();
    assert.equal(await e.page.locator('.alpha-lessons').getAttribute('aria-busy'), 'true');
    assert(await e.page.locator('[data-account-open]').evaluateAll(nodes => nodes.every(node => node.disabled)));
    assert.equal(await e.page.locator('[data-account-logout]').isEnabled(), true);
    for (const width of [360, 1440]) {
      await e.page.setViewportSize({ width, height: 1000 });
      await e.page.evaluate(() => { window.scrollTo(0, 0); return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))); });
      await e.page.screenshot({ path: path.join(output, `loading-${width}.png`), fullPage: true });
    }
    e.state.releaseStart();
    await stage(e, 'explanation');
    assert.equal(await e.page.locator('[data-account-working]').count(), 0);
    await done(e, 'slow lesson selection announces loading and blocks duplicate selection while logout remains available');
  }
  {
    const e=await environment(390,true);await open(e);e.state.holdAction=true;
    await e.page.locator('[data-alpha-primary]').click();
    await waitUntil(() => e.state.release);
    await e.page.locator('[data-account-logout]').click();await e.page.locator('[data-account-login]').waitFor();
    await e.page.locator('[data-account-username]').fill('synthetic-b');
    await e.page.locator('[data-account-password]').fill('synthetic-test-only');
    await e.page.locator('[data-account-login]').click();await e.page.locator('[data-account-empty]').waitFor();
    assert.equal(e.state.actor,'synthetic-b');
    await accessibleState(e, 'empty list');
    const before=e.state.requests.length;e.state.release();await pause(150);
    assert.equal(await e.page.locator('[data-alpha-stage], [data-alpha-retry], [data-account-retry], [data-account-resource]').count(),0);
    assert.equal(await e.page.locator('[data-account-empty]').count(),1);
    assert.equal(e.state.requests.length,before,'stale action must not trigger another request under B');
    await done(e,'delayed A action after B signs in cannot display A content or offer stale retries');
  }
  {
    const e=await environment(390,true);await open(e);e.state.holdAction=true;
    await e.page.locator('[data-alpha-primary]').click();
    await waitUntil(() => e.state.release);
    await e.page.locator('[data-account-logout]').click();await e.page.locator('[data-account-login]').waitFor();
    e.state.release?.();await pause(150);
    assert.equal(await e.page.locator('[data-alpha-stage]').count(),0);
    await login(e);await open(e);await stage(e,'question');
    await done(e,'delayed action after logout cannot resurrect stale view; new epoch reconciles committed state');
  }
  for(const width of [360,1440]) {
    const e=await environment(width,true);await open(e);e.state.logoutFailure=true;
    await e.page.locator('[data-account-logout]').click();await e.page.locator('[data-account-logout-retry]').waitFor();
    assert.equal(await e.page.locator('[data-alpha-stage]').count(),0);
    assert.equal(await e.page.locator('[data-account-login]').count(),0);
    await e.page.screenshot({path:path.join(output,`logout-error-${width}.png`),fullPage:true});
    await contrast(e,`logout error ${width}`);
    await e.page.locator('[data-account-logout-retry]').click();await e.page.locator('[data-account-login]').waitFor();
    assert.equal(e.state.authenticated,false);await done(e,`width${width}: failed logout hides content and blocks login until retry reconciliation`);
  }
  {
    const e = await environment(390, true);
    await open(e);
    e.state.actionFailure = 'csrf_denied';
    e.state.bootstrapFailure = true;
    await e.page.locator('[data-alpha-primary]').click();
    await e.page.locator('[data-account-login]').waitFor();
    assert.equal(await e.page.locator('[data-alpha-stage], [data-alpha-retry]').count(), 0);
    assert(e.state.requests.filter(request => request.endpoint === 'bootstrap').length >= 2);
    await done(e, 'csrf_denied followed by failed bootstrap clears lesson and requires login');
  }
  for(const code of ['authentication_required','expired_session','progress_not_found']) {
    const e=await environment(390,true);await open(e);e.state.sourceFailure=code;
    await e.page.locator('[data-alpha-source]').click();
    if(code==='authentication_required')await e.page.locator('[data-account-login]').waitFor();
    else await e.page.locator('[data-account-resource]').first().waitFor();
    assert.equal(await e.page.locator('[data-alpha-stage]').count(),0);
    assert.equal(await e.page.locator('[data-alpha-source-panel]').count(),0);
    await done(e,`${code} during source retires displayed learner content`);
  }
  for(const code of ['stale_revision','service_unavailable']) {
    const e=await environment(390,true);await open(e);e.state.actionFailure=code;
    await e.page.locator('[data-alpha-primary]').click();await e.page.locator('[data-alpha-retry]').waitFor();
    await e.page.locator('[data-alpha-retry]').click();
    if(code==='stale_revision') {await stage(e,'explanation');assert(e.state.requests.some(r=>r.endpoint.endsWith('/state')));}
    else {await stage(e,'question');const commands=e.state.requests.filter(r=>r.endpoint.endsWith('/action'));assert.equal(commands.length,2);assert.deepEqual(commands[0].body,commands[1].body);}
    await done(e,`${code}: ${code==='stale_revision'?'409 reconciles state':'uncertain action retries exact command/revision'}`);
  }
  fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({fixture:'deterministic service views; routed browser mocks, no backend execution',results,contrastReadings,accessibilityChecks},null,2));
  console.log(JSON.stringify({passed:results.length,results},null,2));
} finally { await browser.close(); }
