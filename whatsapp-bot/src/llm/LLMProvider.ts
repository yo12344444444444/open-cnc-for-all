export type Part = { text: string } | { media: { mimeType: string; data: Buffer } };

export interface Turn {
  role: 'user' | 'model';
  parts: Part[];
}

export interface LLMRequest {
  /** what this call is for — used for logs, usage stats and the offline mock */
  task: string;
  system: string;
  turns: Turn[];
  /** ask for a JSON object back */
  json?: boolean;
  temperature?: number;
  maxOutputTokens?: number;
}

export interface LLMResult {
  text: string;
  model: string;
  /** the provider's safety filter blocked the answer; `text` is a canned refusal */
  blocked?: boolean;
}

/** One backend (Gemini, Groq, Claude, mock). Swap with LLM_PROVIDER in .env. */
export interface LLMProvider {
  readonly name: string;
  /** can it take images / audio inline? */
  readonly supportsImages: boolean;
  readonly supportsAudio: boolean;
  generate(req: LLMRequest, model: string): Promise<LLMResult>;
}

/** HTTP 429 / quota exhausted at the provider. */
export class RateLimitError extends Error {
  constructor(
    message: string,
    readonly retryAfterMs?: number,
    readonly daily = false,
  ) {
    super(message);
    this.name = 'RateLimitError';
  }
}

/** Our own free-tier budget is spent (or the provider kept saying 429). Reply with the tired message. */
export class TiredError extends Error {
  constructor(message = 'LLM budget exhausted') {
    super(message);
    this.name = 'TiredError';
  }
}

/**
 * The provider refused to answer (safety filter / blocked prompt / recitation).
 * Not a budget problem: the caller answers with a canned in-character refusal.
 */
export class BlockedError extends Error {
  constructor(readonly reason = 'blocked') {
    super(`LLM response blocked (${reason})`);
    this.name = 'BlockedError';
  }
}

/**
 * This model can't be used right now (404 unknown model, 403 no access, 5xx outage).
 * The budget manager skips to the next tier instead of failing the whole request.
 */
export class ModelUnavailableError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = 'ModelUnavailableError';
  }
}

/** Parse "retry in 12s" / "retryDelay": "12s" hints from provider errors. */
export function parseRetryAfter(msg: string): number | undefined {
  const m = /retry(?:Delay)?["\s:]*(?:in\s*)?"?(\d+(?:\.\d+)?)\s*s/i.exec(msg);
  return m ? Math.ceil(Number(m[1]) * 1000) : undefined;
}

/** A daily-quota 429 (or a model with no free quota at all: "limit: 0") — retrying soon is pointless. */
export function looksDaily(msg: string): boolean {
  return /per ?day|perday|daily|RequestsPerDay|\blimit:\s*0\b/i.test(msg);
}
