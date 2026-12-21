import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { TeachingPresentation } from './TeachingPresentation';
import { AlphaError, api } from './api';
import type { Command, LessonSummary, Source, View } from './api';
import { copy } from './messages';

type Operation =
  | { type: 'sync' | 'source' }
  | { type: 'start'; lesson: string }
  | { type: 'action'; command: Command }
  | { type: 'ask'; revision: number; command_id: string; query: string }
  | { type: 'navigate'; screen: 'picker' }
  | { type: 'navigate'; screen: 'intro'; lesson: LessonSummary };
type Intent =
  | { action: 'continue' | 'hint' }
  | { action: 'answer'; choice: string }
  | { action: 'answer'; value: string };
type Failure = { message: string; retry?: Operation };
type Phase = 'guided' | 'transfer' | 'practice' | 'reason';

function failureFor(error: unknown, operation: Operation): Failure {
  const code = error instanceof AlphaError ? error.code : 'transport_failed';
  switch (code) {
    case 'session_expired':
      return { message: copy.noSession };
    case 'stale_revision':
    case 'conflicting_command':
    case 'invalid_action':
      return { message: copy.stale, retry: { type: 'sync' } };
    case 'csrf_denied':
      return { message: copy.retrySession, retry: operation };
    case 'service_unavailable':
    case 'transport_failed':
      return { message: copy.offline, retry: operation };
    case 'session_limit':
    case 'action_limit':
      return { message: copy.capacity };
    case 'invalid_origin':
    case 'invalid_host':
    case 'scope_denied':
      return { message: copy.denied };
    default:
      return { message: copy.genericError };
  }
}

export function TeachingAlpha() {
  const [lessons, setLessons] = useState<LessonSummary[] | null>(null);
  const [chosen, setChosen] = useState<LessonSummary | null>(null);
  const [view, setView] = useState<View | null>(null);
  const [phase, setPhase] = useState<Phase | null>(null);
  const [pending, setPending] = useState<Operation['type'] | null>(null);
  const [selected, setSelected] = useState('');
  const [typed, setTyped] = useState('');
  const [query, setQuery] = useState('');
  const [failure, setFailure] = useState<Failure | null>(null);
  const [sourceOpen, setSourceOpen] = useState(false);
  const [source, setSource] = useState<Source | null>(null);
  const [sourceFailed, setSourceFailed] = useState(false);
  const occupied = useRef(false);
  const csrf = useRef<string | null>(null);
  const catalog = useRef<LessonSummary[] | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const askInput = useRef<HTMLInputElement>(null);
  const stage = view?.stage ?? (chosen ? 'intro' : 'picker');
  const priorStage = useRef(stage);

  useEffect(() => {
    if (priorStage.current !== stage) {
      heading.current?.focus();
      priorStage.current = stage;
    }
  }, [stage]);

  useEffect(() => {
    void run({ type: 'sync' });
  }, []);

  function clearSource() {
    setSourceOpen(false);
    setSource(null);
    setSourceFailed(false);
  }

  function lessonFor(id: string) {
    return catalog.current?.find((lesson) => lesson.id === id) ?? null;
  }

  function leave(to: 'intro' | 'picker', lesson?: LessonSummary | null) {
    setChosen(to === 'picker' ? null : lesson !== undefined ? lesson : view ? lessonFor(view.lesson.id) : chosen);
    setView(null);
    setPhase(null);
    setSelected('');
    setTyped('');
    setQuery('');
    clearSource();
  }

  function commit(next: View, refreshed = false) {
    const nextPhase = next.stage === 'question' ? next.question.phase
      : next.stage === 'feedback' ? phase ?? (next.source_available ? 'guided' : null) : null;
    if (refreshed || next.stage !== view?.stage || nextPhase !== phase) {
      setSelected('');
      setTyped('');
      setQuery('');
      clearSource();
    }
    setPhase(nextPhase);
    setView(next);
  }

  async function run(operation: Operation) {
    if (occupied.current) return;
    occupied.current = true;
    setPending(operation.type);
    setFailure(null);
    try {
      if (operation.type === 'source') {
        setSourceOpen(true);
        setSourceFailed(false);
        setSource(await api.source());
        return;
      }
      if (operation.type === 'sync' && !catalog.current) {
        catalog.current = await api.lessons();
        setLessons(catalog.current);
      }
      if (!csrf.current || operation.type === 'sync') {
        csrf.current = (await api.bootstrap()).csrf_token;
      }
      switch (operation.type) {
        case 'sync': {
          const stateView = await api.state();
          if (stateView.stage === 'picker') leave('picker');
          else if (stateView.stage === 'intro') leave('intro', lessonFor(stateView.lesson.id));
          else commit(stateView, true);
          break;
        }
        case 'start':
          commit(await api.start(csrf.current, operation.lesson));
          break;
        case 'navigate': {
          const nav = await api.navigate(
            csrf.current,
            operation.screen,
            operation.screen === 'intro' ? operation.lesson.id : undefined,
          );
          if (operation.screen === 'picker') {
            if (nav.stage !== 'picker') throw new AlphaError('transport_failed');
            leave('picker');
          } else {
            if (nav.stage !== 'intro' || nav.lesson.id !== operation.lesson.id) throw new AlphaError('transport_failed');
            leave('intro', operation.lesson);
          }
          break;
        }
        case 'action': {
          const response = await api.action(csrf.current, operation.command);
          if (response.revision <= operation.command.revision) throw new AlphaError('transport_failed');
          commit(response);
          break;
        }
        case 'ask': {
          const response = await api.ask(csrf.current, operation.revision, operation.command_id, operation.query);
          if (response.revision <= operation.revision) throw new AlphaError('transport_failed');
          setQuery('');
          commit(response);
          break;
        }
      }
    } catch (error) {
      if (operation.type === 'source') {
        setSource(null);
        setSourceFailed(true);
      } else if (error instanceof AlphaError && error.code === 'session_expired') {
        leave('intro');
        if (view || operation.type !== 'sync') setFailure(failureFor(error, operation));
      } else {
        if (error instanceof AlphaError && error.code === 'csrf_denied') csrf.current = null;
        setFailure(failureFor(error, operation));
      }
    } finally {
      occupied.current = false;
      setPending(null);
    }
  }

  function action(intent: Intent) {
    if (!view || pending || failure?.retry) return;
    void run({
      type: 'action',
      command: { ...intent, revision: view.revision, command_id: crypto.randomUUID() },
    });
  }

  function primary(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    switch (view?.stage) {
      case undefined:
        if (chosen) void run({ type: 'start', lesson: chosen.id });
        break;
      case 'summary': {
        // Navigate to intro via server so reload agrees while keeping the session's answered-items set.
        const target = lessonFor(view.lesson.id) ?? chosen;
        if (target) void run({ type: 'navigate', screen: 'intro', lesson: target });
        break;
      }
      case 'question':
        if (view.question.answer_kind === 'numeric') {
          if (typed.trim()) action({ action: 'answer', value: typed });
        } else if (selected) action({ action: 'answer', choice: selected });
        break;
      default:
        action({ action: 'continue' });
    }
  }

  function submitAsk(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = query.trim();
    if (!view || controlsLocked || !trimmed
      || view.help.mode === 'exhausted' || view.help.mode === 'unavailable') return;
    void run({
      type: 'ask',
      revision: view.revision,
      command_id: crypto.randomUUID(),
      query: trimmed,
    });
  }

  const controlsLocked = pending !== null || !!failure?.retry;

  return (
    <TeachingPresentation
      lessons={lessons} chosen={chosen} view={view} phase={phase} pending={pending}
      selected={selected} typed={typed} query={query} failure={failure}
      sourceOpen={sourceOpen} source={source} sourceFailed={sourceFailed}
      heading={heading} askInput={askInput} setSelected={setSelected} setTyped={setTyped}
      setQuery={setQuery} primary={primary} submitAsk={submitAsk}
      onHint={() => action({ action: 'hint' })}
      onChoose={(lesson) => { void run({ type: 'navigate', screen: 'intro', lesson }); }}
      onBack={() => { void run({ type: 'navigate', screen: 'picker' }); }}
      onRetry={() => { if (failure?.retry) void run(failure.retry); }}
      onSourceToggle={() => { if (sourceOpen) clearSource(); else void run({ type: 'source' }); }}
    />
  );
}
