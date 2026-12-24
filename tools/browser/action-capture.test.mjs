import test from 'node:test';
import assert from 'node:assert/strict';
import { runInNewContext } from 'node:vm';
import { armLessonCapture } from './combined-account-journey.mjs';

const origin = 'http://127.0.0.1:5175';
const path = '/api/alpha-account/progress/22222222-2222-4222-8222-222222222222/action';
const post = {method: 'POST'};

function setup(make = () => new Response('{"ok":true}'), target = {endpoint:path, method:'POST'}) {
  const responses = [];
  const original = async (input, init) => {
    const response = make();
    Object.defineProperty(response, 'url', {value: new URL(input.url ?? input, origin).href});
    responses.push(response);
    return response;
  };
  const window = {fetch: original, location: {origin}};
  // Serialize exactly the function, without access to Node module closures.
  const install = runInNewContext('(' + armLessonCapture.toString() + ')',
    {window, URL, Request, setTimeout, clearTimeout, Uint8Array});
  const capture = install(target);
  return {window, capture, responses, original};
}

test('preserves native response identity, bytes and single dispatch', async () => {
  const {window, capture, responses, original} = setup();
  const pending = window.fetch(path, post);
  const bytes = capture.take();
  const returned = await pending;
  assert.equal(returned, responses[0]);
  assert.equal(await returned.text(), '{"ok":true}');
  assert.equal(Buffer.from(await bytes).toString(), '{"ok":true}');
  assert.equal(await capture.take(), null);
  assert.equal(capture.close(), true);
  assert.equal(window.fetch, original);
  assert.equal(responses.length, 1);
});

test('unrelated requests and absent action yield no capture', async () => {
  const {window, capture} = setup();
  for (const [url, opts] of [[path, {}], [path+'?x', post], ['https://elsewhere.invalid'+path, post], [path+'x', post]]) {
    const r = await window.fetch(url, opts);
    assert.equal(await r.text(), '{"ok":true}');
  }
  assert.equal(await capture.take(), null);
  capture.close();
});

test('duplicate during capture invalidates even a pending read', async () => {
  const {window, capture} = setup();
  const first = window.fetch(path, post);
  const read = capture.take();
  const second = window.fetch(path, post);
  await Promise.all([first, second]);
  assert.equal(await read, null);
  capture.close();
});

for (const length of [16384, 16385]) {
  test('bounded multichunk response ' + length, async () => {
    const {window, capture} = setup(() => new Response(new ReadableStream({
      start(c) { c.enqueue(new Uint8Array(8192)); c.enqueue(new Uint8Array(length-8192)); c.close(); },
    })));
    const response = await window.fetch(path, post);
    const bytes = await capture.take();
    if (length === 16384) assert.equal(bytes.length, length);
    else assert.equal(bytes, 'oversize');
    assert.equal((await response.arrayBuffer()).byteLength, length);
    capture.close();
  });
}

test('clone failure leaves application response intact', async () => {
  const {window, capture} = setup(() => {
    const response = new Response('original');
    response.clone = () => { throw Error('private'); };
    return response;
  });
  assert.equal(await (await window.fetch(path, post)).text(), 'original');
  assert.equal(await capture.take(), null);
  assert.equal(capture.close(), true);
});

test('closing cancels capture and restores fetch without consuming the app stream', async () => {
  let stream;
  const {window, capture, original} = setup(() => new Response(new ReadableStream({start(c){stream=c;}})));
  const response = await window.fetch(path, post);
  const pending = capture.take();
  assert.equal(capture.close(), true);
  assert.equal(window.fetch, original);
  stream.enqueue(new Uint8Array([42]));
  stream.close();
  assert.equal(await pending, null);
  assert.deepEqual([...new Uint8Array(await response.arrayBuffer())], [42]);
});

const start = {endpoint: '/api/alpha-account/start', method: 'POST'};
const source = {endpoint: path.replace('/action', '/source'), method: 'GET'};
for (const target of [start, source]) {
  test(target.method + ' captures only the intended lesson response', async () => {
    const {window, capture, original, responses} = setup(undefined, target);
    const {endpoint, method} = target;
    await window.fetch(endpoint, {method: method === 'GET' ? 'POST' : 'GET'});
    await window.fetch(endpoint + '?other=1', {method});
    await window.fetch(endpoint.replace('22222222', '33333333') + (target === start ? '/other' : ''), {method});
    const response = await window.fetch(new Request(origin + endpoint, {method}));
    assert.equal(response, responses[3]);
    assert.equal(responses.length, 4);
    assert.equal(Buffer.from(await capture.take()).toString(), await response.text());
    assert.equal(capture.close(), true);
    assert.equal(window.fetch, original);
  });

  test(target.method + ' rejects duplicates and restores the page', async () => {
    const {window, capture, original} = setup(undefined, target);
    await window.fetch(target.endpoint, target);
    await window.fetch(target.endpoint, target);
    assert.equal(await capture.take(), null);
    assert.equal(capture.close(), false);
    assert.equal(window.fetch, original);
  });

  test(target.method + ' rejects a redirected response', async () => {
    const {window, capture} = setup(() => Object.defineProperty(new Response('unexpected'), 'redirected', {value:true}), target);
    await window.fetch(target.endpoint, target);
    assert.equal(await capture.take(), null);
    capture.close();
  });
}

test('capture cannot arm on credentials, unrelated routes or wrong methods', () => {
  for (const target of [
    {endpoint:'/api/alpha-account/login',method:'POST'},
    {endpoint:path.replace('/action','/state'),method:'GET'},
    {...source,method:'POST'}, {...start,method:'GET'}, {...start,endpoint:start.endpoint+'?x'},
  ]) assert.throws(() => setup(undefined, target), /capture target/);
});
