/** Stateless, strict transport for the dedicated synthetic account process. */
import { AlphaError, errorCodes, hasFields, isLessonSummary, isSource, isView } from '../teaching_alpha/api';
import type { Command, LessonSummary, Source, View } from '../teaching_alpha/api';
export { AlphaError } from '../teaching_alpha/api';
export type { Command, Source, View } from '../teaching_alpha/api';

export type AuthEnvelope = { authenticated: boolean; csrf_token: string };
export type AccountLesson = LessonSummary & {
  resource_id: string; progress_id: string | null; status: 'not_started' | 'saved' | 'complete';
};
export type StartedProgress = { progress_id: string; view: View };
export interface AccountApi {
  bootstrap(signal?: AbortSignal): Promise<AuthEnvelope>;
  login(csrf: string, username: string, password: string, signal?: AbortSignal): Promise<AuthEnvelope>;
  logout(csrf: string, signal?: AbortSignal): Promise<AuthEnvelope>;
  lessons(signal?: AbortSignal): Promise<AccountLesson[]>;
  start(csrf: string, resourceId: string, signal?: AbortSignal): Promise<StartedProgress>;
  state(progressId: string, signal?: AbortSignal): Promise<View>;
  source(progressId: string, signal?: AbortSignal): Promise<Source>;
  action(csrf: string, progressId: string, command: Command, signal?: AbortSignal): Promise<View>;
  ask(csrf: string, progressId: string, revision: number, commandId: string, query: string, signal?: AbortSignal): Promise<View>;
}
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const csrfToken = /^[A-Za-z0-9]{64}$/;
function canonicalUuid(value: unknown): value is string {
  return typeof value === 'string' && uuid.test(value);
}
function auth(value: unknown): value is AuthEnvelope {
  return hasFields(value, ['authenticated', 'csrf_token']) && typeof value.authenticated === 'boolean'
    && typeof value.csrf_token === 'string' && csrfToken.test(value.csrf_token);
}
function accountLesson(value: unknown): value is AccountLesson {
  if (!hasFields(value, ['id', 'title', 'subject', 'summary', 'intro_title', 'intro_body', 'art', 'review',
    'resource_id', 'progress_id', 'status'])) return false;
  const { resource_id, progress_id, status, ...metadata } = value;
  return isLessonSummary(metadata) && canonicalUuid(resource_id)
    && (status === 'not_started' ? progress_id === null
      : (status === 'saved' || status === 'complete') && canonicalUuid(progress_id));
}
function lessonList(value: unknown): value is { authenticated: true; lessons: AccountLesson[] } {
  return hasFields(value, ['authenticated', 'lessons']) && value.authenticated === true
    && Array.isArray(value.lessons) && value.lessons.length <= 20 && value.lessons.every(accountLesson)
    && new Set(value.lessons.map(row => row.resource_id)).size === value.lessons.length;
}
function started(value: unknown): value is StartedProgress {
  return hasFields(value, ['progress_id', 'view']) && canonicalUuid(value.progress_id) && isView(value.view);
}
function progressPath(progressId: string, endpoint: 'state' | 'source' | 'action' | 'ask') {
  if (!canonicalUuid(progressId)) throw new AlphaError('invalid_request');
  return `progress/${progressId}/${endpoint}`;
}
async function request<T>(path: string, validate: (value: unknown) => value is T,
  signal?: AbortSignal, write?: { csrf: string; body: unknown }): Promise<T> {
  try {
    if (window.location.origin !== 'http://127.0.0.1:5175') throw new AlphaError('invalid_origin');
    if (write && !csrfToken.test(write.csrf)) throw new AlphaError('invalid_request');
    const cancellation = signal ? AbortSignal.any([signal, AbortSignal.timeout(5000)]) : AbortSignal.timeout(5000);
    cancellation.throwIfAborted();
    const response = await fetch('/api/alpha-account/' + path, {
      method: write ? 'POST' : 'GET', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
      referrerPolicy: 'no-referrer', signal: cancellation,
      headers: write ? { 'Content-Type':'application/json', 'X-CSRFToken':write.csrf } : undefined,
      body: write ? JSON.stringify(write.body) : undefined,
    });
    cancellation.throwIfAborted();
    if (response.headers.get('Content-Type')?.split(';', 1)[0] !== 'application/json' || !response.body) {
      throw new AlphaError('transport_failed');
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8', { fatal:true });
    let wire = '', size = 0;
    try {
      while (true) {
        cancellation.throwIfAborted();
        const { done, value } = await reader.read();
        cancellation.throwIfAborted();
        if (done) break;
        size += value.byteLength;
        if (size > 16_384) throw new AlphaError('transport_failed');
        wire += decoder.decode(value, { stream:true });
      }
      wire += decoder.decode();
    } catch (error) {
      void reader.cancel().catch(() => {});
      throw error;
    } finally {
      reader.releaseLock();
    }
    const parsed: unknown = JSON.parse(wire);
    if (!response.ok) {
      if (hasFields(parsed, ['error']) && typeof parsed.error === 'string') {
        const code = errorCodes.find(known => known === parsed.error);
        if (code) throw new AlphaError(code);
      }
      throw new AlphaError('transport_failed');
    }
    if (!validate(parsed)) throw new AlphaError('transport_failed');
    return parsed;
  } catch (error) {
    if (error instanceof AlphaError) throw error;
    throw new AlphaError('transport_failed');
  }
}
export function makeAccountApi(): AccountApi {
  return {
    bootstrap: signal => request('bootstrap', auth, signal),
    login: (csrf, username, password, signal) => request('login',
      (value): value is AuthEnvelope => auth(value) && value.authenticated === true,
      signal, { csrf, body:{ username, password } }),
    logout: (csrf, signal) => request('logout',
      (value): value is AuthEnvelope => auth(value) && value.authenticated === false,
      signal, { csrf, body:{} }),
    lessons: signal => request('lessons', lessonList, signal).then(result => result.lessons),
    start: async (csrf, resourceId, signal) => {
      if (!canonicalUuid(resourceId)) throw new AlphaError('invalid_request');
      return request('start', started, signal, { csrf, body:{ resource_id:resourceId } });
    },
    state: async (id, signal) => request(progressPath(id, 'state'), isView, signal),
    source: async (id, signal) => request(progressPath(id, 'source'), isSource, signal),
    action: async (csrf, id, command, signal) => request(progressPath(id, 'action'), isView, signal,
      { csrf, body:command }),
    ask: async (csrf, id, revision, command_id, query, signal) => request(progressPath(id, 'ask'), isView, signal,
      { csrf, body:{ revision, command_id, query } }),
  };
}
