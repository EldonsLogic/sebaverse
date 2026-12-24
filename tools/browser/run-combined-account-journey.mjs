/** Task-owned IPC launcher; the qualified Python parent owns hard process cleanup. */
import { createReadStream, statSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';
import { runAccountJourney } from './combined-account-journey.mjs';

export const executablePath='/home/runner/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell';
const operationStages = ['open', 'source', 'hint', 'practice', 'summary'].flatMap(operation =>
  ['click', 'missing', 'status', 'type', 'body', 'size', 'json'].map(kind => operation + '_' + kind));
const detailStages = [...operationStages,
  'hint_login', 'hint_open', 'hint_source', 'hint_continue', 'hint_dom_wait', 'hint_payload', 'hint_dom', 'practice_dom_wait'];
export const REASONS=Object.freeze(['input','executable','launch','process_info','ready_ack','checkpoint_ack','result','cleanup','timeout','cancelled','journey_fixture','journey_hint','journey_checkpoint','journey_summary','journey_owner','journey_cleanup','journey_timeout','journey_cancelled','journey_summary_first_answer','journey_summary_practice_open','journey_summary_source_hidden','journey_summary_source_denial','journey_summary_state_unchanged','journey_summary_practice_answer','journey_summary_render','journey_summary_logout','journey_summary_relogin','journey_summary_response','journey_summary_payload','journey_summary_dom_wait','journey_summary_support','journey_summary_dom_first','journey_summary_dom_practice','journey_summary_relogin_support','journey_summary_relogin_dom_first','journey_summary_relogin_dom_practice',
  ...detailStages.map(detail => 'journey_' + detail)]);
const journeyErrors = new Map(REASONS.filter(code => code.startsWith('journey_'))
  .map(code => ['combined_account_case:' + code.slice('journey_'.length), code]));
const executableHash='e11fc9ce65c96313476f7ee9844b6fb6a9220fb048693cfe9eee00acf4170a9f';
const checks=['hint-before-checkpoint','same-view-after-checkpoint','summary-after-relogin','owner-denial','authorized-source-and-independent-denial'];
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const require=value=>{if(!value)throw new Error('launcher');};
const exact=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join('|')===[...keys].sort().join('|');
function validFixtures(value){
  return exact(value,['a','b'])&&Object.entries(value).every(([key,actor])=>
    exact(actor,key==='a'?['username','password','resource_id']:['username','password'])
    &&typeof actor.username==='string'&&/^[A-Za-z0-9._-]{1,64}$/.test(actor.username)
    &&typeof actor.password==='string'&&actor.password.length>=8&&actor.password.length<=128
    &&(key!=='a'||(typeof actor.resource_id==='string'&&uuid.test(actor.resource_id))))
    &&value.a.username!==value.b.username;
}
async function verifyPinnedExecutable(signal){
  const before=statSync(executablePath);
  require(before.isFile()&&before.size>0&&before.size<=536870912);
  const hash=createHash('sha256');
  for await(const chunk of createReadStream(executablePath,{signal}))hash.update(chunk);
  const after=statSync(executablePath);
  require(['dev','ino','size','mtimeMs','ctimeMs'].every(key=>before[key]===after[key]));
  require(hash.digest('hex')===executableHash);
}
function lineReader(input){
  let pending=Buffer.alloc(0),ended=false,failure=false;
  const queue=[],waiters=[];
  const fail=()=>{failure=true;for(const waiter of waiters.splice(0))waiter.reject(new Error('input'));};
  const data=chunk=>{
    try{
      const bytes=Buffer.isBuffer(chunk)?chunk:Buffer.from(chunk);
      require(pending.length+bytes.length<=16384);
      pending=Buffer.concat([pending,bytes]);
      let index;
      while((index=pending.indexOf(10))!==-1){
        require(index<=8192&&queue.length<3);
        const line=pending.subarray(0,index);pending=pending.subarray(index+1);
        const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(line));
        if(waiters.length)waiters.shift().resolve(value);else queue.push(value);
      }
      require(pending.length<=8192);
    }catch{fail();}
  };
  const end=()=>{ended=true;for(const waiter of waiters.splice(0))waiter.reject(new Error('input'));};
  input.on('data',data);input.on('end',end);input.on('error',fail);
  return {next(){if(failure)return Promise.reject(new Error('input'));if(queue.length)return Promise.resolve(queue.shift());if(ended)return Promise.reject(new Error('input'));return new Promise((resolve,reject)=>waiters.push({resolve,reject}));},
    clean(){return !failure&&queue.length===0&&pending.length===0;},
    close(){input.off('data',data);input.off('end',end);input.off('error',fail);end();}};
}
async function closeBrowser(browser){
  if(!browser)return true;
  let timer;
  try{return await Promise.race([Promise.resolve().then(()=>browser.close()).then(()=>true,()=>false),new Promise(resolve=>{timer=setTimeout(()=>resolve(false),3000);})]);}
  finally{clearTimeout(timer);}
}
export async function main({input=process.stdin,output=process.stdout,signals=process,
  chromium,journey=runAccountJourney,verifyExecutable=verifyPinnedExecutable,timeoutMs=85000}={}){
  const lifetime=new AbortController();
  const reader=lineReader(input);
  let browser,timer,result,failed=false,finished=false,stage='input',reason,stopReason,cleanupFailed=false;
  const emit=value=>{output.write(JSON.stringify(value)+'\n');};
  const active=()=>require(!lifetime.signal.aborted&&!finished);
  let rejectStop;
  const stopped=new Promise((_,reject)=>{rejectStop=reject;});
  const stop=value=>{stopReason??=value;lifetime.abort();rejectStop(new Error('stopped'));};
  const onSignal=()=>stop('cancelled');
  signals.on('SIGINT',onSignal);signals.on('SIGTERM',onSignal);
  async function work(){
    const fixtures=await reader.next();active();require(validFixtures(fixtures));
    stage='executable';await verifyExecutable(lifetime.signal);active();
    stage='launch';
    const engine=chromium??(await import('playwright')).chromium;active();
    browser=await engine.launch({executablePath,headless:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--no-first-run']});
    if(lifetime.signal.aborted){await closeBrowser(browser);throw new Error('stopped');}
    stage='process_info';const cdp=await browser.newBrowserCDPSession();
    let browserPid;
    try{const value=await cdp.send('SystemInfo.getProcessInfo');active();const rows=value?.processInfo?.filter(row=>row?.type==='browser');require(Array.isArray(rows)&&rows.length===1&&Number.isSafeInteger(rows[0].id)&&rows[0].id>0);browserPid=rows[0].id;}
    finally{let detachTimer;try{await Promise.race([Promise.resolve().then(()=>cdp.detach()),new Promise(resolve=>{detachTimer=setTimeout(resolve,250);})]);}catch{}finally{clearTimeout(detachTimer);}}
    active();stage='ready_ack';emit({type:'ready',browser_pid:browserPid});
    const ack=await reader.next();active();require(exact(ack,['type'])&&ack.type==='ready_ack');
    let restarted=false;
    const checkpoint=async(message,{signal}={})=>{
      active();stage='checkpoint_ack';require(!restarted&&exact(message,['kind','progress_id'])&&message.kind==='restart'&&typeof message.progress_id==='string'&&uuid.test(message.progress_id));
      restarted=true;require(!signal?.aborted);
      emit({type:'restart',progress_id:message.progress_id});
      const reply=await reader.next();active();require(!signal?.aborted&&exact(reply,['type','progress_id'])&&reply.type==='restart_ack'&&reply.progress_id===message.progress_id);
      stage='result';
    };
    stage='result';const value=await journey(browser,fixtures,checkpoint,{signal:lifetime.signal,timeoutMs});active();
    require(reader.clean()&&restarted&&exact(value,['checks','provider_calls'])&&value.provider_calls==='none'&&JSON.stringify(value.checks)===JSON.stringify(checks));
    return value;
  }
  try{
    require(Number.isInteger(timeoutMs)&&timeoutMs>0&&timeoutMs<=85000);
    timer=setTimeout(()=>stop('timeout'),timeoutMs);
    result=await Promise.race([work(),stopped]);
  }catch(error){
    failed=true;
    const matched = error instanceof Error ? journeyErrors.get(error.message) : undefined;
    reason = stopReason || (stage === 'checkpoint_ack' ? stage : matched || stage);
  }
  finally{
    finished=true;clearTimeout(timer);lifetime.abort();reader.close();
    signals.off('SIGINT',onSignal);signals.off('SIGTERM',onSignal);
    if(!await closeBrowser(browser)){cleanupFailed=true;if(!failed)reason='cleanup';failed=true;}
  }
  try{emit(failed?{type:'error',reason:REASONS.includes(reason)?reason:'result',cleanup_failed:cleanupFailed}:{type:'result',...result});}catch{return 1;}
  return failed?1:0;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  if(process.argv.length!==2){process.stdout.write('{"type":"error","reason":"input","cleanup_failed":false}\n');process.exitCode=1;}
  else process.exitCode=await main();
}
