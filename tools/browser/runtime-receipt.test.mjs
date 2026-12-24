/** Hermetic process/filesystem boundary tests; never inspect a real process. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { constants } from 'node:fs';
import test from 'node:test';
import { inspectBrowserRuntime } from './runtime-receipt.mjs';

const executable = '/home/runner/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell';
const library = '/usr/lib/libfixture.so';
const elf = () => Buffer.concat([Buffer.from([0x7f, 0x45, 0x4c, 0x46]), Buffer.alloc(124, 1)]);
const digest = value => createHash('sha256').update(value).digest('hex');
const map = (path, inode = 101, permissions = 'r-xp') => `1000-2000 ${permissions} 00000000 00:01 ${inode}${path ? ` ${path}` : ''}`;

function fixture() {
  const files = new Map([[executable, { bytes: elf(), ino: 101 }], [library, { bytes: elf(), ino: 102 }]]);
  const calls = { cdp: [], detached: 0, opened: [], imageOpened: [], closed: [], reads: [], mapBytes: 0 };
  const state = {
    processes: [{ type: 'browser', id: 42 }], maps: `${map(executable)}\n${map(library, 102)}\n${map('', 0)}\n`,
    realpath: path => path, readError: false, nonregular: false, mutate: false,
    statCount: 0, sizeOverride: null,
  };
  const handles = new Map();
  let nextFd = 10;
  const fs = {
    constants,
    readFileSync() { throw new Error('unbounded filesystem reads forbidden'); },
    readlinkSync(path) { assert.equal(path, '/proc/42/exe'); return executable; },
    realpathSync(path) { return state.realpath(path); },
    statSync(path) {
      const file = files.get(path);
      if (!file) throw new Error('synthetic missing file');
      return {isFile:()=>!state.nonregular, dev:1, ino:file.ino,
        size:state.sizeOverride ?? file.bytes.length, mtimeMs:1, ctimeMs:1, mode:0o100644, nlink:1};
    },
    openSync(path, flags) {
      assert.equal(flags, constants.O_RDONLY | constants.O_NOFOLLOW, 'read-only no-follow descriptors');
      if (path !== '/proc/42/maps' && !files.has(path)) throw new Error('synthetic missing file');
      const fd = nextFd++;
      handles.set(fd, { path, reads: 0 }); calls.opened.push(fd);
      if (path !== '/proc/42/maps') calls.imageOpened.push(fd);
      return fd;
    },
    fstatSync(fd) {
      const handle = handles.get(fd); assert(handle, 'stat requires live descriptor');
      const file = files.get(handle.path); state.statCount++;
      return { isFile: () => !state.nonregular, dev: 1, ino: file.ino,
        size: state.sizeOverride ?? file.bytes.length,
        mtimeMs: state.mutate && handle.reads > 0 ? 2 : 1,
        ctimeMs: 1, mode: 0o100644, nlink: 1 };
    },
    readSync(fd, buffer, offset, length, position) {
      const handle = handles.get(fd); assert(handle, 'read requires live descriptor');
      if (state.readError) throw new Error('synthetic read failure');
      handle.reads++;
      const isMaps = handle.path === '/proc/42/maps';
      if (isMaps) {
        assert(Number.isSafeInteger(position) && position >= 0, 'maps reads use explicit offsets');
        assert(length <= 1024*1024+1 && buffer.length <= 1024*1024+1, 'maps read allocation is bounded');
      }
      const bytes = isMaps ? Buffer.from(state.maps) : files.get(handle.path).bytes;
      const start = position ?? 0;
      const count = Math.max(0, Math.min(length, bytes.length-start));
      bytes.copy(buffer, offset, start, start+count);
      if (isMaps) { calls.mapBytes += count; assert(calls.mapBytes <= 1024*1024+1, 'maps total read is capped'); }
      return count;
    },
    closeSync(fd) { assert(handles.delete(fd), 'descriptor closes exactly once'); calls.closed.push(fd); },
  };
  const session = {
    async send(method) { calls.cdp.push(method); assert.equal(method, 'SystemInfo.getProcessInfo'); return { processInfo: state.processes }; },
    async detach() { calls.detached++; },
  };
  const browser = { version: () => '151.0.7922.34', async newBrowserCDPSession() { return session; } };
  async function run(options = {}) {
    const receipt = await inspectBrowserRuntime(browser, { platform: 'linux', ci: true, fs, now: () => 0, ...options });
    assert.deepEqual([...calls.opened].sort(), [...calls.closed].sort(), 'every opened descriptor is closed');
    return receipt;
  }
  return { files, calls, state, fs, browser, session, run };
}

async function refusal(f, reason, options) {
  const result = await f.run(options);
  assert.equal(result.status, 'refused');
  assert.equal(result.reason, reason);
  return result;
}

test('captures selected browser executable and file-backed ELF images with JIT count', async () => {
  const f = fixture(); const receipt = await f.run();
  assert.equal(receipt.status, 'captured');
  assert.equal(receipt.executable.path, executable);
  assert.equal(receipt.executable.sha256, digest(elf()));
  assert.equal(receipt.executable.size, elf().length);
  assert.equal(receipt.browser_version, '151.0.7922.34');
  assert.equal(receipt.anonymous_executable_mappings, 1);
  assert(receipt.images.some(image => image.path === library && image.sha256 === digest(elf())));
  assert.deepEqual(f.calls.cdp, ['SystemInfo.getProcessInfo']);
  assert.equal(f.calls.detached, 1);
});

for (const options of [{platform:'darwin',ci:true}, {platform:'linux',ci:false}]) {
  test(`non-qualified platform/CI skips without CDP or filesystem (${JSON.stringify(options)})`, async () => {
    const fail = () => { throw new Error('inspection must not occur'); };
    const result = await inspectBrowserRuntime(new Proxy({}, {get:fail}),
      {...options, fs: new Proxy({}, {get:fail}), now:fail});
    assert.equal(result.status, 'not_run');
  });
}

for (const processes of [[], [{type:'renderer',id:42}], [{type:'browser',id:42},{type:'browser',id:43}],
  [{type:'browser',id:0}], [{type:'browser',id:-1}], [{type:'browser',id:1.5}],
  [{type:'browser',id:'42'}], [{type:'browser',id:true}], null]) {
  test(`rejects unavailable/invalid process identity ${JSON.stringify(processes)}`, async () => {
    const f = fixture(); f.state.processes = processes;
    const result = await f.run();
    assert.equal(result.status, 'refused');
    assert(['process_unavailable','invalid_process'].includes(result.reason));
    assert.equal(f.calls.detached,1);
    assert.equal(f.calls.imageOpened.length,0);
  });
}

test('CDP refusal is bounded and detaches acquired session', async () => {
  const f = fixture(); f.session.send = async () => {throw new Error('untrusted transport details');};
  const result = await f.run();
  assert.equal(result.status,'refused');
  assert(['process_unavailable','inspection_unavailable'].includes(result.reason));
  assert.equal(f.calls.detached,1);
  assert(!JSON.stringify(result).includes('untrusted transport details'));
});

for (const maps of ['malformed', '2000-1000 r-xp 00000000 00:01 101 '+executable,
  '1000-2000 r-xp nothex 00:01 101 '+executable,
  '1000-2000 r-xp 00000000 00:01 nope '+executable]) {
  test(`rejects malformed maps ${maps.slice(0,30)}`, async () => {
    const f = fixture(); f.state.maps=maps; await refusal(f,'maps_invalid');
  });
}

test('duplicate executable mappings produce one file receipt', async () => {
  const f = fixture(); f.state.maps += map(library,102)+'\n';
  const result = await f.run();
  assert.equal(result.status,'captured');
  assert.equal(result.images.filter(image=>image.path===library).length,1);
});

for (const denied of ['/tmp/unreviewed.so','/usr/library/escape.so','/usr/lib/../../tmp/escape.so',
  '/home/runner/.cache/ms-playwright-other/escape.so', library+' (deleted)']) {
  test(`refuses disallowed mapped path ${denied}`, async () => {
    const f = fixture(); f.state.maps += map(denied,103)+'\n';
    await refusal(f,'path_denied');
  });
}

test('realpath escape cannot inherit an allowed lexical prefix', async () => {
  const f = fixture(); f.state.realpath=path=>path===library?'/tmp/escaped.so':path;
  await refusal(f,'path_denied');
});

test('refuses oversized maps before file opens', async () => {
  const f = fixture(); f.state.maps=' '.repeat(2*1024*1024);
  await refusal(f,'limit_exceeded');
  assert.equal(f.calls.imageOpened.length,0);
  assert.equal(f.calls.mapBytes,1024*1024+1,'oversized maps reads only cap plus sentinel byte');
  assert.equal(f.calls.opened.length,1,'only maps descriptor opens');
  assert.equal(f.calls.closed.length,1,'maps descriptor closes on limit refusal');
});

test('refuses image count beyond 128', async () => {
  const f = fixture();
  for(let i=0;i<129;i++) { const path=`/usr/lib/fixture${i}.so`; f.files.set(path,{bytes:elf(),ino:1000+i}); f.state.maps+=map(path,1000+i)+'\n'; }
  await refusal(f,'limit_exceeded');
});

test('refuses per-image bytes beyond 512 MiB before reading', async () => {
  const f = fixture(); f.state.sizeOverride=512*1024*1024+1;
  await refusal(f,'limit_exceeded');
});

test('wall-time deadline refuses without unbounded reads', async () => {
  const f = fixture(); let clock=0;
  await refusal(f,'limit_exceeded',{now:()=>{clock+=6000;return clock;}});
});

test('nonregular file refuses and closes descriptor', async () => {
  const f = fixture(); f.state.nonregular=true; await refusal(f,'file_invalid');
});

test('non ELF executable refuses and closes descriptor', async () => {
  const f = fixture(); f.files.get(executable).bytes=Buffer.alloc(128);
  await refusal(f,'file_invalid');
});

test('changed file identity during hashing refuses and closes descriptor', async () => {
  const f = fixture(); f.state.mutate=true; await refusal(f,'file_changed');
});

test('read failure yields fixed code with no exception detail and closes FD', async () => {
  const f = fixture(); f.state.readError=true;
  const result = await f.run(); assert.equal(result.status,'refused');
  assert(['file_invalid','inspection_unavailable'].includes(result.reason));
  assert(!JSON.stringify(result).includes('synthetic'));
});

test('missing browser CDP method refuses rather than selecting another target', async () => {
  const result = await inspectBrowserRuntime({version:()=> 'fixture'},
    {platform:'linux',ci:true,fs:new Proxy({}, {get(){throw new Error('no filesystem expected');}}),now:()=>0});
  assert.equal(result.status,'refused');
  assert(['process_unavailable','inspection_unavailable'].includes(result.reason));
});

test('process identity property getter errors remain bounded and session detaches', async () => {
  const f = fixture();
  f.state.processes=[{type:'browser',get id(){throw new Error('secret-like untrusted CDP property');}}];
  const result=await f.run();
  assert.equal(result.status,'refused');
  assert.equal(f.calls.detached,1);
  assert(!JSON.stringify(result).includes('secret-like'));
});

test('file inode mismatch with executable mapping refuses', async () => {
  const f=fixture();f.files.get(library).ino=999;
  const result=await f.run();
  assert.equal(result.status,'refused');
  assert(['file_changed','file_invalid'].includes(result.reason));
});


test('aggregate bytes beyond 1 GiB refuse in preflight without opening image descriptors', async () => {
  const f = fixture();
  const third = '/usr/lib/third.so';
  f.files.set(third, {bytes:elf(),ino:103});
  f.state.maps += map(third,103)+'\n';
  f.state.sizeOverride = 512*1024*1024;
  await refusal(f,'limit_exceeded');
  assert.equal(f.calls.imageOpened.length,0,'oversized aggregate must refuse before hashing');
});

test('duplicate maps with conflicting inode refuse before hashing', async () => {
  const f = fixture();f.state.maps += map(library,999)+'\n';
  await refusal(f,'file_changed');
  assert.equal(f.calls.imageOpened.length,0);
});

test('non-executable anonymous and file mappings do not count as executable images', async () => {
  const f = fixture();
  f.state.maps += map('/tmp/data-only',0,'rw-p')+'\n';
  const result = await f.run();
  assert.equal(result.status,'captured');
  assert.equal(result.anonymous_executable_mappings,1);
  assert(!result.images.some(image=>image.path==='/tmp/data-only'));
});


for (const stalled of ['session', 'process info']) {
  test(`never-resolving CDP ${stalled} is bounded by remaining inspection time`, {timeout:1500}, async () => {
    const f=fixture();
    if (stalled === 'session') f.browser.newBrowserCDPSession=()=>new Promise(()=>{});
    else f.session.send=()=>new Promise(()=>{});
    let ticks=0;
    await refusal(f,'limit_exceeded',{now:()=>ticks++===0?0:4999});
    assert.equal(f.calls.imageOpened.length,0);
    assert.equal(f.calls.detached,stalled==='session'?0:1);
  });
}

test('never-resolving CDP detach cannot prevent a bounded receipt', {timeout:1500}, async () => {
  const f=fixture();f.session.detach=()=>{f.calls.detached++;return new Promise(()=>{});};
  const result=await f.run();
  assert.equal(result.status,'captured');
  assert.equal(f.calls.detached,1);
});
