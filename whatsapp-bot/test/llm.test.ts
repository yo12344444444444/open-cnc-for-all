import { describe, expect, it } from 'vitest';
import { Store } from '../src/db/store.js';
import { ManagedLLM } from '../src/llm/managed.js';
import { MockProvider } from '../src/llm/mock.js';
import { RateLimitError, TiredError, parseRetryAfter } from '../src/llm/LLMProvider.js';
import { quietLogger } from '../src/util/logger.js';

const setup = (tiers = [{ model: 'flash', rpm: 5, rpd: 3 }, { model: 'lite', rpm: 15, rpd: 2 }]) => {
  const p = new MockProvider();
  const slept: number[] = [];
  const llm = new ManagedLLM(p, tiers, new Store(':memory:', { retentionDays: 7, maxPerGroup: 200 }), quietLogger(), Date.now, async (ms) => { slept.push(ms); });
  return { p, llm, slept };
};
const req = { task: 'chat', system: 's', turns: [{ role: 'user' as const, parts: [{ text: 'hi' }] }] };

describe('ManagedLLM free-tier protection', () => {
  it('uses the primary model until its daily budget is spent, then the fallback, then TiredError', async () => {
    const { llm } = setup();
    const models: string[] = [];
    for (let i = 0; i < 5; i++) models.push((await llm.generate(req)).model);
    expect(models).toEqual(['flash', 'flash', 'flash', 'lite', 'lite']);
    expect(llm.hasBudget()).toBe(false);
    await expect(llm.generate(req)).rejects.toBeInstanceOf(TiredError);
  });

  it('on 429: backs off, retries once, succeeds', async () => {
    const { p, llm, slept } = setup();
    p.failWith = [new RateLimitError('429', 1500)];
    const r = await llm.generate(req);
    expect(r.model).toBe('flash');
    expect(slept).toEqual([1500]);
  });

  it('on repeated 429: falls to the next tier; when all fail → TiredError', async () => {
    const { p, llm } = setup();
    p.failWith = [new RateLimitError('429'), new RateLimitError('429')];
    expect((await llm.generate(req)).model).toBe('lite');
    const s2 = setup();
    s2.p.failWith = Array.from({ length: 4 }, () => new RateLimitError('429'));
    await expect(s2.llm.generate(req)).rejects.toBeInstanceOf(TiredError);
  });

  it('respects requests-per-minute', async () => {
    const { llm } = setup([{ model: 'flash', rpm: 2, rpd: 100 }]);
    await llm.generate(req);
    await llm.generate(req);
    await expect(llm.generate(req)).rejects.toBeInstanceOf(TiredError);
  });

  it('parses retry hints', () => {
    expect(parseRetryAfter('Please retry in 12.3s.')).toBe(12300);
    expect(parseRetryAfter('"retryDelay": "7s"')).toBe(7000);
    expect(parseRetryAfter('nope')).toBeUndefined();
  });
});
