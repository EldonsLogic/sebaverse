import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
function moduleUrl(file, shared) {
  let source = readFileSync(new URL(file, import.meta.url), 'utf8');
  if (shared) source = source.replaceAll("'../teaching_alpha/api'", JSON.stringify(shared));
  const code = stripTypeScriptTypes(source);
  return 'data:text/javascript;base64,' + Buffer.from(code).toString('base64');
}
const shared = moduleUrl('../../web/src/teaching_alpha/api.ts');
const { makeAccountApi } = await import(moduleUrl('../../web/src/account_alpha/api.ts', shared));
globalThis.window = { location: { origin:'http://127.0.0.1:5175' } };
const api = makeAccountApi();
let requests = [];
let response;
globalThis.fetch = async (path, options) => { requests.push({ path, options }); return response; };
const reply = (value, status=200) => new Response(JSON.stringify(value), {status, headers:{'Content-Type':'application/json'}});
const token = 'a'.repeat(64);
response = reply({authenticated:false,csrf_token:token});
assert.deepEqual(await api.bootstrap(), {authenticated:false,csrf_token:token});
assert.equal(requests[0].options.credentials, 'same-origin');
assert.equal(requests[0].options.cache, 'no-store');
assert.equal(requests[0].options.redirect, 'error');
for (const bad of [{csrf_token:token}, {authenticated:true,csrf_token:token,role:'learner'}, {authenticated:true,csrf_token:'bad'}]) {
  response=reply(bad); await assert.rejects(api.bootstrap(), {code:'transport_failed'});
}
response=reply({authenticated:true,csrf_token:token});
assert.equal((await api.login(token,'fixture','fixture')).authenticated,true);
const sent = requests.at(-1);
assert.equal(sent.path,'/api/alpha-account/login');
assert.equal(sent.options.headers['X-CSRFToken'],token);
assert.deepEqual(JSON.parse(sent.options.body),{username:'fixture',password:'fixture'});
response=reply({authenticated:false,csrf_token:token});
await assert.rejects(api.login(token,'fixture','fixture'), {code:'transport_failed'});
response=reply({authenticated:true,csrf_token:token});
await assert.rejects(api.logout(token), {code:'transport_failed'});
response=reply({error:'rate_limited'},429);
await assert.rejects(api.login(token,'fixture','fixture'), {code:'rate_limited'});
response=reply({error:'private-unrecognized'},503);
await assert.rejects(api.bootstrap(), {code:'transport_failed'});
response=new Response('x'.repeat(16385), {headers:{'Content-Type':'application/json'}});
await assert.rejects(api.bootstrap(), {code:'transport_failed'});
response=new Response(new Uint8Array([0xc3,0x28]), {headers:{'Content-Type':'application/json'}});
await assert.rejects(api.bootstrap(), {code:'transport_failed'});
response=new Response('<html>unavailable</html>', {headers:{'Content-Type':'text/html'}});
await assert.rejects(api.bootstrap(), {code:'transport_failed'});
const streamingAbort = new AbortController();
response=new Response(new ReadableStream({
  pull(controller) { streamingAbort.abort(); controller.enqueue(new TextEncoder().encode('{}')); },
}), {headers:{'Content-Type':'application/json'}});
await assert.rejects(api.bootstrap(streamingAbort.signal), {code:'transport_failed'});
const before = requests.length;
for (const id of ['../source','ABCDEF00-0000-0000-0000-000000000000','x'.repeat(36)]) {
  await assert.rejects(api.state(id), {code:'invalid_request'});
}
assert.equal(requests.length,before);
const resource='00000000-0000-4000-8000-000000000001';
const progress='00000000-0000-4000-8000-000000000002';
const lesson={id:'fixture',title:'عنوان',subject:'علوم',summary:'ملخص',intro_title:'مقدمة',intro_body:'شرح',art:null,
  review:{status:'reviewed',ai_reviewed:true,educator_reviewed:false,native_speaker_reviewed:false},
  resource_id:resource,progress_id:null,status:'not_started'};
response=reply({authenticated:true,lessons:[lesson,{...lesson,resource_id:progress}]});
assert.equal((await api.lessons()).length,2); // Same lesson, distinct authorized resource rows.
for (const bad of [
  [lesson,lesson], [{...lesson,status:'saved'}], [{...lesson,progress_id:progress}],
  [{...lesson,status:'complete',progress_id:progress,role:'learner'}],
]) {
  response=reply({authenticated:true,lessons:bad}); await assert.rejects(api.lessons(), {code:'transport_failed'});
}
const view = {stage:'explanation',revision:64,lesson:{id:'fixture',title:'عنوان',subject:'علوم',art:null},
  lesson_title:'عنوان',title:'شرح',body:'نص',source_available:true,tutor_reply:null,
  question:null,feedback:null,summary:null,help:{mode:'explanation',remaining_hints:0,suggestions:['أ','ب']}};
response=reply({progress_id:progress,view});
assert.deepEqual(await api.start(token,resource), {progress_id:progress,view});
for (const bad of [{progress_id:'not-a-uuid',view}, {progress_id:progress,view:{...view,question:{}}},
  {progress_id:progress,view,role:'learner'}]) {
  response=reply(bad); await assert.rejects(api.start(token,resource), {code:'transport_failed'});
}
response=reply({authenticated:true,lessons:[]});
assert.deepEqual(await api.lessons(),[]);
const abort = new AbortController(); abort.abort();
const count = requests.length;
await assert.rejects(api.bootstrap(abort.signal), {code:'transport_failed'});
assert.equal(requests.length,count);
window.location.origin='https://elsewhere.invalid';
await assert.rejects(api.bootstrap(), {code:'invalid_origin'});
console.log('Account API contract checks passed.');
