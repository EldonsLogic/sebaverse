import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { flushSync } from 'react-dom';
import logo from '../../public/brand/sebaverse-primary-color.svg';
import { AlphaError } from '../teaching_alpha/api';
import type { Command, Source, View } from '../teaching_alpha/api';
import { TeachingPresentation, reviewNote } from '../teaching_alpha/TeachingPresentation';
import { makeAccountApi } from './api';
import type { AccountLesson } from './api';
import { accountCopy as copy } from './messages';

const api = makeAccountApi();
type Auth = 'loading' | 'signed_out' | 'signed_in' | 'uncertain' | 'checking' | 'recheck_failed' | 'unsupported';
type Phase = 'guided' | 'transfer' | 'practice' | 'reason';
type Write = { kind: 'action'; command: Command } | { kind: 'ask'; revision: number; command_id: string; query: string };
type Operation = { kind: 'list' } | { kind: 'open'; lesson: AccountLesson } | { kind: 'sync'; lesson: AccountLesson; progress: string } | { kind: 'source'; lesson: AccountLesson; progress: string }
  | { kind: 'write'; lesson: AccountLesson; progress: string; write: Write };
type Failure = { message: string; retry?: Operation };
type Draft = { resource: string; progress: string; revision: number; selected: string; typed: string; query: string };
const channelName = 'sebaverse-account-session-v1';
type SessionEvent = 'logout-started' | 'session-changed';

export function AccountAlpha() {
  const [auth, setAuth] = useState<Auth>('loading');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [rows, setRows] = useState<AccountLesson[] | null>(null);
  const [chosen, setChosen] = useState<AccountLesson | null>(null);
  const [view, setView] = useState<View | null>(null);
  const [phase, setPhase] = useState<Phase | null>(null);
  const [selected, setSelected] = useState('');
  const [typed, setTyped] = useState('');
  const [query, setQuery] = useState('');
  const [pending, setPending] = useState<string | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [notice, setNotice] = useState('');
  const [sourceOpen, setSourceOpen] = useState(false);
  const [source, setSource] = useState<Source | null>(null);
  const [sourceFailed, setSourceFailed] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const askInput = useRef<HTMLInputElement>(null);
  const epoch = useRef(0);
  const sequence = useRef(0);
  const active = useRef<AbortController | null>(null);
  const token = useRef<string | null>(null);
  const busy = useRef(false);

  const channel = useRef<BroadcastChannel | null>(null);
  const channelReady = useRef(false);
  const paused = useRef(false);
  const waitingForLogout = useRef(false);
  const draft = useRef<Draft | null>(null);
  const current = useRef({ auth, chosen, view, selected, typed, query });
  current.current = { auth, chosen, view, selected, typed, query };

  function clearLesson() {
    setChosen(null); setView(null); setPhase(null); setSelected(''); setTyped(''); setQuery('');
    setSourceOpen(false); setSource(null); setSourceFailed(false); setFailure(null);
  }
  function invalidate() {
    epoch.current += 1; sequence.current += 1; active.current?.abort(); active.current = null;
    token.current = null; busy.current = false; setPending(null);
    clearLesson(); setRows(null); setPassword(''); setUsername(''); setNotice('');
    // Lifecycle callbacks can run again before React commits; never recapture a retired view.
    current.current = { auth: 'checking', chosen: null, view: null, selected: '', typed: '', query: '' };
  }
  function begin() {
    active.current?.abort(); const controller = new AbortController(); active.current = controller;
    const stamp = { epoch: epoch.current, sequence: ++sequence.current, signal: controller.signal };
    busy.current = true;
    return { ...stamp, valid: () => stamp.epoch === epoch.current && stamp.sequence === sequence.current && !stamp.signal.aborted };
  }
  function expired() { invalidate(); setAuth('signed_out'); setNotice(copy.expiredLogin); }
  function commit(next: View, lesson: AccountLesson, write?: Write) {
    if (next.lesson.id !== lesson.id) throw new AlphaError('transport_failed');
    // A replay may return a later view. Only the immediate help step keeps an unsent answer.
    const sameQuestion = (write?.kind === 'ask' || write?.command.action === 'hint')
      && lesson.progress_id === chosen?.progress_id
      && view?.stage === 'question' && next.stage === 'question' && next.revision === view.revision + 1
      && view.question.phase === 'guided' && next.question.phase === 'guided'
      && next.question.prompt === view.question.prompt && next.question.answer_kind === view.question.answer_kind;
    setView(next); setChosen(lesson);
    setPhase(next.stage === 'question' ? next.question.phase : next.stage === 'feedback' ? phase ?? 'guided' : null);
    if (!sameQuestion) { setSelected(''); setTyped(''); }
    setQuery(''); setSourceOpen(false); setSource(null); setSourceFailed(false);
  }

  function unsupported() {
    channelReady.current = false;
    if (channel.current) { channel.current.onmessage = null; channel.current.onmessageerror = null; channel.current.close(); channel.current = null; }
    draft.current = null; invalidate(); setAuth('unsupported');
  }
  function announce(type: SessionEvent) {
    try {
      if (!channelReady.current || !channel.current) throw new Error('channel unavailable');
      channel.current.postMessage({ type });
      return true;
    } catch { unsupported(); return false; }
  }
  async function recheck() {
    if (!channelReady.current || waitingForLogout.current) return;
    paused.current = false;
    const saved = draft.current;
    invalidate(); setAuth('checking');
    const op = begin();
    try {
      const session = await api.bootstrap(op.signal);
      if (!op.valid()) return;
      token.current = session.csrf_token;
      if (!session.authenticated) { draft.current = null; setAuth('signed_out'); return; }
      const lessons = await api.lessons(op.signal);
      if (!op.valid()) return;
      // Bootstrap alone proves neither ownership of this progress nor its current revision.
      const lesson = saved && lessons.find(row => row.resource_id === saved.resource && row.progress_id === saved.progress);
      if (lesson && saved) {
        const next = await api.state(saved.progress, op.signal);
        if (!op.valid()) return;
        commit(next, lesson);
        if (next.revision === saved.revision) {
          setSelected(saved.selected); setTyped(saved.typed); setQuery(saved.query);
        }
      }
      if (!op.valid()) return;
      draft.current = null; setRows(lessons); setAuth('signed_in');
    } catch {
      if (op.valid()) { clearLesson(); setRows(null); setAuth('recheck_failed'); }
    } finally { if (op.valid()) { busy.current = false; setPending(null); } }
  }

  useEffect(() => {
    try {
      channel.current = new BroadcastChannel(channelName);
      channelReady.current = true;
      channel.current.onmessage = event => {
        const value: unknown = event.data;
        if (!value || typeof value !== 'object' || Array.isArray(value)
          || Object.keys(value).length !== 1 || !('type' in value)
          || typeof value.type !== 'string' || !['logout-started', 'session-changed'].includes(value.type)) return;
        draft.current = null;
        waitingForLogout.current = value.type === 'logout-started';
        flushSync(() => { invalidate(); setAuth(waitingForLogout.current ? 'uncertain' : 'checking'); });
        if (!waitingForLogout.current && document.visibilityState !== 'hidden') void recheck();
        else paused.current = true;
      };
      channel.current.onmessageerror = () => flushSync(unsupported);
    } catch { unsupported(); return; }
    const pause = () => {
      if (paused.current || !channelReady.current) return;
      paused.current = true;
      const state = current.current;
      // Keep only an unsent draft. Views, sources, credentials and uncertain writes are retired.
      draft.current = state.auth === 'signed_in' && state.chosen?.progress_id && state.view
        ? { resource: state.chosen.resource_id, progress: state.chosen.progress_id,
          revision: state.view.revision, selected: busy.current ? '' : state.selected,
          typed: busy.current ? '' : state.typed, query: busy.current ? '' : state.query }
        : null;
      flushSync(() => { invalidate(); setAuth(waitingForLogout.current ? 'uncertain' : 'checking'); });
    };
    const resume = () => {
      if (paused.current && document.visibilityState !== 'hidden' && !waitingForLogout.current) void recheck();
    };
    const visibility = () => { if (document.visibilityState === 'hidden') pause(); else resume(); };
    window.addEventListener('blur', pause);
    window.addEventListener('pagehide', pause);
    window.addEventListener('focus', resume);
    window.addEventListener('pageshow', resume);
    document.addEventListener('visibilitychange', visibility);
    void recheck();
    return () => {
      window.removeEventListener('blur', pause); window.removeEventListener('pagehide', pause);
      window.removeEventListener('focus', resume); window.removeEventListener('pageshow', resume);
      document.removeEventListener('visibilitychange', visibility);
      channelReady.current = false; channel.current?.close(); channel.current = null;
      draft.current = null; epoch.current += 1; sequence.current += 1; active.current?.abort(); token.current = null;
    };
  }, []);

  useEffect(() => { heading.current?.focus(); }, [auth, chosen?.resource_id, view?.stage]);
  useEffect(() => {
    if (failure?.message === copy.invalidQuestion && !pending) askInput.current?.focus();
  }, [failure, pending]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy.current || auth !== 'signed_out') return;
    const name = username; const secret = password; setPassword('');
    const op = begin(); setPending('login'); setNotice(''); setFailure(null);
    try {
      const bootstrap = await api.bootstrap(op.signal);
      if (!op.valid()) return;
      // A previous uncertain login must be reconciled through logout, not account switching.
      if (bootstrap.authenticated) { setAuth('uncertain'); setNotice(copy.logoutUncertain); return; }
      token.current = bootstrap.csrf_token;
      const result = await api.login(token.current, name, secret, op.signal);
      if (!op.valid()) return;
      if (!result.authenticated) throw new AlphaError('transport_failed');
      token.current = result.csrf_token;
      if (!announce('session-changed')) return;
      const lessons = await api.lessons(op.signal);
      if (!op.valid()) return;
      setUsername(''); setRows(lessons); setAuth('signed_in');
    } catch (error) {
      if (!op.valid()) return;
      if (error instanceof AlphaError && error.code === 'invalid_credentials') setNotice(copy.credentials);
      else if (error instanceof AlphaError && error.code === 'rate_limited') setNotice(copy.rateLimit);
      else { setAuth('uncertain'); setNotice(copy.logoutUncertain); }
    } finally { if (op.valid()) { busy.current = false; setPending(null); } }
  }

  async function logout() {
    draft.current = null; waitingForLogout.current = true;
    invalidate(); setAuth('uncertain'); setPending('logout'); setNotice(copy.signingOut);
    // Notify peers before dispatch, including when the network never confirms logout.
    const notified = announce('logout-started');
    const op = begin();
    try {
      const session = await api.bootstrap(op.signal);
      if (!op.valid()) return;
      if (session.authenticated) {
        const result = await api.logout(session.csrf_token, op.signal);
        if (!op.valid()) return;
        if (result.authenticated) throw new AlphaError('transport_failed');
        token.current = result.csrf_token;
      } else token.current = session.csrf_token;
      waitingForLogout.current = false;
      if (notified && announce('session-changed')) { setAuth('signed_out'); setNotice(''); }
      else setAuth('unsupported');
    } catch { if (op.valid()) setNotice(copy.logoutUncertain); }
    finally { if (op.valid()) { busy.current = false; setPending(null); } }
  }

  async function run(operation: Operation) {
    if (busy.current || auth !== 'signed_in') return;
    const op = begin(); setPending(operation.kind); setFailure(null); setNotice('');
    try {
      if (!token.current) throw new AlphaError('unauthenticated');
      if (operation.kind === 'list') {
        const lessons = await api.lessons(op.signal);
        if (op.valid()) { clearLesson(); setRows(lessons); }
      } else if (operation.kind === 'open') {
        const result = await api.start(token.current, operation.lesson.resource_id, op.signal);
        if (!op.valid()) return;
        if (operation.lesson.progress_id && result.progress_id !== operation.lesson.progress_id) throw new AlphaError('transport_failed');
        const updated = await api.lessons(op.signal);
        if (!op.valid()) return;
        const lesson = updated.find(row => row.resource_id === operation.lesson.resource_id);
        if (!lesson || lesson.progress_id !== result.progress_id) throw new AlphaError('scope_denied');
        setRows(updated); commit(result.view, lesson);
      } else if (operation.kind === 'source') {
        setSourceOpen(true); setSourceFailed(false);
        const result = await api.source(operation.progress, op.signal);
        if (op.valid()) setSource(result);
      } else {
        const result = operation.kind === 'sync' ? await api.state(operation.progress, op.signal)
          : operation.write.kind === 'action' ? await api.action(token.current, operation.progress, operation.write.command, op.signal)
          : await api.ask(token.current, operation.progress, operation.write.revision, operation.write.command_id, operation.write.query, op.signal);
        if (!op.valid()) return;
        if (operation.kind === 'write') {
          const revision = operation.write.kind === 'action' ? operation.write.command.revision : operation.write.revision;
          if (result.revision <= revision) throw new AlphaError('transport_failed');
        }
        commit(result, operation.lesson, operation.kind === 'write' ? operation.write : undefined);
      }
    } catch (error) {
      if (!op.valid()) return;
      const code = error instanceof AlphaError ? error.code : 'transport_failed';
      if (['unauthenticated', 'authentication_required'].includes(code)) { expired(); return; }
      if (['scope_denied', 'session_expired', 'expired_session', 'not_found', 'progress_not_found', 'source_denied'].includes(code)) {
        clearLesson(); setRows(null); setNotice(copy.retired);
        try { const lessons = await api.lessons(op.signal); if (op.valid()) setRows(lessons); }
        catch (refreshError) {
          if (!op.valid()) return;
          if (refreshError instanceof AlphaError && ['unauthenticated', 'authentication_required'].includes(refreshError.code)) expired();
          else setFailure({ message: copy.offline, retry: { kind: 'list' } });
        }
      } else if (code === 'invalid_request' && operation.kind === 'write' && operation.write.kind === 'ask') {
        setFailure({ message: copy.invalidQuestion });
      } else if (['stale_revision', 'conflicting_command', 'invalid_action'].includes(code) && 'progress' in operation) {
        setFailure({ message: copy.conflict, retry: { kind: 'sync', lesson: operation.lesson, progress: operation.progress } });
      } else {
        if (code === 'csrf_denied') {
          // A new bootstrap must reconcile authentication before retrying an uncertain write.
          const session = await api.bootstrap(op.signal).catch(() => null);
          if (!op.valid()) return;
          if (!session?.authenticated) { expired(); return; }
          token.current = session.csrf_token;
        }
        if (operation.kind === 'source') { setSource(null); setSourceFailed(true); }
        else setFailure({ message: copy.offline, retry: operation });
      }
    } finally { if (op.valid()) { busy.current = false; setPending(null); } }
  }

  function write(write: Write) {
    if (!chosen?.progress_id || !view || pending || failure?.retry) return;
    void run({ kind: 'write', lesson: chosen, progress: chosen.progress_id, write });
  }
  function action(intent: { action: 'continue' | 'hint' } | { action: 'answer'; choice: string } | { action: 'answer'; value: string }) {
    if (view) write({ kind: 'action', command: { ...intent, revision: view.revision, command_id: crypto.randomUUID() } });
  }
  function primary(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault(); if (!view) return;
    if (view.stage === 'summary') { void run({ kind: 'list' }); return; }
    if (view.stage === 'question') {
      if (view.question.answer_kind === 'numeric') { if (typed.trim()) action({ action: 'answer', value: typed }); }
      else if (selected) action({ action: 'answer', choice: selected });
    } else action({ action: 'continue' });
  }
  function submitAsk(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (view && query.trim() && !['exhausted', 'unavailable'].includes(view.help.mode))
      write({ kind: 'ask', revision: view.revision, command_id: crypto.randomUUID(), query: query.trim() });
  }

  const toolbar = auth === 'signed_in' ? <div className="alpha-container account-toolbar" data-account-toolbar>
    {chosen && <button className="alpha-secondary" disabled={pending !== null} onClick={() => void run({ kind: 'list' })}>{copy.back}</button>}
    <button className="alpha-secondary" data-account-logout onClick={() => void logout()}>{copy.signOut}</button>
  </div> : null;

  if (auth === 'signed_in' && chosen && view) return <TeachingPresentation
    lessons={null} chosen={chosen} view={view} phase={phase} pending={pending === 'source' ? 'source' : pending}
    selected={selected} typed={typed} query={query}
    failure={failure ? { message: failure.message, retry: failure.retry ? { type: failure.retry.kind } : undefined } : null}
    sourceOpen={sourceOpen} source={source} sourceFailed={sourceFailed} heading={heading} askInput={askInput}
    setSelected={setSelected} setTyped={setTyped} setQuery={setQuery} primary={primary} submitAsk={submitAsk}
    onHint={() => action({ action: 'hint' })} onChoose={() => {}} onBack={() => void run({ kind: 'list' })}
    onRetry={() => { if (failure?.retry) void run(failure.retry); }}
    onSourceToggle={() => { if (sourceOpen) { setSourceOpen(false); setSource(null); } else if (chosen.progress_id) void run({ kind: 'source', lesson: chosen, progress: chosen.progress_id }); }}
    toolbar={toolbar} showBackButton={false} primaryLabel={view.stage === 'summary' ? copy.back : undefined} modeLabel={copy.mode} privacyNote={copy.privacy}
  />;

  return <>
    <a className="alpha-skip" href="#account-main">{copy.skip}</a>
    <header className="alpha-header"><div className="alpha-container alpha-header__inner"><img width="610" height="95" src={logo} alt={copy.brand} /><span className="alpha-mode">{copy.mode}</span></div></header>
    {toolbar}
    <main className="alpha-container account-shell" id="account-main" tabIndex={-1} data-account-auth={auth}>
      <article className="alpha-card account-card">
        <h1 ref={heading} tabIndex={-1}>{auth === 'signed_in' ? copy.lessonTitle : copy.signInTitle}</h1>
        {auth === 'loading' ? <p role="status">{copy.loading}</p>
          : auth === 'checking' ? <div data-account-recheck><p role="status">{copy.rechecking}</p><button className="alpha-secondary" data-account-logout onClick={() => void logout()}>{copy.signOut}</button></div>
          : auth === 'recheck_failed' ? <><p role="alert">{copy.recheckFailed}</p><button className="alpha-primary" data-account-recheck-retry onClick={() => void recheck()}>{copy.retry}</button><button className="alpha-secondary" data-account-logout onClick={() => void logout()}>{copy.signOut}</button></>
          : auth === 'unsupported' ? <div data-account-channel-unavailable><p role="alert">{copy.channelUnavailable}</p><button className="alpha-primary" disabled={pending !== null} data-account-logout-retry onClick={() => void logout()}>{copy.retryLogout}</button></div>
          : auth === 'uncertain' ? <><p role="alert">{notice || copy.logoutUncertain}</p><button className="alpha-primary" disabled={pending !== null} data-account-logout-retry onClick={() => void logout()}>{copy.retryLogout}</button></>
          : auth === 'signed_out' ? <><p>{copy.signInBody}</p><form className="account-form" onSubmit={login}>
            <div className="alpha-field"><label htmlFor="account-user">{copy.username}</label><input id="account-user" data-account-username autoComplete="off" autoCapitalize="none" spellCheck={false} dir="ltr" maxLength={64} required value={username} disabled={pending !== null} onChange={e => setUsername(e.target.value)} /></div>
            <div className="alpha-field"><label htmlFor="account-password">{copy.password}</label><input id="account-password" data-account-password type="password" autoComplete="off" maxLength={128} required value={password} disabled={pending !== null} onChange={e => setPassword(e.target.value)} /></div>
            <button className="alpha-primary" data-account-login disabled={pending !== null}>{pending ? copy.loading : copy.signIn}</button>
          </form>{notice && <p role="alert">{notice}</p>}</>
          : <><p>{copy.lessonBody}</p>{pending && <p role="status" data-account-working>{copy.loading}</p>}{notice && <p role="status">{notice}</p>}
            {rows === null ? <p role="status">{copy.loading}</p> : rows.length === 0 ? <p data-account-empty>{copy.empty}</p>
              : <ul className="alpha-lessons" aria-busy={pending !== null}>{rows.map(row => <li className="alpha-lesson-option" key={row.resource_id} data-account-resource={row.resource_id}>
                <span className="alpha-subject">{row.subject}</span><h2>{row.title}</h2><p>{row.summary}</p>
                <p className="alpha-review" data-account-review>{reviewNote(row.review)}</p>
                <button className="alpha-secondary" data-account-open={row.resource_id} disabled={pending !== null || !!failure?.retry} onClick={() => void run({ kind: 'open', lesson: row })}>
                  {row.status === 'complete' ? copy.summary : row.status === 'saved' ? copy.resume : copy.start}
                </button>
              </li>)}</ul>}
            {failure && <><p role="alert">{failure.message}</p>{failure.retry && <button className="alpha-secondary" data-account-retry disabled={pending !== null} onClick={() => { if (failure.retry) void run(failure.retry); }}>{copy.retry}</button>}</>}
          </>}
      </article><footer className="alpha-foot">{copy.privacy}</footer>
    </main>
  </>;
}
