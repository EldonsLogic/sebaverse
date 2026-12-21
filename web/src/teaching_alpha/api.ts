type Choice = { id: string; label: string };
type NumericInput = { label: string; max_length: number };
type QuestionBase = {
  phase: 'guided' | 'transfer' | 'practice' | 'reason';
  prompt: string;
  hint_allowed: boolean;
  hint_limit: number;
  hints: string[];
  hint_used: boolean;
};
export type Question = QuestionBase & (
  | { answer_kind: 'choice'; choices: Choice[]; input: null }
  | { answer_kind: 'numeric'; choices: null; input: NumericInput }
);
export type LessonRef = { id: string; title: string; subject: string; art: string | null };
export type Review = {
  status: string;
  ai_reviewed: boolean;
  educator_reviewed: boolean;
  native_speaker_reviewed: boolean;
};
export type LessonSummary = {
  id: string;
  title: string;
  subject: string;
  summary: string;
  intro_title: string;
  intro_body: string;
  art: string | null;
  review: Review;
};
type Attempt = { correct: boolean; assisted: boolean };
type Feedback = {
  correct: boolean; text: string; chosen_label: string; answer_kind: 'choice' | 'numeric'; has_next: boolean;
};
export type TutorCitation = {
  material_id: string;
  material_version: number;
  anchor: string;
  title: string;
  excerpt: string;
};
export type TutorReply = {
  kind: 'grounded_answer' | 'guided_step' | 'unsupported_boundary';
  responder_mode: 'scripted_offline';
  text: string;
  citations: TutorCitation[];
};
export const supportKinds = ['hint', 'tutor_question', 'hint_and_tutor', 'after_explanation', 'fresh_unassisted'] as const;
export type SupportKind = typeof supportKinds[number];
export type SummaryRow = 'first' | 'transfer' | 'practice' | 'reason';
type Summary = {
  first: Attempt; transfer?: Attempt; practice: Attempt; reason?: Attempt; note: string;
  support: Partial<Record<SummaryRow, SupportKind>>;
};
export type Help = {
  mode: 'explanation' | 'hint' | 'exhausted' | 'unavailable';
  remaining_hints: number;
  suggestions: string[];
};
type CommonView = {
  help: Help;
  revision: number;
  lesson: LessonRef;
  lesson_title: string;
  title: string;
  body: string | null;
  source_available: boolean;
  tutor_reply: TutorReply | null;
};
export type View = CommonView & (
  | { stage: 'explanation'; question: null; feedback: null; summary: null }
  | { stage: 'question'; question: Question; feedback: null; summary: null }
  | { stage: 'feedback'; question: null; feedback: Feedback; summary: null }
  | { stage: 'summary'; question: null; feedback: null; summary: Summary }
);
export type NavState =
  | { stage: 'picker'; lesson: null }
  | { stage: 'intro'; lesson: LessonRef };
export type StateView = View | NavState;
export type Source = { title: string; text: string; version: number; provenance: 'original-authored' };
export type Command = { revision: number; command_id: string } & (
  | { action: 'continue' | 'hint' }
  | { action: 'answer'; choice: string }
  | { action: 'answer'; value: string }
);

export const errorCodes = [
  'invalid_request', 'invalid_host', 'invalid_origin', 'csrf_denied', 'scope_denied',
  'source_denied', 'stale_revision', 'conflicting_command', 'invalid_action',
  'session_expired', 'body_too_large', 'session_limit', 'action_limit',
  'source_unavailable', 'service_unavailable', 'transport_failed',
  'unauthenticated', 'authentication_required', 'invalid_credentials', 'rate_limited',
  'not_found', 'progress_not_found', 'expired_session',
] as const;
type ErrorCode = typeof errorCodes[number];

export class AlphaError extends Error {
  readonly code: ErrorCode;

  constructor(code: ErrorCode) {
    super(code);
    this.code = code;
  }
}

export function hasFields(value: unknown, fields: readonly string[]): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    && Object.keys(value).length === fields.length
    && fields.every((field) => Object.hasOwn(value, field));
}

export function text(value: unknown, limit = 2000): value is string {
  return typeof value === 'string' && value.length > 0 && value.length <= limit;
}

export function integer(value: unknown, minimum: number, maximum: number): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= minimum && value <= maximum;
}

function isChoice(value: unknown): value is Choice {
  return hasFields(value, ['id', 'label'])
    && typeof value.id === 'string' && /^[abc]$/.test(value.id) && text(value.label, 120);
}

const lessonId = /^[a-z0-9-]{1,48}$/;

function isArt(value: unknown): value is string | null {
  return value === null || text(value, 64);
}

function isLessonRef(value: unknown): value is LessonRef {
  return hasFields(value, ['id', 'title', 'subject', 'art'])
    && typeof value.id === 'string' && lessonId.test(value.id)
    && text(value.title, 120) && text(value.subject, 120) && isArt(value.art);
}

function isReview(value: unknown): value is Review {
  return hasFields(value, ['status', 'ai_reviewed', 'educator_reviewed', 'native_speaker_reviewed'])
    && text(value.status, 120) && typeof value.ai_reviewed === 'boolean'
    && typeof value.educator_reviewed === 'boolean' && typeof value.native_speaker_reviewed === 'boolean';
}

export function isLessonSummary(value: unknown): value is LessonSummary {
  return hasFields(value, ['id', 'title', 'subject', 'summary', 'intro_title', 'intro_body', 'art', 'review'])
    && typeof value.id === 'string' && lessonId.test(value.id)
    && text(value.title, 120) && text(value.subject, 120) && text(value.summary)
    && text(value.intro_title, 120) && text(value.intro_body) && isArt(value.art) && isReview(value.review);
}

function isLessons(value: unknown): value is { lessons: LessonSummary[] } {
  if (!hasFields(value, ['lessons']) || !Array.isArray(value.lessons)) return false;
  const { lessons } = value;
  return lessons.length > 0 && lessons.length <= 16 && lessons.every(isLessonSummary)
    && new Set(lessons.map(({ id }) => id)).size === lessons.length;
}

function isNumericInput(value: unknown): value is NumericInput {
  return hasFields(value, ['label', 'max_length'])
    && text(value.label, 200) && integer(value.max_length, 1, 16);
}

function isQuestion(value: unknown): value is Question {
  if (!hasFields(value, [
    'phase', 'prompt', 'answer_kind', 'choices', 'input', 'hint_allowed', 'hint_limit', 'hints', 'hint_used',
  ])) return false;
  const { phase, prompt, answer_kind, choices, input, hint_allowed, hint_limit, hints, hint_used } = value;
  const answerShape = answer_kind === 'choice'
    ? Array.isArray(choices) && choices.length >= 2 && choices.length <= 3 && choices.every(isChoice)
      && new Set(choices.map(({ id }) => id)).size === choices.length && input === null
    : answer_kind === 'numeric' && choices === null && isNumericInput(input);
  return (phase === 'guided' || phase === 'practice'
    || ((phase === 'reason' || phase === 'transfer') && answer_kind === 'choice' && hint_limit === 0))
    && text(prompt) && answerShape
    && typeof hint_allowed === 'boolean' && typeof hint_used === 'boolean'
    && integer(hint_limit, 0, 8)
    && Array.isArray(hints) && hints.length <= 8 && hints.every((hint) => text(hint))
    && typeof hint_limit === 'number' && hints.length <= hint_limit && (!hint_allowed || phase === 'guided');
}

function isAttempt(value: unknown): value is Attempt {
  return hasFields(value, ['correct', 'assisted'])
    && typeof value.correct === 'boolean' && typeof value.assisted === 'boolean';
}

function isFeedback(value: unknown): value is Feedback {
  return hasFields(value, ['correct', 'text', 'chosen_label', 'answer_kind', 'has_next'])
    && typeof value.correct === 'boolean' && typeof value.has_next === 'boolean' && text(value.text) && text(value.chosen_label, 120)
    && (value.answer_kind === 'choice' || value.answer_kind === 'numeric');
}

// AUTH-058: the only accepted row sets, in server key order. A transfer row exists only with a reason row.
const summaryRows: readonly (readonly SummaryRow[])[] = [
  ['first', 'practice'],
  ['first', 'practice', 'reason'],
  ['first', 'transfer', 'practice', 'reason'],
];

function sameOrder(value: Record<string, unknown>, fields: readonly string[]) {
  const keys = Object.keys(value);
  return keys.length === fields.length && fields.every((field, index) => keys[index] === field);
}

const assistedSupports = new Set<SupportKind>(['hint', 'tutor_question', 'hint_and_tutor']);

function isSupportKind(value: unknown): value is SupportKind {
  return supportKinds.some((kind) => kind === value);
}

function isTutorCitation(value: unknown): value is TutorCitation {
  return hasFields(value, ['material_id', 'material_version', 'anchor', 'title', 'excerpt'])
    && text(value.material_id, 64)
    && integer(value.material_version, 1, 2 ** 31 - 1)
    && text(value.anchor, 120)
    && text(value.title, 120)
    && text(value.excerpt, 2000);
}

export function isTutorReply(value: unknown): value is TutorReply {
  if (!hasFields(value, ['kind', 'responder_mode', 'text', 'citations'])) return false;
  const { kind, responder_mode, text: replyText, citations } = value;
  const validKind = kind === 'grounded_answer' || kind === 'guided_step' || kind === 'unsupported_boundary';
  if (!validKind || responder_mode !== 'scripted_offline' || !text(replyText)) return false;
  if (!Array.isArray(citations) || citations.length > 8 || !citations.every(isTutorCitation)) return false;
  if (kind === 'unsupported_boundary' && citations.length !== 0) return false;
  if (kind !== 'unsupported_boundary' && citations.length === 0) return false;
  return true;
}

function isSummary(value: unknown): value is Summary {
  const rows = summaryRows.find((candidate) => hasFields(value, [...candidate, 'note', 'support']));
  if (!rows || !hasFields(value, [...rows, 'note', 'support'])) return false;
  const { support } = value;
  return sameOrder(value, [...rows, 'note', 'support']) && rows.every((row) => isAttempt(value[row]))
    && text(value.note) && hasFields(support, rows) && sameOrder(support, rows)
    && rows.every((row) => isSupportKind(support[row])
      && assistedSupports.has(support[row]) === (value[row] as Attempt).assisted);
}

function isHelp(value: unknown, stage: unknown, question: unknown): value is Help {
  if (!hasFields(value, ['mode', 'remaining_hints', 'suggestions'])) return false;
  const { mode, remaining_hints, suggestions } = value;
  if (!integer(remaining_hints, 0, 3) || !Array.isArray(suggestions)
    || suggestions.length > 2 || !suggestions.every((suggestion) => text(suggestion, 300))
    || new Set(suggestions).size !== suggestions.length) return false;
  if (mode === 'unavailable') return remaining_hints === 0 && suggestions.length === 0;
  if (stage === 'explanation') return mode === 'explanation' && remaining_hints === 0 && suggestions.length === 2;
  if (suggestions.length !== 0) return false;
  if (stage === 'question' && isQuestion(question) && question.phase === 'guided') {
    const remaining = question.hint_limit - question.hints.length;
    return remaining_hints === remaining && question.hint_allowed === (remaining > 0)
      && (remaining > 0 ? mode === 'hint' : mode === 'exhausted');
  }
  return false;
}

export function isView(value: unknown): value is View {
  if (!hasFields(value, [
    'stage', 'revision', 'lesson', 'lesson_title', 'title', 'body', 'source_available', 'tutor_reply',
    'question', 'feedback', 'summary', 'help',
  ])) return false;
  const {
    stage, revision, lesson, lesson_title, title, body, source_available, tutor_reply, question, feedback, summary, help,
  } = value;
  if (!integer(revision, 0, Number.MAX_SAFE_INTEGER) || !isLessonRef(lesson) || !text(lesson_title, 120) || !text(title, 120)
    || !(body === null || text(body)) || typeof source_available !== 'boolean'
    || !(tutor_reply === null || isTutorReply(tutor_reply)) || !isHelp(help, stage, question)) return false;
  switch (stage) {
    case 'explanation': return question === null && feedback === null && summary === null;
    case 'question': return isQuestion(question) && feedback === null && summary === null
      && (question.phase === 'guided' || !source_available);
    case 'feedback': return question === null && isFeedback(feedback) && summary === null;
    case 'summary': return question === null && feedback === null && isSummary(summary);
    default: return false;
  }
}

function isNavState(value: unknown): value is NavState {
  if (!hasFields(value, ['stage', 'lesson'])) return false;
  if (value.stage === 'picker') return value.lesson === null;
  if (value.stage === 'intro') return isLessonRef(value.lesson);
  return false;
}

function isStateView(value: unknown): value is StateView {
  return isNavState(value) || isView(value);
}

const origin = 'http://127.0.0.1:5175';
const maxReplyBytes = 16_384;
type Endpoint = 'bootstrap' | 'lessons' | 'state' | 'source' | 'start' | 'action' | 'ask' | 'navigate' | 'reset';

async function request<T>(
  endpoint: Endpoint, validate: (value: unknown) => value is T,
  options?: {
    csrf: string;
    body: Command | { revision: number; command_id: string; query: string } | { lesson_id: string } | { screen: 'picker' } | { screen: 'intro'; lesson_id: string } | Record<string, never>;
  },
): Promise<T> {
  try {
    if (window.location.origin !== origin) throw new AlphaError('invalid_origin');
    const response = await fetch('/api/alpha/' + endpoint, {
      method: options ? 'POST' : 'GET',
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'error',
      referrerPolicy: 'no-referrer',
      headers: options ? { 'Content-Type': 'application/json', 'X-CSRFToken': options.csrf } : undefined,
      body: options ? JSON.stringify(options.body) : undefined,
      signal: AbortSignal.timeout(5000),
    });
    if (response.headers.get('Content-Type')?.split(';', 1)[0] !== 'application/json' || !response.body) {
      throw new AlphaError('transport_failed');
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8', { fatal: true });
    let size = 0;
    let wire = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maxReplyBytes) {
        void reader.cancel().catch(() => {});
        throw new AlphaError('transport_failed');
      }
      wire += decoder.decode(value, { stream: true });
    }
    wire += decoder.decode();
    const parsed: unknown = JSON.parse(wire);
    if (!response.ok) {
      if (hasFields(parsed, ['error']) && typeof parsed.error === 'string') {
        const code = errorCodes.find((known) => known === parsed.error);
        if (code) throw new AlphaError(code);
      }
      throw new AlphaError('transport_failed');
    }
    if (!validate(parsed)) throw new AlphaError('transport_failed');
    return parsed;
  } catch (cause) {
    // Browser exceptions may include transport or parser details. Keep errors bounded.
    if (cause instanceof AlphaError) throw cause;
    throw new AlphaError('transport_failed');
  }
}

export const api = {
  bootstrap: () => request('bootstrap', (value): value is { csrf_token: string } =>
    hasFields(value, ['csrf_token']) && typeof value.csrf_token === 'string' && /^[A-Za-z0-9]{64}$/.test(value.csrf_token)),
  lessons: () => request('lessons', isLessons).then(({ lessons }) => lessons),
  state: () => request('state', isStateView),
  source: () => request('source', (value): value is Source =>
    hasFields(value, ['title', 'text', 'version', 'provenance'])
    && text(value.title, 120) && text(value.text)
    && integer(value.version, 1, 2 ** 31 - 1) && value.provenance === 'original-authored'),
  start: (csrf: string, lesson: string) => request('start', isView, { csrf, body: { lesson_id: lesson } }),
  action: (csrf: string, command: Command) => request('action', isView, { csrf, body: command }),
  ask: (csrf: string, revision: number, command_id: string, query: string) =>
    request('ask', isView, { csrf, body: { revision, command_id, query } }),
  navigate: (csrf: string, screen: 'picker' | 'intro', lessonId?: string) => {
    if (screen === 'intro' && !lessonId) return Promise.reject(new AlphaError('invalid_request'));
    return request('navigate', isNavState, {
      csrf,
      body: screen === 'intro' ? { screen: 'intro', lesson_id: lessonId! } : { screen: 'picker' },
    });
  },
  reset: (csrf: string) => request('reset', (value): value is { reset: true } =>
    hasFields(value, ['reset']) && value.reset === true, { csrf, body: {} }),
};

export function isSource(value: unknown): value is Source {
  return hasFields(value, ['title', 'text', 'version', 'provenance'])
    && text(value.title, 120) && text(value.text)
    && integer(value.version, 1, 2 ** 31 - 1) && value.provenance === 'original-authored';
}
