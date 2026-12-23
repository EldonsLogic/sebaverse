/** Hermetic launcher/IPC tests only: no actual browser, backend or child process. */
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { PassThrough } from 'node:stream';
import test from 'node:test';
import { main, executablePath, REASONS } from './run-combined-account-journey.mjs';
const progress='22222222-2222-4222-8222-222222222222';
const fixtures={a:{username:'synthetic-a',password:'private-fixture-a',resource_id:'11111111-1111-4111-8111-111111111111'},b:{username:'synthetic-b',password:'private-fixture-b'}};
const checks=['hint-before-checkpoint','same-view-after-checkpoint','summary-after-relogin','owner-denial','authorized-source-and-independent-denial'];
function fake(overrides={}) {
  const input=new PassThrough();const signals=new EventEmitter();const lines=[];const calls=[];
  const browser={async close(){calls.push('close');if(overrides.closeError)throw new Error('private close detail');},
    async newBrowserCDPSession(){return {async send(method){assert.equal(method,'SystemInfo.getProcessInfo');if(overrides.hangCDP)return new Promise(()=>{});return {processInfo:overrides.processes??[{type:'browser',id:42}]};},async detach(){calls.push('detach');}};}};
  const chromium={async launch(options){calls.push('launch');assert.equal(options.executablePath,executablePath);assert.equal(options.headless,true);if(overrides.launchError)throw new Error('private launch detail');return browser;}};
  const output={write(wire){const value=JSON.parse(wire);lines.push(value);if(value.type==='ready'&&!overrides.noReadyAck)input.write(JSON.stringify({type:overrides.wrongReadyAck?'unexpected':'ready_ack'})+'\n');if(value.type==='restart'&&!overrides.noRestartAck)input.write(JSON.stringify({type:'restart_ack',progress_id:overrides.wrongProgress?'33333333-3333-4333-8333-333333333333':progress})+'\n');return true;}};
  const journey=async(actual,owners,checkpoint,{signal})=>{
    calls.push('journey');assert.equal(actual,browser);assert.deepEqual(owners,fixtures);
    assert(lines.some(line=>line.type==='ready'));assert(!signal.aborted);
    if(overrides.journeyError)throw new Error(overrides.journeyMessage??'private credential-like journey detail');
    if(overrides.waitForAbort){await new Promise(resolve=>signal.addEventListener('abort',resolve,{once:true}));throw new Error('aborted');}
    await checkpoint({kind:'restart',progress_id:progress},{signal});
    return {checks:overrides.missingSourceCheck?checks.slice(0,4):overrides.badResult?['invented']:checks,provider_calls:'none'};
  };
  async function run(first=fixtures){
    const pending=main({input,output,signals,chromium,journey,verifyExecutable:async()=>{calls.push('verify');if(overrides.verifyError)throw new Error('private file detail');},timeoutMs:overrides.timeoutMs??1000});
    input.write(typeof first==='string'?first:JSON.stringify(first)+'\n');
    return await pending;
  }
  return {input,signals,lines,calls,run};
}
test('ready registration acknowledgement precedes journey and restart uses matching UUID',async()=>{
  const h=fake();assert.equal(await h.run(),0);
  assert.deepEqual(h.lines,[{type:'ready',browser_pid:42},{type:'restart',progress_id:progress},{type:'result',checks,provider_calls:'none'}]);
  assert(h.calls.indexOf('verify')<h.calls.indexOf('launch'));assert(h.calls.includes('detach'));assert.equal(h.calls.at(-1),'close');
  assert(!JSON.stringify(h.lines).includes('private-fixture'));
});
for(const [name,options] of Object.entries({wrong_ack:{wrongProgress:true},wrong_ready_ack:{wrongReadyAck:true},stalled_cdp:{hangCDP:true,timeoutMs:10},verification_failure:{verifyError:true},no_ready_ack:{noReadyAck:true,timeoutMs:10},no_restart_ack:{noRestartAck:true,timeoutMs:10},bad_pid:{processes:[{type:'browser',id:0}]},duplicate_pid:{processes:[{type:'browser',id:42},{type:'browser',id:43}]},launch_error:{launchError:true},journey_error:{journeyError:true},bad_result:{badResult:true},close_error:{closeError:true}})) {
  test(`fixed refusal/cleanup: ${name}`,{timeout:1500},async()=>{const h=fake(options);assert.equal(await h.run(),1);const expected=options.wrongProgress?'checkpoint_ack':options.wrongReadyAck?'ready_ack':options.hangCDP||options.noReadyAck||options.noRestartAck?'timeout':options.verifyError?'executable':options.processes?'process_info':options.launchError?'launch':options.closeError?'cleanup':'result';assert.deepEqual(h.lines.at(-1),{type:'error',reason:expected,cleanup_failed:!!options.closeError});if(!options.launchError&&!options.verifyError)assert(h.calls.includes('close'));if(options.noReadyAck)assert(!h.calls.includes('journey'));assert(!JSON.stringify(h.lines).includes('private'));});
}
for(const invalid of [{}, {...fixtures,a:{...fixtures.a,password:''}}, 'not json\n', 'x'.repeat(16385)+'\n']) {
  test('invalid stdin refuses before browser launch',async()=>{const h=fake();assert.equal(await h.run(invalid),1);assert(!h.calls.includes('launch'));assert.deepEqual(h.lines,[{type:'error',reason:'input',cleanup_failed:false}]);});
}
for(const event of ['SIGINT','SIGTERM']) {
  test(`${event} aborts journey and closes owned browser`,{timeout:1500},async()=>{const h=fake({waitForAbort:true});const pending=h.run();while(!h.calls.includes('journey'))await new Promise(resolve=>setImmediate(resolve));h.signals.emit(event);assert.equal(await pending,1);assert.deepEqual(h.lines.at(-1),{type:'error',reason:'cancelled',cleanup_failed:false});assert(h.calls.includes('close'));assert.equal(h.signals.listenerCount(event),0);});
}

test('EOF without fixtures refuses before launch and logs no input',async()=>{
  const input=new PassThrough();const lines=[];const signals=new EventEmitter();
  const pending=main({input,output:{write:line=>{lines.push(JSON.parse(line));return true;}},signals,
    chromium:{launch:()=>assert.fail('launch without fixtures')},verifyExecutable:()=>assert.fail('verify without fixtures'),timeoutMs:100});
  input.end();assert.equal(await pending,1);assert.deepEqual(lines,[{type:'error',reason:'input',cleanup_failed:false}]);
});


const details = ['open', 'source', 'hint', 'practice', 'summary'].flatMap(op =>
  ['click', 'missing', 'status', 'type', 'body', 'size', 'json'].map(kind => op + '_' + kind)).concat(
  ['hint_login', 'hint_open', 'hint_source', 'hint_continue', 'hint_dom_wait', 'hint_payload', 'hint_dom', 'practice_dom_wait']);

test('public reason vocabulary is exact, frozen and bounded',()=>{
  assert(Object.isFrozen(REASONS));
  assert.deepEqual(REASONS,['input','executable','launch','process_info','ready_ack','checkpoint_ack','result','cleanup','timeout','cancelled','journey_fixture','journey_hint','journey_checkpoint','journey_summary','journey_owner','journey_cleanup','journey_timeout','journey_cancelled','journey_summary_first_answer','journey_summary_practice_open','journey_summary_source_hidden','journey_summary_source_denial','journey_summary_state_unchanged','journey_summary_practice_answer','journey_summary_render','journey_summary_logout','journey_summary_relogin','journey_summary_response','journey_summary_payload','journey_summary_dom_wait','journey_summary_support','journey_summary_dom_first','journey_summary_dom_practice','journey_summary_relogin_support','journey_summary_relogin_dom_first','journey_summary_relogin_dom_practice',...details.map(d=>'journey_'+d)]);
});
for(const stage of ['fixture','hint','checkpoint','summary','owner','cleanup','timeout','cancelled','summary_first_answer','summary_practice_open','summary_source_hidden','summary_source_denial','summary_state_unchanged','summary_practice_answer','summary_render','summary_logout','summary_relogin','summary_response','summary_payload','summary_dom_wait','summary_support','summary_dom_first','summary_dom_practice','summary_relogin_support','summary_relogin_dom_first','summary_relogin_dom_practice',...details]) {
  test(`allowlisted prepared-journey reason maps exactly: ${stage}`,async()=>{
    const h=fake({journeyError:true,journeyMessage:'combined_account_case:'+stage});
    assert.equal(await h.run(),1);
    assert.deepEqual(h.lines.at(-1),{type:'error',reason:'journey_'+stage,cleanup_failed:false});
  });
}
for(const message of ['combined_account_case:practice_body private-marker','combined_account_case:hint_type\n','combined_account_case:private-marker','combined_account_case:hint private-marker',
  'private-marker combined_account_case:hint','combined_account_case:hint\nprivate-marker','combined_account_case:hint\n']) {
  test('untrusted exception text cannot enter diagnostic reason',async()=>{
    const h=fake({journeyError:true,journeyMessage:message});assert.equal(await h.run(),1);
    assert.deepEqual(h.lines.at(-1),{type:'error',reason:'result',cleanup_failed:false});
    assert(!JSON.stringify(h.lines).includes('private-marker'));
  });
}


test('cleanup failure preserves primary sanitized journey failure independently',async()=>{
  const h=fake({journeyError:true,journeyMessage:'combined_account_case:summary',closeError:true});
  assert.equal(await h.run(),1);
  assert.deepEqual(h.lines.at(-1),{type:'error',reason:'journey_summary',cleanup_failed:true});
  assert(h.calls.includes('close'));
  assert(!JSON.stringify(h.lines).includes('private'));
});


test('original four-check receipt is rejected without the source proof check',async()=>{
  const h=fake({missingSourceCheck:true});
  assert.equal(await h.run(),1);
  assert.deepEqual(h.lines.at(-1),{type:'error',reason:'result',cleanup_failed:false});
  assert(h.calls.includes('close'));
});
