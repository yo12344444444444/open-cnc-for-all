import { dayKey } from '../util/time.js';
import type { Store } from '../db/store.js';

export type Clock = () => number;

/** In-memory sliding window: at most `max` hits per `windowMs` per key. */
export class SlidingWindow {
  private hits = new Map<string, number[]>();
  constructor(
    private readonly max: number,
    private readonly windowMs: number,
    private readonly now: Clock = Date.now,
  ) {}

  private recent(key: string): number[] {
    const t = this.now();
    const arr = (this.hits.get(key) ?? []).filter((x) => t - x < this.windowMs);
    this.hits.set(key, arr);
    return arr;
  }

  /** would one more hit fit? (does not record) */
  canHit(key: string): boolean {
    return this.max > 0 && this.recent(key).length < this.max;
  }

  /** record a hit if it fits; returns false when over the limit */
  tryHit(key: string): boolean {
    if (!this.canHit(key)) return false;
    this.recent(key).push(this.now());
    return true;
  }

  /** ms until the next hit fits (0 if it fits now) */
  waitMs(key: string): number {
    const arr = this.recent(key);
    if (arr.length < this.max) return 0;
    return Math.max(0, this.windowMs - (this.now() - arr[0]!));
  }
}

export interface LimitsConfig {
  userPerMin: number;
  groupDailyCap: number;
  heavyCooldownSec: number;
}

export type LimitVerdict =
  | { ok: true }
  | { ok: false; reason: 'user-rate'; warn: boolean }
  | { ok: false; reason: 'group-cap'; warn: boolean }
  | { ok: false; reason: 'cooldown'; waitSec: number; warn: boolean };

/**
 * Per-user trigger rate, per-group daily reply cap, per-group cooldown for heavy commands.
 * `warn` is true only the first time a limit is hit, so the bot complains once and then
 * goes quiet instead of spamming "slow down" messages.
 */
export class Limits {
  private users: SlidingWindow;
  private heavy = new Map<string, number>();
  private warned = new Map<string, number>();

  constructor(
    private readonly cfg: LimitsConfig,
    private readonly store: Store,
    private readonly now: Clock = Date.now,
  ) {
    this.users = new SlidingWindow(cfg.userPerMin, 60_000, now);
  }

  private once(key: string, ttlMs: number): boolean {
    const t = this.now();
    const last = this.warned.get(key);
    if (last && t - last < ttlMs) return false;
    this.warned.set(key, t);
    return true;
  }

  /** Called once per trigger, before doing any work. Records the user hit when allowed. */
  check(chatId: string, userKey: string, heavyCommand?: string): LimitVerdict {
    if (this.groupRepliesToday(chatId) >= this.cfg.groupDailyCap) {
      return { ok: false, reason: 'group-cap', warn: this.once(`cap:${chatId}:${dayKey(this.now())}`, 86_400_000) };
    }
    if (!this.users.canHit(userKey)) {
      return { ok: false, reason: 'user-rate', warn: this.once(`user:${userKey}`, 60_000) };
    }
    if (heavyCommand) {
      const key = `${chatId}:${heavyCommand}`;
      const last = this.heavy.get(key) ?? 0;
      const waitMs = last + this.cfg.heavyCooldownSec * 1000 - this.now();
      if (waitMs > 0) {
        return {
          ok: false,
          reason: 'cooldown',
          waitSec: Math.ceil(waitMs / 1000),
          warn: this.once(`cd:${key}`, this.cfg.heavyCooldownSec * 1000),
        };
      }
      this.heavy.set(key, this.now());
    }
    this.users.tryHit(userKey);
    return { ok: true };
  }

  groupRepliesToday(chatId: string): number {
    return this.store.getUsage(`replies:${chatId}`, dayKey(this.now()));
  }

  /** count a bot reply toward the group's daily cap */
  countReply(chatId: string) {
    this.store.incrUsage(`replies:${chatId}`, dayKey(this.now()));
  }
}

/**
 * Serializes sends per chat and keeps a minimum gap between bot messages in the
 * same chat, so bursts of triggers never turn into a burst of messages.
 */
export class ChatQueue {
  private tails = new Map<string, Promise<unknown>>();
  private lastSend = new Map<string, number>();
  constructor(
    private readonly minGapMs: number,
    private readonly sleep: (ms: number) => Promise<void>,
    private readonly now: Clock = Date.now,
  ) {}

  run<T>(chatId: string, fn: () => Promise<T>): Promise<T> {
    const prev = this.tails.get(chatId) ?? Promise.resolve();
    const next = prev
      .catch(() => undefined)
      .then(async () => {
        const wait = (this.lastSend.get(chatId) ?? 0) + this.minGapMs - this.now();
        if (wait > 0) await this.sleep(wait);
        try {
          return await fn();
        } finally {
          this.lastSend.set(chatId, this.now());
        }
      });
    this.tails.set(chatId, next);
    return next;
  }
}
