import type { Logger } from 'pino';
import type { Store } from '../db/store.js';
import { SlidingWindow, type Clock } from '../core/limits.js';
import { dayKey, sleep as realSleep } from '../util/time.js';
import { RateLimitError, TiredError, type LLMProvider, type LLMRequest, type LLMResult } from './LLMProvider.js';

export interface ModelTier {
  model: string;
  rpm: number;
  rpd: number;
}

/**
 * Wraps a provider with free-tier protection:
 *  - counts requests per minute (memory) and per day (SQLite, survives restarts)
 *  - never calls a model whose budget is spent → falls to the next tier (Flash → Flash-Lite)
 *  - on 429: back off and retry once, then mark the tier exhausted and fall through
 *  - when every tier is spent: TiredError (the bot answers "I'm tired, come back tomorrow 😴")
 */
export class ManagedLLM {
  private windows = new Map<string, SlidingWindow>();
  /** tier -> unix ms until which we don't try it again */
  private benched = new Map<string, number>();

  constructor(
    readonly provider: LLMProvider,
    readonly tiers: ModelTier[],
    private readonly store: Store,
    private readonly log: Logger,
    private readonly now: Clock = Date.now,
    private readonly sleep: (ms: number) => Promise<void> = realSleep,
  ) {
    for (const t of tiers) this.windows.set(t.model, new SlidingWindow(t.rpm, 60_000, now));
  }

  private usedToday(t: ModelTier) {
    return this.store.getUsage(`llm:${t.model}`, dayKey(this.now()));
  }

  private available(t: ModelTier): boolean {
    if ((this.benched.get(t.model) ?? 0) > this.now()) return false;
    if (this.usedToday(t) >= t.rpd) return false;
    return this.windows.get(t.model)!.canHit('all');
  }

  /** true if at least one tier could take a request right now */
  hasBudget(): boolean {
    return this.tiers.some((t) => this.available(t));
  }

  /** remaining requests today across all tiers */
  remainingToday(): number {
    return this.tiers.reduce((n, t) => n + Math.max(0, t.rpd - this.usedToday(t)), 0);
  }

  private record(t: ModelTier) {
    this.windows.get(t.model)!.tryHit('all');
    this.store.incrUsage(`llm:${t.model}`, dayKey(this.now()));
  }

  async generate(req: LLMRequest): Promise<LLMResult> {
    for (const tier of this.tiers) {
      if (!this.available(tier)) continue;
      for (let attempt = 0; attempt < 2; attempt++) {
        this.record(tier);
        try {
          const started = this.now();
          const res = await this.provider.generate(req, tier.model);
          this.log.debug({ task: req.task, model: tier.model, ms: this.now() - started }, 'llm ok');
          return res;
        } catch (e) {
          if (!(e instanceof RateLimitError)) throw e;
          this.log.warn({ task: req.task, model: tier.model, attempt, daily: e.daily }, 'llm rate limited');
          if (e.daily) {
            this.benched.set(tier.model, this.now() + 3_600_000); // try again in an hour
            break;
          }
          if (attempt === 0) {
            await this.sleep(Math.min(e.retryAfterMs ?? 2000 + Math.random() * 2000, 8000));
            if (!this.available(tier)) break;
            continue;
          }
          this.benched.set(tier.model, this.now() + 60_000);
        }
      }
    }
    throw new TiredError();
  }
}
