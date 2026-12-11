import { describe, expect, it } from 'vitest';
import { ChatQueue, Limits, SlidingWindow } from '../src/core/limits.js';
import { Store } from '../src/db/store.js';

const clock = (start = 1_800_000_000_000) => {
  let t = start;
  const now = () => t;
  return { now, advance: (ms: number) => (t += ms) };
};
const store = () => new Store(':memory:', { retentionDays: 7, maxPerGroup: 200 });

describe('SlidingWindow', () => {
  it('allows max hits per window then frees up', () => {
    const c = clock();
    const w = new SlidingWindow(2, 60_000, c.now);
    expect(w.tryHit('u')).toBe(true);
    expect(w.tryHit('u')).toBe(true);
    expect(w.tryHit('u')).toBe(false);
    expect(w.tryHit('other')).toBe(true);
    c.advance(60_001);
    expect(w.tryHit('u')).toBe(true);
  });
});

describe('Limits', () => {
  const cfg = { userPerMin: 5, groupDailyCap: 3, heavyCooldownSec: 30 };

  it('per-user: 5 triggers/min, warns once, then silent', () => {
    const c = clock();
    const l = new Limits({ ...cfg, groupDailyCap: 100 }, store(), c.now);
    for (let i = 0; i < 5; i++) expect(l.check('g', 'u').ok).toBe(true);
    expect(l.check('g', 'u')).toEqual({ ok: false, reason: 'user-rate', warn: true });
    expect(l.check('g', 'u')).toEqual({ ok: false, reason: 'user-rate', warn: false });
    expect(l.check('g', 'someone-else').ok).toBe(true);
    c.advance(61_000);
    expect(l.check('g', 'u').ok).toBe(true);
  });

  it('per-group daily cap counts bot replies and resets next day', () => {
    const c = clock();
    const l = new Limits(cfg, store(), c.now);
    for (let i = 0; i < 3; i++) l.countReply('g');
    expect(l.check('g', 'u')).toMatchObject({ ok: false, reason: 'group-cap', warn: true });
    expect(l.check('g', 'u2')).toMatchObject({ ok: false, reason: 'group-cap', warn: false });
    expect(l.check('other-group', 'u').ok).toBe(true);
    c.advance(24 * 3_600_000);
    expect(l.check('g', 'u').ok).toBe(true);
  });

  it('heavy-command cooldown is per group+command', () => {
    const c = clock();
    const l = new Limits({ ...cfg, groupDailyCap: 100 }, store(), c.now);
    expect(l.check('g', 'u', 'sticker').ok).toBe(true);
    const v = l.check('g', 'u2', 'sticker');
    expect(v).toMatchObject({ ok: false, reason: 'cooldown', warn: true });
    expect(l.check('g', 'u2', 'summary').ok).toBe(true);
    expect(l.check('g2', 'u2', 'sticker').ok).toBe(true);
    c.advance(30_001);
    expect(l.check('g', 'u2', 'sticker').ok).toBe(true);
  });
});

describe('ChatQueue', () => {
  it('serializes sends per chat with a minimum gap', async () => {
    const c = clock();
    const slept: number[] = [];
    const q = new ChatQueue(2000, async (ms) => { slept.push(ms); c.advance(ms); }, c.now);
    const order: number[] = [];
    await Promise.all([1, 2, 3].map((i) => q.run('g', async () => { order.push(i); })));
    expect(order).toEqual([1, 2, 3]);
    expect(slept).toEqual([2000, 2000]);
  });
});
