import { describe, expect, it } from 'vitest';
import { Store } from '../src/db/store.js';

const mk = (max = 200) => new Store(':memory:', { retentionDays: 7, maxPerGroup: max });
const msg = (i: number, ts: number, chat = 'g') => ({ id: `m${i}`, chat_id: chat, sender_id: 'a@s.whatsapp.net', sender_name: 'A', text: `t${i}`, ts });

describe('roast opt-out', () => {
  it('is remembered forever, across PN/LID and device suffixes', () => {
    const s = mk();
    s.optOut('111@lid', '972501111111@s.whatsapp.net');
    expect(s.isOptedOut('972501111111:7@s.whatsapp.net')).toBe(true);
    expect(s.isOptedOut('111@lid')).toBe(true);
    expect(s.isOptedOut('222@lid')).toBe(false);
    s.prune(Date.now() + 365 * 86_400_000); // retention never removes opt-outs
    expect(s.isOptedOut('111@lid')).toBe(true);
  });
  it('lists opted-out names for the system prompt', () => {
    const s = mk();
    s.rememberPerson('111@lid', 'דנה');
    s.optOut('111@lid');
    expect(s.optedOutNames()).toEqual(['דנה']);
  });
});

describe('privacy retention', () => {
  it('keeps max N messages per group', () => {
    const s = mk(5);
    for (let i = 0; i < 12; i++) s.saveMessage(msg(i, 1000 + i));
    const rows = s.messagesSince('g', 0);
    expect(rows.map((r) => r.id)).toEqual(['m7', 'm8', 'm9', 'm10', 'm11']);
  });
  it('auto-deletes messages older than 7 days', () => {
    const s = mk();
    const now = Date.now();
    s.saveMessage(msg(1, now - 8 * 86_400_000));
    s.saveMessage(msg(2, now - 1000));
    s.prune(now);
    expect(s.messagesSince('g', 0).map((r) => r.id)).toEqual(['m2']);
  });
  it('/forget wipes one group only', () => {
    const s = mk();
    s.saveMessage(msg(1, 1000, 'g1'));
    s.saveMessage(msg(2, 1000, 'g2'));
    s.setSummary('g1', 'jokes', 1);
    s.forgetGroup('g1');
    expect(s.messagesSince('g1', 0)).toHaveLength(0);
    expect(s.group('g1').summary).toBe('');
    expect(s.messagesSince('g2', 0)).toHaveLength(1);
  });
});

describe('scores', () => {
  it('accumulates per group', () => {
    const s = mk();
    s.addPoint('g', 'a@lid', 'A');
    s.addPoint('g', 'a@lid', 'A');
    s.addPoint('g', 'b@lid', 'B');
    s.addPoint('g2', 'b@lid', 'B');
    expect(s.leaderboard('g')).toEqual([{ name: 'A', points: 2 }, { name: 'B', points: 1 }]);
  });
});
