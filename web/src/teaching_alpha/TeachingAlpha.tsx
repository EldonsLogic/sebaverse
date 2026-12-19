import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import logo from '../../public/brand/sebaverse-primary-color.svg';
import { AlphaError, api } from './api';
import type { Command, LessonSummary, Review, Source, SummaryRow, View } from './api';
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
type Summary = Extract<View, { stage: 'summary' }>['summary'];

const digits = new Intl.NumberFormat('ar-EG', { useGrouping: false });
const notation = /([0-9٠-٩]+(?:\s*[+−=÷×/٫]\s*[0-9٠-٩]+)+)/g;
const fraction = /^([0-9٠-٩]+)\/([0-9٠-٩]+)$/;

function MathText({ value }: { value: string }) {
  return value.split(notation).map((part, index) => {
    if (index % 2 === 0) return part;
    const terms = part.split(/\s*([+−=÷×])\s*/);
    if (terms.length === 1) return <bdi dir="ltr" key={index}>{part}</bdi>;
    return (
      <bdi dir="rtl" className="alpha-math" key={index}>
        {terms.map((term, position) => <bdi dir="ltr" key={position}>{term}</bdi>)}
      </bdi>
    );
  });
}

function choiceName(label: string) {
  const match = fraction.exec(label);
  return match ? copy.fraction(match[1], match[2]) : label;
}

function FractionIllustration() {
  return (
    <aside className="alpha-art">
      <div className="alpha-art__strips" aria-hidden="true">
        <div className="alpha-strip" data-band="blue"><span /><span /><span /><span /><span /></div>
        <div className="alpha-strip" data-band="orange"><span /><span /><span /><span /><span /></div>
      </div>
      <h2>{copy.fractionTitle}</h2>
      <p>{copy.fractionBody}</p>
    </aside>
  );
}

function reviewNote(review: Review) {
  if (review.educator_reviewed && review.native_speaker_reviewed) return copy.reviewBoth;
  if (review.educator_reviewed) return copy.reviewEducatorOnly;
  if (review.native_speaker_reviewed) return copy.reviewNativeOnly;
  return review.ai_reviewed ? copy.reviewAiOnly : copy.reviewNone;
}

function LessonPicker({ lessons, disabled, onChoose }: {
  lessons: LessonSummary[]; disabled: boolean; onChoose: (lesson: LessonSummary) => void;
}) {
  return (
    <ul className="alpha-lessons">
      {lessons.map((lesson) => (
        <li className="alpha-lesson-option" key={lesson.id}>
          <span className="alpha-subject">{lesson.subject}</span>
          <h2>{lesson.title}</h2>
          <p>{lesson.summary}</p>
          <p className="alpha-review" data-alpha-review>{reviewNote(lesson.review)}</p>
          <button type="button" className="alpha-secondary" data-alpha-lesson={lesson.id}
            aria-label={`${copy.chooseLesson}: ${lesson.title}`} disabled={disabled}
            onClick={() => onChoose(lesson)}>
            {copy.chooseLesson}
          </button>
        </li>
      ))}
    </ul>
  );
}

function Outcome({ correct, id }: { correct: boolean; id?: string }) {
  return <span className="alpha-outcome" id={id} data-correct={correct}>{correct ? copy.correct : copy.incorrect}</span>;
}

function stageLabel(view: View | null, chosen: LessonSummary | null) {
  if (!view) return chosen ? copy.introStage : copy.pickerStage;
  if (view.stage === 'explanation') return copy.explanationStage;
  if (view.stage === 'question') {
    const { phase } = view.question;
    return phase === 'guided' ? copy.guidedStage : phase === 'transfer' ? copy.transferStage
      : phase === 'reason' ? copy.reasonStage : copy.practiceStage;
  }
  if (view.stage === 'feedback') return copy.feedbackStage;
  return copy.summaryStage;
}

const rowTitles: Record<SummaryRow, string> = {
  first: copy.firstAttempt,
  transfer: copy.transferAttempt,
  practice: copy.practiceAttempt,
  reason: copy.reasonAttempt,
};

function Recap({ summary }: { summary: Summary }) {
  // Rows follow the validated support map, which the client accepts only in server row order.
  const rows = Object.keys(summary.support) as SummaryRow[];
  return (
    <dl className="alpha-recap">
      {rows.map((row) => {
        const attempt = summary[row];
        const support = summary.support[row];
        if (!attempt || !support) return null;
        return (
          <div key={row} {...{ [`data-alpha-${row}`]: '' }} data-assisted={attempt.assisted} data-correct={attempt.correct}
            data-support={support}>
            <dt>{row === 'practice' && summary.transfer ? copy.predictionAttempt : rowTitles[row]}</dt>
            <dd><Outcome correct={attempt.correct} /><span data-alpha-support>{copy.support[support]}</span></dd>
          </div>
        );
      })}
    </dl>
  );
}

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

  const question = view?.stage === 'question' ? view.question : null;
  const feedback = view?.stage === 'feedback' ? view.feedback : null;
  const summary = view?.stage === 'summary' ? view.summary : null;
  const art = view ? view.lesson.art : chosen?.art ?? null;
  const showFigure = (stage === 'intro' || stage === 'explanation') && art === 'fractions';
  const primaryLabel = !view ? copy.start
    : view.stage === 'explanation' ? copy.startPractice
    : view.stage === 'question' ? copy.answer
    : view.stage === 'feedback' ? view.feedback.has_next ? copy.nextQuestion : copy.viewSummary
    : copy.reset;
  const controlsLocked = pending !== null || !!failure?.retry;
  const askDisabled = controlsLocked || !view || view.help.mode === 'exhausted' || view.help.mode === 'unavailable';
  const questionHelp = view?.stage === 'question';
  const primaryDisabled = controlsLocked || (question !== null
    && (question.answer_kind === 'numeric' ? !typed.trim() : !selected));
  const headingText = view?.title ?? chosen?.intro_title ?? copy.pickerTitle;
  const lede = view ? view.body : chosen ? chosen.intro_body : copy.pickerBody;
  const backButton = (
    <button type="button" className="alpha-secondary" data-alpha-picker disabled={controlsLocked}
      onClick={() => {
        if (controlsLocked) return;
        void run({ type: 'navigate', screen: 'picker' });
      }}>
      {copy.backToLessons}
    </button>
  );
  const sourceAvailable = view?.source_available === true;
  const showAsk = view !== null && (view.stage === 'explanation' || (view.stage === 'question' && view.question.phase === 'guided'));

  return (
    <>
      <a className="alpha-skip" href="#alpha-main">{copy.skip}</a>
      <header className="alpha-header">
        <div className="alpha-container alpha-header__inner">
          <img width="610" height="95" src={logo} alt={copy.brand} />
          <span className="alpha-mode">{copy.mode}</span>
        </div>
      </header>

      <main className="alpha-container alpha-main" id="alpha-main" tabIndex={-1}
        data-alpha-stage={stage} data-alpha-phase={phase ?? undefined}
        data-alpha-lesson-id={view?.lesson.id ?? chosen?.id}>
        <div className="alpha-lesson">
          <div className="alpha-context">
            <span aria-label={copy.stageLabel + '، ' + stageLabel(view, chosen)}>{stageLabel(view, chosen)}</span>
            {view && <span>{view.lesson.title}</span>}
          </div>

          <article className="alpha-card" aria-labelledby="alpha-heading">
            {feedback && <Outcome id="alpha-outcome" correct={feedback.correct} />}
            <h1 id="alpha-heading" ref={heading} tabIndex={-1} aria-describedby={feedback ? 'alpha-outcome' : undefined}>
              {headingText}
            </h1>
            {lede && <p className="alpha-lede"><MathText value={lede} /></p>}
            {stage === 'picker' ? (
              <div className="alpha-flow">
                {lessons && <LessonPicker lessons={lessons} disabled={controlsLocked} onChoose={(lesson) => {
                  if (controlsLocked) return;
                  void run({ type: 'navigate', screen: 'intro', lesson });
                }} />}
              </div>
            ) : question ? (
              <form className="alpha-flow" onSubmit={primary}>
                <fieldset className="alpha-choices" disabled={controlsLocked}>
                  <legend><MathText value={question.prompt} /></legend>
                  {question.answer_kind === 'numeric' ? (
                    <div className="alpha-field">
                      <label htmlFor="alpha-answer-input">{question.input.label}</label>
                      <input id="alpha-answer-input" data-alpha-answer-input type="text" inputMode="decimal" dir="ltr"
                        maxLength={question.input.max_length} autoComplete="off" spellCheck={false}
                        value={typed} onChange={(event) => setTyped(event.target.value)} />
                    </div>
                  ) : (
                  <div className="alpha-options" data-count={question.choices.length} data-phase={question.phase}>
                    {question.choices.map(({ id, label }) => (
                      <label className="alpha-choice" key={id}>
                        <input type="radio" name="alpha-choice" value={id} aria-label={choiceName(label)} checked={selected === id}
                          onChange={() => setSelected(id)} />
                        <span><MathText value={label} /></span>
                      </label>
                    ))}
                  </div>
                  )}
                </fieldset>
                {(question.hint_allowed || question.hint_used) && (
                  <div className="alpha-hint">
                    <button type="button" className="alpha-secondary" data-alpha-hint
                      aria-controls="alpha-hint-text" aria-expanded={question.hint_used}
                      aria-disabled={!question.hint_allowed || controlsLocked}
                      onClick={() => { if (!controlsLocked && question.hint_allowed) action({ action: 'hint' }); }}>
                      {!question.hint_allowed ? (question.hint_limit > 1 ? copy.hintsAllShown : copy.hintShown) : question.hint_used ? copy.hintAnother : copy.hint}
                    </button>
                    {question.hints.length > 0 && question.hint_limit > 1 && (
                      <span className="alpha-hint-progress" data-alpha-hint-progress>
                        {copy.hintProgress(digits.format(question.hints.length), digits.format(question.hint_limit))}
                      </span>
                    )}
                    <div id="alpha-hint-text" role="status">
                      {question.hints.map((hint, index) => <p key={index}><MathText value={hint} /></p>)}
                    </div>
                  </div>
                )}
                <button type="submit" className="alpha-primary" data-alpha-primary disabled={primaryDisabled}>
                  {primaryLabel}
                </button>
              </form>
            ) : (
              <div className="alpha-flow">
                {feedback && (
                  <>
                    <p className="alpha-chosen">
                      {feedback.answer_kind === 'choice' ? copy.chosen : copy.submitted}{' '}
                      {feedback.answer_kind === 'numeric' ? <bdi dir="ltr">{feedback.chosen_label}</bdi> : <MathText value={feedback.chosen_label} />}
                    </p>
                    <p className="alpha-feedback" data-alpha-feedback><MathText value={feedback.text} /></p>
                  </>
                )}
                {summary && (
                  <>
                    <Recap summary={summary} />
                    <p className="alpha-note">{summary.note}</p>
                  </>
                )}
                <div className="alpha-actions">
                  <button type="button" className="alpha-primary" data-alpha-primary
                    disabled={primaryDisabled} onClick={() => primary()}>{primaryLabel}</button>
                  {(stage === 'intro' || stage === 'summary') && backButton}
                </div>
              </div>
            )}
            {showAsk && (
              <section className="alpha-ask" aria-labelledby="alpha-ask-heading" data-alpha-ask data-alpha-help-mode={view.help.mode} data-alpha-help-remaining={view.help.remaining_hints}>
                <h2 id="alpha-ask-heading" className="alpha-ask__heading">{questionHelp ? copy.askQuestionTitle : copy.askTitle}</h2>
                <p id="alpha-ask-notice" className="alpha-ask__notice" data-alpha-ask-notice>
                  {view.stage === 'question' && view.question.phase === 'guided' ? copy.askQuestionNotice : copy.askNotice}
                </p>
                {questionHelp && view.help.mode !== 'unavailable' && <p className="alpha-ask__notice" data-alpha-help-count-label>
                  {copy.askRemaining} <bdi>{digits.format(view.help.remaining_hints)}</bdi>
                </p>}
                {(view.help.mode === 'exhausted' || view.help.mode === 'unavailable') && (
                  <p id="alpha-help-status" className="alpha-ask__notice" role="status">
                    {view.help.mode === 'exhausted' ? copy.askExhausted : copy.askUnavailable}
                  </p>
                )}
                {view.help.suggestions.length > 0 && (
                  <div className="alpha-ask__suggestions" role="group" aria-label={copy.askSuggestions}>
                    <p className="alpha-ask__label">{copy.askSuggestions}</p>
                    {view.help.suggestions.map((suggestion) => (
                      <button key={suggestion} type="button" className="alpha-secondary alpha-ask__suggestion"
                        data-alpha-ask-suggestion aria-label={copy.askSuggestionLabel(suggestion)} disabled={askDisabled}
                        onClick={() => { if (!askDisabled) { setQuery(suggestion); askInput.current?.focus(); } }}>
                        <MathText value={suggestion} />
                      </button>
                    ))}
                  </div>
                )}
                <form className="alpha-ask__form" onSubmit={submitAsk}>
                  <label className="alpha-ask__label" htmlFor="alpha-ask-input">{questionHelp ? copy.askQuestionLabel : copy.askLabel}</label>
                  <div className="alpha-ask__row">
                    <input id="alpha-ask-input" className="alpha-ask__input" data-alpha-ask-input
                      ref={askInput} type="text" maxLength={300} autoComplete="off" disabled={askDisabled}
                      aria-describedby={view.help.mode === 'exhausted' || view.help.mode === 'unavailable' ? 'alpha-ask-notice alpha-help-status' : 'alpha-ask-notice'}
                      placeholder={questionHelp ? copy.askQuestionLabel : copy.askPlaceholder} value={query} onChange={(event) => setQuery(event.target.value)} />
                    <button type="submit" className="alpha-secondary alpha-ask__submit" data-alpha-ask-submit
                      disabled={askDisabled || !query.trim()}>
                      {copy.askSubmit}
                    </button>
                  </div>
                </form>
                <div className="alpha-ask__reply-region" aria-live="polite" data-alpha-ask-reply-region>
                  {view.tutor_reply && (
                    <div className="alpha-ask__reply" data-alpha-ask-reply data-kind={view.tutor_reply.kind}>
                      <span className="alpha-ask__badge" data-alpha-ask-kind={view.tutor_reply.kind}>
                        {copy.askKind[view.tutor_reply.kind]}
                      </span>
                      <p className="alpha-ask__text" data-alpha-ask-text>
                        <MathText value={view.tutor_reply.text} />
                      </p>
                      {view.tutor_reply.citations.length > 0 && (
                        <ul className="alpha-ask__citations" data-alpha-ask-citations>
                          {view.tutor_reply.citations.map((citation, index) => (
                            <li key={`${citation.material_id}-${citation.anchor}-${index}`} className="alpha-ask__citation">
                              <span className="alpha-ask__citation-meta">
                                {copy.askCitationLabel}: {citation.title} (<bdi dir="ltr">{citation.anchor}</bdi>)
                              </span>
                              <p className="alpha-ask__citation-excerpt"><MathText value={citation.excerpt} /></p>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </div>
              </section>
            )}
            {pending && pending !== 'source' && (
              <p className="alpha-status" role="status">{stage === 'picker' && !lessons ? copy.pickerLoading : copy.working}</p>
            )}
            {failure && (
              <div className="alpha-error">
                <p role="alert" data-alpha-error>{failure.message}</p>
                {failure.retry && (
                  <button type="button" className="alpha-secondary" data-alpha-retry
                    disabled={pending !== null} onClick={() => { if (failure.retry) void run(failure.retry); }}>
                    {failure.retry.type === 'sync' && view ? copy.refresh : copy.retry}
                  </button>
                )}
              </div>
            )}
          </article>
        </div>
        {(showFigure || sourceAvailable) && (
          <div className="alpha-aside">
            {showFigure && <FractionIllustration />}
            {sourceAvailable && (
              <section className="alpha-source" aria-label={copy.sourceTitle}>
                <button type="button" className="alpha-secondary alpha-source__toggle" data-alpha-source
                  aria-expanded={sourceOpen} aria-controls="alpha-source-panel" disabled={controlsLocked}
                  onClick={() => { if (sourceOpen) clearSource(); else void run({ type: 'source' }); }}>
                  {sourceOpen ? copy.sourceClose : copy.sourceOpen}
                </button>
                <div id="alpha-source-panel" hidden={!sourceOpen}>
                  {pending === 'source' && <p role="status">{copy.working}</p>}
                  {source && (
                    <>
                      <h2>{source.title}</h2>
                      <p className="alpha-source__meta">{copy.sourceProvenance} · {copy.sourceVersion} <bdi>{digits.format(source.version)}</bdi></p>
                      <p><MathText value={source.text} /></p>
                    </>
                  )}
                  {sourceFailed && <p role="alert" data-alpha-source-error>{copy.sourceError} {copy.partialSource}</p>}
                </div>
              </section>
            )}
          </div>
        )}
        <footer className="alpha-foot">{copy.privacy}</footer>
      </main>
    </>
  );
}
