/** Bounded filesystem observation of the existing Linux CI browser, not qualification. */
import realfs from 'node:fs';
import { createHash } from 'node:crypto';
import path from 'node:path';

export const limits = Object.freeze({ maps: 1048576, images: 128, imageBytes: 536870912, totalBytes: 1073741824, milliseconds: 5000 });
class Refusal extends Error { constructor(reason) { super(reason); this.reason = reason; } }
const refuse = reason => { throw new Refusal(reason); };
const cache = '/home/runner/.cache/ms-playwright/';
function allowed(value, executable = false) {
  if (typeof value !== 'string' || !value.startsWith('/') || value.includes('\\')
    || /[\x00-\x1f]/.test(value) || value.endsWith(' (deleted)') || path.posix.normalize(value) !== value) return false;
  if (executable) return value.startsWith(cache) && /\/(chromium|chromium_headless_shell)-[0-9]+\//.test(value)
    && ['chrome', 'headless_shell', 'chrome-headless-shell'].includes(path.posix.basename(value));
  return ['/usr/lib/', '/lib/', '/usr/bin/', cache].some(prefix => value.startsWith(prefix));
}
function same(before, after) {
  return ['dev', 'ino', 'size', 'mtimeMs', 'ctimeMs', 'mtimeNs', 'ctimeNs'].every(key => String(before[key]) === String(after[key]));
}
function deviceMatches(value, encoded) {
  const dev = BigInt(value);
  const [major, minor] = encoded.split(':').map(piece => BigInt('0x' + piece));
  return major === ((dev >> 8n & 0xfffn) | (dev >> 32n & 0xfffff000n))
    && minor === ((dev & 0xffn) | (dev >> 12n & 0xffffff00n));
}

export async function inspectBrowserRuntime(browser, { platform = process.platform,
  ci = process.env.GITHUB_ACTIONS === 'true', fs = realfs, now = () => performance.now() } = {}) {
  if (platform !== 'linux' || ci !== true) return { status: 'not_run', reason: 'environment_not_selected' };
  let session;
  const started = now();
  let total = 0;
  const deadline = () => { const elapsed = now() - started; if (!Number.isFinite(elapsed) || elapsed < 0 || elapsed > limits.milliseconds) refuse('limit_exceeded'); };
  const bounded = async operation => {
    deadline();
    let timer;
    try {
      return await Promise.race([operation(), new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Refusal('limit_exceeded')), Math.max(1, limits.milliseconds - (now() - started)));
      })]);
    } finally { clearTimeout(timer); }
  };
  try {
    try { session = await bounded(() => browser.newBrowserCDPSession()); }
    catch (error) { if (error instanceof Refusal) throw error; refuse('process_unavailable'); }
    const result = await bounded(() => session.send('SystemInfo.getProcessInfo'));
    deadline();
    if (!result || !Array.isArray(result.processInfo)) refuse('invalid_process');
    const matches = result.processInfo.filter(row => row?.type === 'browser');
    if (matches.length !== 1 || !Number.isSafeInteger(matches[0].id) || matches[0].id <= 0) refuse('invalid_process');
    const pid = matches[0].id;
    const proc = `/proc/${pid}`;
    const executable = fs.readlinkSync(proc + '/exe');
    if (!allowed(executable, true) || fs.realpathSync(executable) !== executable) refuse('path_denied');
    const mapsFD = fs.openSync(proc + '/maps', realfs.constants.O_RDONLY | realfs.constants.O_NOFOLLOW);
    let maps;
    try {
      const buffer = Buffer.alloc(limits.maps + 1);
      let used = 0;
      while (used < buffer.length) {
        deadline();
        const read = fs.readSync(mapsFD, buffer, used, buffer.length - used, used);
        if (!Number.isInteger(read) || read < 0 || read > buffer.length - used) refuse('maps_invalid');
        if (!read) break;
        used += read;
      }
      if (used > limits.maps) refuse('limit_exceeded');
      maps = buffer.subarray(0, used);
    } finally { fs.closeSync(mapsFD); }
    const text = maps.toString('utf8');
    if (text.includes('\ufffd')) refuse('maps_invalid');
    const files = new Map();
    let anonymous = 0;
    for (const line of text.trimEnd().split('\n')) {
      deadline();
      if (line.length > 4352) refuse('maps_invalid');
      const row = /^([0-9a-f]{1,16})-([0-9a-f]{1,16}) ([r-][w-][x-][ps]) [0-9a-f]{1,16} ([0-9a-f]{1,8}:[0-9a-f]{1,8}) ([0-9]{1,20})(?:\s+(.*))?$/.exec(line);
      if (!row || BigInt('0x' + row[1]) >= BigInt('0x' + row[2])) refuse('maps_invalid');
      if (!row[3].includes('x')) continue;
      const filename = row[6] || '';
      if (!filename || filename.startsWith('[') || filename.startsWith('/memfd:')) { anonymous += 1; continue; }
      if (BigInt(row[5]) === 0n || !allowed(filename)) refuse('path_denied');
      const previous = files.get(filename);
      if (previous && (previous.inode !== row[5] || previous.device !== row[4])) refuse('file_changed');
      files.set(filename, { inode: row[5], device: row[4] });
      if (files.size > limits.images) refuse('limit_exceeded');
    }
    if (!files.has(executable)) refuse('maps_invalid');
    // Refuse an oversized set before reading any image bytes.
    const entries = [...files].sort(([a], [b]) => a.localeCompare(b)).map(([filename, mapping]) => {
      deadline();
      if (fs.realpathSync(filename) !== filename) refuse('path_denied');
      const stat = fs.statSync(filename, { bigint: true });
      const size = Number(stat.size);
      if (!stat.isFile() || !Number.isSafeInteger(size) || size < 4) refuse('file_invalid');
      if (size > limits.imageBytes || total + size > limits.totalBytes) refuse('limit_exceeded');
      total += size;
      return { filename, mapping, stat };
    });
    const images = [];
    for (const { filename, mapping, stat } of entries) {
      deadline();
      if (fs.realpathSync(filename) !== filename) refuse('path_denied');
      const descriptor = fs.openSync(filename, realfs.constants.O_RDONLY | realfs.constants.O_NOFOLLOW);
      try {
        const before = fs.fstatSync(descriptor, { bigint: true });
        const size = Number(before.size);
        if (!before.isFile() || !Number.isSafeInteger(size) || size < 4) refuse('file_invalid');
        if (!same(stat, before)) refuse('file_changed');
        if (String(before.ino) !== mapping.inode || !deviceMatches(before.dev, mapping.device)) refuse('file_changed');
        const header = Buffer.alloc(4);
        if (fs.readSync(descriptor, header, 0, 4, 0) !== 4 || !header.equals(Buffer.from([0x7f, 0x45, 0x4c, 0x46]))) refuse('file_invalid');
        const hash = createHash('sha256');
        const buffer = Buffer.alloc(65536);
        let offset = 0;
        while (offset < size) {
          deadline();
          const read = fs.readSync(descriptor, buffer, 0, Math.min(buffer.length, size - offset), offset);
          if (!Number.isInteger(read) || read <= 0 || read > Math.min(buffer.length, size - offset)) refuse('file_changed');
          hash.update(buffer.subarray(0, read)); offset += read;
        }
        const after = fs.fstatSync(descriptor, { bigint: true });
        if (!same(before, after)) refuse('file_changed');
        images.push({ path: filename, size, sha256: hash.digest('hex'), inode: String(before.ino), device: String(before.dev) });
      } finally { fs.closeSync(descriptor); }
    }
    if (fs.readlinkSync(proc + '/exe') !== executable) refuse('file_changed');
    deadline();
    return { status: 'captured', scope: 'browser process executable-file mappings; filesystem objects at capture time',
      browser_version: browser.version(), executable: images.find(image => image.path === executable), images,
      anonymous_executable_mappings: anonymous, total_bytes: total, elapsed_ms: Math.round(now() - started),
      omitted: ['renderer/GPU/utility processes', 'loaded-memory measurement', 'complete transitive inventory', 'license completeness', 'native qualification'] };
  } catch (error) {
    return { status: 'refused', reason: error instanceof Refusal ? error.reason : 'inspection_unavailable' };
  } finally {
    if (session) {
      let timer;
      try { await Promise.race([session.detach(), new Promise(resolve => { timer = setTimeout(resolve, 250); })]); }
      catch { /* The surrounding browser finally block still owns process teardown. */ }
      finally { clearTimeout(timer); }
    }
  }
}
