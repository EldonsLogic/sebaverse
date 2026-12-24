/** Protocol-only mocks: these tests prove no real UI, HTTP, database or restart. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { runAccountJourney } from './combined-account-journey.mjs';

const origin='http://127.0.0.1:5175';
const resource='11111111-1111-4111-8111-111111111111';
const progress='22222222-2222-4222-8222-222222222222';
const fixtures={a:{username:'synthetic-a',password:'synthetic-only-a',resource_id:resource},
  b:{username:'synthetic-b',password:'synthetic-only-b'}};
const hint='Count the pieces.';
const lesson={id:'fractions-same-denominator'};
const source={title:'Fixture source',text:'Original synthetic explanation: 1 + 2.',version:1,provenance:'original-authored'};
const views=[
  {stage:'explanation',revision:1,lesson,body:source.text,source_available:true},
  {stage:'question',revision:2,lesson,question:{phase:'guided',hints:[],hint_used:false}},
  {stage:'question',revision:3,lesson,source_available:true,question:{phase:'guided',hints:[hint],hint_used:true}},
  {stage:'feedback',revision:4,lesson},
  {stage:'question',revision:5,lesson,source_available:false,question:{phase:'practice',hints:[],hint_used:false}},
  {stage:'feedback',revision:6,lesson},
  {stage:'summary',revision:7,lesson,summary:{first:{assisted:true,correct:true},practice:{assisted:false,correct:true},support:{first:'hint',practice:'after_explanation'}}},
];
const checks=['hint-before-checkpoint','same-view-after-checkpoint','summary-after-relogin','owner-denial','authorized-source-and-independent-denial'];

function harness(overrides={}) {
  const records={contexts:[],clicks:[],fills:[],checkpoints:[],waits:[],gotos:[],gets:[],captures:[],pageReads:[],directReads:[]};
  let start=0, action=0;
  function response(endpoint,body,status=200,method='POST') {
    const fault=endpoint.endsWith('/action')&&action===overrides.faultAction?overrides.actionFault:null;
    const bytes=()=>{
      if(fault==='body')throw new Error('private injected body detail');
      if(fault==='size'||overrides.oversize)return Buffer.alloc(16385);
      if(fault==='utf8')return Buffer.from([0xff]);
      return Buffer.from(fault==='json'||overrides.malformedSummaryWire&&body?.stage==='summary'?'{invalid':JSON.stringify(body));
    };
    return {url:()=>origin+'/api/alpha-account/'+endpoint,
      status:()=>fault==='status'?503:status,ok:()=>fault!=='status'&&status===200,
      headers:()=>({'content-type':fault==='type'?'text/html':overrides.contentType??'application/json'}),
      body:async()=>{records.directReads.push(endpoint);return bytes();},
      capturedBytes:bytes,
      json:async()=>body,
      request:()=>({method:()=> method,url:()=>origin+'/api/alpha-account/'+endpoint})};
  }
  function makeContext(options) {
    const context={options,closed:false,routeHandler:null,
      async route(pattern,handler){this.routeHandler=handler;},
      async close(){this.closed=true;if(overrides.closeError)throw new Error('private close detail');},
      request:{async get(url){
        records.gets.push({url,actor});
        if(actor===fixtures.a.username&&url.endsWith('/source'))return response(url,
          overrides.independentSourceLeak?{error:'source_denied',text:source.text}:overrides.independentSourceAllowed?source:{error:'source_denied'},
          overrides.independentSourceAllowed?200:403,'GET');
        if(actor===fixtures.a.username&&url.endsWith('/state')) {
          const view=structuredClone(views[4]);if(overrides.independentStateChanged)view.revision++;
          return response(url,view,200,'GET');
        }
        return response(url,overrides.leakedOwnerBody?{error:'progress_not_found',view:views[6]}:{error:'progress_not_found'},overrides.ownerStatus??404,'GET');
      }},
      async newPage(){return page;}};
    const waiters=[];
    let capture=null;
    let loggedOut=false;
    let actor=null,sourceOpen=false,sourceOpens=0,lastSource=source;
    function emit(endpoint,body,method='POST'){
      const result=response(endpoint,body,overrides.summaryStatus&&body?.stage==='summary'?503:200,method);
      for(const reader of ['body','json','text'])result[reader]=async()=>{
        records.pageReads.push({endpoint,reader});
        assert.fail('page response bytes must use the armed capture');
      };
      if(capture&&result.url()===origin+capture.endpoint&&method===capture.method)capture.response=result;
      for(const waiter of [...waiters])if(waiter.predicate(result)){waiter.resolve(result);waiters.splice(waiters.indexOf(waiter),1);}
    }
    const page={
      setDefaultTimeout(value){assert(value<=5000);},
      on(name,handler){assert.equal(name,'pageerror');},
      async goto(url){records.gotos.push(url);if(overrides.externalDuringWork)await context.routeHandler({request:()=>({url:()=> 'https://external.invalid/unwanted',method:()=> 'GET'}),async abort(){},async continue(){assert.fail('external continuation');},async fulfill(){assert.fail('response substitution');}});if(overrides.gotoError)throw new Error('private credential-like detail');},
      async reload(){},
      async evaluateHandle(fn,{endpoint,method}){
        assert.equal(typeof fn,'function');
        assert.equal(capture,null,'previous capture must close before the next one arms');
        if(endpoint.endsWith('/action'))assert([1,3,5].includes(action),'action capture arms before hint, practice and summary');
        const entry={endpoint,method,response:null,closed:false,disposed:false,takes:0};
        records.captures.push(entry);capture=entry;
        return {
          async evaluate(callback){return callback({
            async take(){
              entry.takes++;
              if(!entry.response||records.captures.length===overrides.failedCapture)return null;
              try {const bytes=entry.response.capturedBytes();return bytes.length>16384?'oversize':Array.from(bytes);}
              catch{return null;}
            },
            close(){entry.closed=true;if(capture===entry)capture=null;return true;},
          });},
          async dispose(){entry.disposed=true;},
        };
      },
      async waitForResponse(predicate){records.waits.push(predicate);if(overrides.actionFault==='missing'&&action+1===overrides.faultAction)throw new Error('private injected missing response detail');if(overrides.timeout)throw new Error('synthetic timeout');if(overrides.hangWait)return new Promise(()=>{});return new Promise(resolve=>waiters.push({predicate,resolve}));},
      locator(selector){return {
        async fill(value){records.fills.push({selector,value});if(selector==='[data-account-username]')actor=value;},
        async check(){records.clicks.push(selector);},
        async waitFor(){if(overrides.practiceWaitError&&selector==='[data-alpha-stage="question"]'&&action===4)throw new Error('private practice wait detail');if(overrides.summaryWaitError&&selector==='[data-alpha-stage="summary"]'&&action===6)throw new Error('private summary wait detail');},
        async textContent(){
          if(selector==='#alpha-source-panel h2')return overrides.sourceRenderedTitle?'Wrong rendered title':lastSource.title;
          if(selector==='#alpha-source-panel > p:last-child')return overrides.sourceRenderedText?'Wrong rendered explanation':lastSource.text.replace(/\s*([+−=÷×])\s*/g,'$1');
          if(selector==='#alpha-source-panel .alpha-source__meta bdi')return overrides.sourceRenderedVersion?'٢':'١';
          return overrides.missingResumedHint&&start>=2&&action===2?null:overrides.hintText??hint;
        },
        async innerText(){return overrides.hintText??hint;},
        async count(){
          if(selector==='[data-alpha-source]'&&action===4)return overrides.independentButtonVisible?1:0;
          if(actor===fixtures.b.username) {
            if(selector==='[data-alpha-stage]')return overrides.bStageVisible?1:0;
            if(selector===`[data-account-open="${resource}"]`)return overrides.bResourceVisible?1:0;
          }
          return selector==='[data-alpha-stage]'&&loggedOut?0:1;
        },
        async getAttribute(name){
          if(name==='aria-expanded'&&selector==='[data-alpha-source]')return String(sourceOpen);
          const row=selector==='[data-alpha-first]'?'first':selector==='[data-alpha-practice]'?'practice':null;
          if(!row)return null;
          if(name==='data-correct')return overrides.wrongDomCorrect||(row==='practice'&&(overrides.wrongPracticeDomCorrect||(overrides.wrongReloginPracticeDomCorrect&&start>=3)))?'false':String(views[6].summary[row].correct);
          if(name==='data-assisted') {
            if(row==='first'&&(overrides.wrongDomAssistance||(overrides.wrongReloginAssistance&&start>=3)))return 'false';
            return String(views[6].summary[row].assisted);
          }
          if(name==='data-support')return overrides.wrongDomSupport?'fresh_unassisted':views[6].summary.support[row];
          return null;
        },
        first(){return this;},
        async click(){
          records.clicks.push(selector);
          if(selector.includes('data-account-logout'))loggedOut=true;
          if(selector.includes('data-account-login'))loggedOut=false;
          if(selector==='[data-alpha-source]') {
            sourceOpen=!sourceOpen;
            if(sourceOpen) {
              sourceOpens++;
              const payload=structuredClone(source);
              if(overrides.sourceVersion)payload.version=2;
              if(overrides.sourceProvenance)payload.provenance='unsupported';
              if(overrides.sourceText)payload.text='Wrong explanation';
              if(overrides.sourceTitle)payload.title='';
              if(overrides.sourceAfterRestart&&sourceOpens>1)payload.title='Changed after restart';
              lastSource=payload;
              emit(`progress/${progress}/source`,payload,'GET');
            }
          } else if(selector.includes('data-account-open')) {
            const view=structuredClone(views[start===0?0:start===1?2:6]);
            const id=overrides.invalidProgress?'not-canonical':start===1&&overrides.changedProgress?'33333333-3333-4333-8333-333333333333':progress;
            if(start===1&&overrides.changedView)view.revision++;
            if(start>=2&&overrides.wrongReloginSupport)view.summary.support.first='invalid-support';
            if(start===0&&overrides.wrongLesson)view.lesson.id='melting-mass';
            if(start===0&&overrides.initialSourceUnavailable)view.source_available=false;
            if(start===1&&overrides.resumedSourceUnavailable)view.source_available=false;
            emit('start',{progress_id:id,view});start++;
          } else if(selector.includes('data-alpha-primary')||selector.includes('data-alpha-hint')) {
            action++;if(action===overrides.faultAction&&overrides.actionFault==='click')throw new Error('private injected click detail');const view=structuredClone(views[action]);
            if(action===4&&overrides.practiceSourceAvailable)view.source_available=true;
            if(action===2&&overrides.badHint)view.question.hint_used=false;
            if(action===6&&overrides.badSummary)view.summary.practice.assisted=true;
            if(action===6&&overrides.wrongSummarySupport)view.summary.support.first='invalid-support';
            if(action===6&&overrides.firstIncorrect)view.summary.first.correct=false;
            if(action===6&&overrides.practiceIncorrect)view.summary.practice.correct=false;
            emit(`progress/${progress}/action`,view);
          }
        },
      };},
    };
    records.contexts.push(context);return context;
  }
  const browser={async newContext(options){return makeContext(options);}};
  async function checkpoint(value){records.checkpoints.push(value);if(overrides.checkpointError)throw new Error('private callback detail');}
  async function run(data=structuredClone(fixtures),options) {
    try{return await runAccountJourney(browser,data,checkpoint,options);}
    finally{
      assert(records.contexts.every(context=>context.closed),'all created contexts close');
      assert(records.captures.every(entry=>entry.closed&&entry.disposed),'all armed capture handles close and dispose');
      assert.deepEqual(records.pageReads,[],'page responses never fall back to Playwright body readers');
    }
  }
  return {records,browser,checkpoint,run};
}

async function rejected(h,data) {
  await assert.rejects(h.run(data),error=>{
    assert.match(error.message,/^combined_account_case:[a-z_-]+$/);
    assert(!error.message.includes('synthetic-only'));
    return true;
  });
}

test('protocol mocks complete five checks and restart target without browser/backend execution',async()=>{
  const h=harness();assert.deepEqual(await h.run(),{checks,provider_calls:'none'});
  assert.deepEqual(h.records.checkpoints,[{kind:'restart',progress_id:progress}]);
  const start=['POST','/api/alpha-account/start'];
  const source=['GET',`/api/alpha-account/progress/${progress}/source`];
  const action=['POST',`/api/alpha-account/progress/${progress}/action`];
  assert.deepEqual(h.records.captures.map(({method,endpoint})=>[method,endpoint]),
    [start,source,action,start,source,action,action,start]);
  assert(h.records.captures.every(entry=>entry.closed&&entry.disposed&&entry.takes===1),'capture handles close and dispose after one take');
  assert.equal(h.records.clicks.filter(selector=>selector==='[data-alpha-source]').length,4,'source panel opens and closes before and after restart');
  const state=origin+`/api/alpha-account/progress/${progress}/state`;
  const sourceURL=origin+source[1];
  assert.deepEqual(h.records.gets,[
    {actor:fixtures.a.username,url:sourceURL},{actor:fixtures.a.username,url:state},
    {actor:fixtures.b.username,url:state},{actor:fixtures.b.username,url:sourceURL},
  ]);
  assert.deepEqual(h.records.directReads,[sourceURL,state,state,sourceURL]);
  assert(h.records.contexts.every(context=>context.options.serviceWorkers==='block'));
  assert(h.records.contexts.every(context=>context.options.viewport.width===390));
  assert(h.records.gotos.every(url=>url===origin||url===origin+'/'));
  assert(h.records.contexts.every(context=>typeof context.routeHandler==='function'));
  assert.deepEqual(h.records.clicks.filter(selector=>selector.startsWith('input[type=radio]')),
    ['input[type=radio][value=b]','input[type=radio][value=c]'],'uses unchanged authored fractions choices');
});

for(const [name,overrides] of Object.entries({changed_progress:{changedProgress:true},changed_view:{changedView:true},
  incorrect_hint:{badHint:true},mismatched_hint_text:{hintText:'different text'},incorrect_summary:{badSummary:true},
  practice_source_available:{practiceSourceAvailable:true},wrong_source_version:{sourceVersion:true},initial_source_unavailable:{initialSourceUnavailable:true},resumed_source_unavailable:{resumedSourceUnavailable:true},wrong_source_provenance:{sourceProvenance:true},wrong_source_text:{sourceText:true},wrong_source_title:{sourceTitle:true},wrong_rendered_source_text:{sourceRenderedText:true},wrong_rendered_source_title:{sourceRenderedTitle:true},wrong_rendered_source_version:{sourceRenderedVersion:true},changed_source_after_restart:{sourceAfterRestart:true},independent_source_button_visible:{independentButtonVisible:true},independent_source_allowed:{independentSourceAllowed:true},independent_source_body_leak:{independentSourceLeak:true},independent_state_changed:{independentStateChanged:true},wrong_lesson_id:{wrongLesson:true},first_answer_incorrect:{firstIncorrect:true},practice_answer_incorrect:{practiceIncorrect:true},dom_correctness_mismatch:{wrongDomCorrect:true},dom_assistance_mismatch:{wrongDomAssistance:true},dom_support_mismatch:{wrongDomSupport:true},relogin_assistance_mismatch:{wrongReloginAssistance:true},missing_resumed_hint:{missingResumedHint:true},b_resource_visible:{bResourceVisible:true},b_lesson_visible:{bStageVisible:true},owner_payload_leak:{leakedOwnerBody:true},external_during_work:{externalDuringWork:true},owner_not_denied:{ownerStatus:200},owner_wrong_denial:{ownerStatus:403},invalid_progress:{invalidProgress:true},close_failure:{closeError:true},timeout:{timeout:true},checkpoint_failure:{checkpointError:true},
  navigation_failure:{gotoError:true},wrong_content_type:{contentType:'text/html'},oversized_body:{oversize:true}})) {
  test(`protocol refusal closes contexts: ${name}`,async()=>{await rejected(harness(overrides));});
}

for(const data of [null,{}, {a:fixtures.a}, {...fixtures,a:{...fixtures.a,resource_id:'not-a-uuid'}},
  {...fixtures,a:{...fixtures.a,password:''}}, {...fixtures,b:{...fixtures.b,username:fixtures.a.username}}]) {
  test(`invalid fixture refuses before contexts: ${JSON.stringify(data&&Object.keys(data))}`,async()=>{
    const h=harness();await rejected(h,data);assert.equal(h.records.contexts.length,0);
  });
}

test('external request is aborted and never fulfilled or continued',async()=>{
  const h=harness();await h.run();
  let aborted=0,continued=0,fulfilled=0;
  const route={request:()=>({url:()=> 'https://external.invalid/unwanted',method:()=> 'GET'}),
    async abort(){aborted++;},async continue(){continued++;},async fulfill(){fulfilled++;}};
  await h.records.contexts[0].routeHandler(route);
  assert.equal(aborted,1);assert.equal(continued,0);assert.equal(fulfilled,0);
});

test('unwired library has no launch, provider, database or CLI process entry',()=>{
  const source=readFileSync(new URL('./combined-account-journey.mjs',import.meta.url),'utf8');
  assert(!/from\s+['"](?:playwright|node:child_process|child_process|pg|psycopg)/.test(source));
  assert(!/\b(?:spawn|execFile|launch|launchPersistentContext)\s*\(/.test(source));
  assert(!/process\.(?:argv|stdin)/.test(source));
});


test('routing continues exact account requests and aborts unknown or wrong-method routes',async()=>{
  const h=harness();await h.run();
  for(const [url,method,allowed] of [
    [origin+'/api/alpha-account/bootstrap','GET',true],
    [origin+'/api/alpha-account/start','POST',true],
    [origin+'/api/alpha-account/reset','POST',false],
    [origin+'/api/alpha-account/start','GET',false],
    ['http://localhost:5175/api/alpha-account/bootstrap','GET',false],
  ]) {
    let continued=0,aborted=0;
    await h.records.contexts[0].routeHandler({request:()=>({url:()=>url,method:()=>method}),
      async continue(){continued++;},async abort(){aborted++;},async fulfill(){assert.fail('never substitute API bodies');}});
    assert.equal(continued,allowed?1:0);assert.equal(aborted,allowed?0:1);
  }
});


test('already-cancelled journey creates no browser contexts',async()=>{
  const h=harness();const controller=new AbortController();controller.abort();
  await assert.rejects(h.run(structuredClone(fixtures),{signal:controller.signal}),
    {message:'combined_account_case:cancelled'});
  assert.equal(h.records.contexts.length,0);
});

test('real timer bounds a never-settling response and closes contexts', {timeout:1500}, async()=>{
  const h=harness({hangWait:true});
  await assert.rejects(h.run(structuredClone(fixtures),{timeoutMs:10}),
    {message:'combined_account_case:timeout'});
  assert(h.records.contexts.every(context=>context.closed));
});

test('context arriving after cancellation closes before any page action', {timeout:1500}, async()=>{
  const h=harness();const controller=new AbortController();
  const original=h.browser.newContext;
  let release;
  h.browser.newContext=async options=>{
    const context=await original(options);
    await new Promise(resolve=>release=resolve);
    return context;
  };
  const pending=runAccountJourney(h.browser,structuredClone(fixtures),h.checkpoint,{signal:controller.signal,timeoutMs:1000});
  while(!release)await new Promise(resolve=>setImmediate(resolve));
  controller.abort();
  await assert.rejects(pending,{message:'combined_account_case:cancelled'});
  release();await new Promise(resolve=>setImmediate(resolve));
  assert(h.records.contexts.every(context=>context.closed));
  assert.equal(h.records.gotos.length,0);
  assert.equal(h.records.clicks.length,0);
});

test('abort during checkpoint prevents reload/relogin and closes existing context', {timeout:1500}, async()=>{
  const h=harness();const controller=new AbortController();
  const checkpoint=async()=>{controller.abort();return new Promise(()=>{});};
  await assert.rejects(runAccountJourney(h.browser,structuredClone(fixtures),checkpoint,{signal:controller.signal}),
    {message:'combined_account_case:cancelled'});
  assert(h.records.contexts.every(context=>context.closed));
  assert.equal(h.records.gotos.length,1);
});

test('checkpoint receives live lifetime signal and observes external cancellation', {timeout:1500}, async()=>{
  const h=harness();const controller=new AbortController();
  let forwarded,entered;
  const ready=new Promise(resolve=>entered=resolve);
  const checkpoint=async(message,{signal})=>{
    assert.deepEqual(message,{kind:'restart',progress_id:progress});
    assert(signal instanceof AbortSignal);
    assert.equal(signal.aborted,false);
    forwarded=signal;entered();
    await new Promise(resolve=>signal.addEventListener('abort',resolve,{once:true}));
  };
  const pending=runAccountJourney(h.browser,structuredClone(fixtures),checkpoint,{signal:controller.signal});
  await ready;
  const clicks=h.records.clicks.length;
  controller.abort();
  await assert.rejects(pending,{message:'combined_account_case:cancelled'});
  assert.equal(forwarded.aborted,true);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.records.clicks.length,clicks,'retired checkpoint cannot deliver later actions');
  assert(h.records.contexts.length>0&&h.records.contexts.every(context=>context.closed),'cleanup attempted for all contexts');
});

test('checkpoint lifetime signal aborts on timeout without an external signal', {timeout:1500}, async()=>{
  const h=harness();let forwarded,clicks;
  const checkpoint=async(message,{signal})=>{
    assert.deepEqual(message,{kind:'restart',progress_id:progress});
    assert(signal instanceof AbortSignal);
    assert.equal(signal.aborted,false);
    forwarded=signal;clicks=h.records.clicks.length;
    await new Promise(resolve=>signal.addEventListener('abort',resolve,{once:true}));
  };
  await assert.rejects(runAccountJourney(h.browser,structuredClone(fixtures),checkpoint,{timeoutMs:10}),
    {message:'combined_account_case:timeout'});
  assert(forwarded instanceof AbortSignal,'checkpoint entered before timer');
  assert.equal(forwarded.aborted,true);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.records.clicks.length,clicks,'timed-out checkpoint cannot deliver later actions');
  assert(h.records.contexts.length>0&&h.records.contexts.every(context=>context.closed),'cleanup attempted for all contexts');
});

for (const [stage, options] of Object.entries({
  summary_practice_open: {practiceSourceAvailable:true},
  summary_source_hidden: {independentButtonVisible:true},
  summary_source_denial: {independentSourceAllowed:true},
  summary_state_unchanged: {independentStateChanged:true},
  summary_status: {summaryStatus:true},
  summary_payload: {firstIncorrect:true},
  summary_dom_wait: {summaryWaitError:true},
  summary_support: {wrongSummarySupport:true},
  summary_dom_first: {wrongDomAssistance:true},
  summary_dom_practice: {wrongPracticeDomCorrect:true},
  summary_relogin: {wrongReloginSupport:true},
  summary_relogin_dom_first: {wrongReloginAssistance:true},
  summary_relogin_dom_practice: {wrongReloginPracticeDomCorrect:true},
})) {
  test(`summary refusal preserves exact fixed substep: ${stage}`, async () => {
    await assert.rejects(harness(options).run(), {message:'combined_account_case:'+stage});
  });
}

for (const [fault, options, stage] of [
  ['malformed summary wire', {malformedSummaryWire:true}, 'summary_json'],
  ['invalid summary assistance', {badSummary:true}, 'summary_payload'],
]) {
  test(`summary refusal preserves exact boundary for ${fault}`, async () => {
    await assert.rejects(harness(options).run(), {message:'combined_account_case:'+stage});
  });
}

for(const [failedCapture,operation] of [[1,'open'],[2,'source'],[4,'open'],[5,'source'],[8,'open']]){
  test(`missing captured body stops at ${operation} capture ${failedCapture} and cleans up`,async()=>{
    const h=harness({failedCapture});
    await assert.rejects(h.run(),{message:`combined_account_case:${operation}_body`});
    assert.equal(h.records.captures.length,failedCapture);
    assert(h.records.captures.every(entry=>entry.response&&entry.takes===1&&entry.closed&&entry.disposed));
  });
}

for (const [prefix, faultAction] of [['hint',2],['practice',4],['summary',6]]) {
  for (const actionFault of ['click','missing','status','type','body','size','json','utf8']) {
    test(`action boundary refuses exactly: ${prefix} ${actionFault}`, {timeout:1500}, async () => {
      await assert.rejects(harness({faultAction,actionFault}).run(),
        {message:`combined_account_case:${prefix}_${actionFault==='utf8'?'json':actionFault}`});
    });
  }
}

test('practice question wait refuses at its exact boundary', {timeout:1500}, async () => {
  await assert.rejects(harness({practiceWaitError:true}).run(),
    {message:'combined_account_case:practice_dom_wait'});
});
