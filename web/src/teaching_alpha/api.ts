type Choice = { id: string; label: string };
type Question = {
  phase: 'guided' | 'practice';
  prompt: string;
  choices: Choice[];
  hint_allowed: boolean;
  hint_used: boolean;
  hint: string | null;
};
type Attempt = { correct: boolean; assisted: boolean };
type Feedback = { correct: boolean; text: string; chosen_label: string };
type Summary = { first: Attempt; practice: Attempt; note: string };
type CommonView = {
  revision: number;
  lesson_title: string;
  title: string;
  body: string | null;
  source_available: boolean;
};
export type View = CommonView & (
  | { stage: 'explanation'; question: null; feedback: null; summary: null }
  | { stage: 'question'; question: Question; feedback: null; summary: null }
  | { stage: 'feedback'; question: null; feedback: Feedback; summary: null }
  | { stage: 'summary'; question: null; feedback: null; summary: Summary }
);
export type Source = { title: string; text: string; version: number; provenance: 'original-authored' };
export type Command = { revision: number; command_id: string } & (
  | { action: 'continue' | 'hint' }
  | { action: 'answer'; choice: string }
);

export const errorCodes = [
  'invalid_request', 'invalid_host', 'invalid_origin', 'csrf_denied', 'scope_denied',
  'source_denied', 'stale_revision', 'conflicting_command', 'invalid_action',
  'session_expired', 'body_too_large', 'session_limit', 'action_limit',
  'source_unavailable', 'service_unavailable', 'transport_failed',
] as const;
type ErrorCode = typeof errorCodes[number];

export class AlphaError extends Error {
  readonly code: ErrorCode;

  constructor(code: ErrorCode) {
    super(code);
    this.code = code;
  }
}

function hasFields(value: unknown, fields: readonly string[]): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    && Object.keys(value).length === fields.length
    && fields.every((field) => Object.hasOwn(value, field));
}

function text(value: unknown, limit = 2000): value is string {
  return typeof value === 'string' && value.length > 0 && value.length <= limit;
}

function integer(value: unknown, minimum: number, maximum: number): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= minimum && value <= maximum;
}

function isChoice(value: unknown): value is Choice {
  return hasFields(value, ['id', 'label'])
    && typeof value.id === 'string' && /^[abc]$/.test(value.id) && text(value.label, 120);
}

function isQuestion(value: unknown): value is Question {
  if (!hasFields(value, ['phase', 'prompt', 'choices', 'hint_allowed', 'hint_used', 'hint'])) return false;
  const { phase, prompt, choices, hint_allowed, hint_used, hint } = value;
  return (phase === 'guided' || phase === 'practice') && text(prompt)
    && Array.isArray(choices) && choices.length === 3 && choices.every(isChoice)
    && new Set(choices.map(({ id }) => id)).size === choices.length
    && typeof hint_allowed === 'boolean' && typeof hint_used === 'boolean'
    && (hint_used ? phase === 'guided' && text(hint) : hint === null)
    && (phase === 'guided' || !hint_allowed);
}

function isAttempt(value: unknown): value is Attempt {
  return hasFields(value, ['correct', 'assisted'])
    && typeof value.correct === 'boolean' && typeof value.assisted === 'boolean';
}

function isFeedback(value: unknown): value is Feedback {
  return hasFields(value, ['correct', 'text', 'chosen_label'])
    && typeof value.correct === 'boolean' && text(value.text) && text(value.chosen_label, 120);
}

function isSummary(value: unknown): value is Summary {
  return hasFields(value, ['first', 'practice', 'note'])
    && isAttempt(value.first) && isAttempt(value.practice) && text(value.note);
}

function isView(value: unknown): value is View {
  if (!hasFields(value, [
    'stage', 'revision', 'lesson_title', 'title', 'body', 'source_available', 'question', 'feedback', 'summary',
  ])) return false;
  const { stage, revision, lesson_title, title, body, source_available, question, feedback, summary } = value;
  if (!integer(revision, 0, Number.MAX_SAFE_INTEGER) || !text(lesson_title, 120) || !text(title, 120)
    || !(body === null || text(body)) || typeof source_available !== 'boolean') return false;
  switch (stage) {
    case 'explanation': return question === null && feedback === null && summary === null;
    case 'question': return isQuestion(question) && feedback === null && summary === null
      && (question.phase === 'guided' || !source_available);
    case 'feedback': return question === null && isFeedback(feedback) && summary === null;
    case 'summary': return question === null && feedback === null && isSummary(summary);
    default: return false;
  }
}

const origin = 'http://127.0.0.1:5175';
const maxReplyBytes = 16_384;
type Endpoint = 'bootstrap' | 'state' | 'source' | 'start' | 'action' | 'reset';

async function request<T>(
  endpoint: Endpoint, validate: (value: unknown) => value is T,
  options?: { csrf: string; body: Command | Record<string, never> },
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
  state: () => request('state', isView),
  source: () => request('source', (value): value is Source =>
    hasFields(value, ['title', 'text', 'version', 'provenance'])
    && text(value.title, 120) && text(value.text)
    && integer(value.version, 1, 2 ** 31 - 1) && value.provenance === 'original-authored'),
  start: (csrf: string) => request('start', isView, { csrf, body: {} }),
  action: (csrf: string, command: Command) => request('action', isView, { csrf, body: command }),
  reset: (csrf: string) => request('reset', (value): value is { reset: true } =>
    hasFields(value, ['reset']) && value.reset === true, { csrf, body: {} }),
};
