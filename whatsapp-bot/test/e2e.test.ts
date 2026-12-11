import sharp from 'sharp';
import { beforeEach, describe, expect, it } from 'vitest';
import { Bot } from '../src/bot.js';
import { loadCommands } from '../src/commands/index.js';
import { loadConfig } from '../src/config.js';
import { Store } from '../src/db/store.js';
import { ManagedLLM } from '../src/llm/managed.js';
import { MockProvider } from '../src/llm/mock.js';
import { RateLimitError } from '../src/llm/LLMProvider.js';
import { TIRED } from '../src/core/messages.js';
import { FakeTransport } from '../src/transport/fake.js';
import type { IncomingMessage, MediaRef } from '../src/transport/Transport.js';
import { quietLogger } from '../src/util/logger.js';

const ADMIN = '972500000000';
const SELF = `${ADMIN}@s.whatsapp.net`;
const G = 'friends@g.us';
const DANA = '111@lid';
const AVI = '222@lid';
const commands = await loadCommands();

function harness(env: Record<string, string> = {}, tiers = [{ model: 'mock', rpm: 100, rpd: 100 }]) {
  const cfg = loadConfig({ ADMIN_NUMBER: ADMIN, ALLOWED_GROUPS: G, LLM_PROVIDER: 'mock', TRIVIA_SECONDS: '5', ...env });
  const store = new Store(':memory:', { retentionDays: 7, maxPerGroup: 200 });
  const provider = new MockProvider();
  const llm = new ManagedLLM(provider, tiers, store, quietLogger(), Date.now, async () => {});
  const transport = new FakeTransport([SELF, '999@lid'], [{ id: G, name: 'החבר׳ה' }]);
  const delays: number[] = [];
  const bot = new Bot({ cfg, store, llm, transport, log: quietLogger(), commands, sleep: async (ms) => { delays.push(ms); } });
  void transport.start((m) => bot.handle(m));
  let n = 0;
  const msg = (text: string, p: Partial<IncomingMessage> = {}): IncomingMessage => ({
    id: `m${++n}`, chatId: G, isGroup: true, senderId: DANA, senderName: 'דנה', fromMe: false, text,
    timestamp: Date.now(), mentions: [], ...p,
  });
  const me = (text: string, p: Partial<IncomingMessage> = {}) => msg(text, { senderId: SELF, senderName: 'Me', fromMe: true, ...p });
  const say = async (m: IncomingMessage) => { await transport.inject(m); return m; };
  return { cfg, store, provider, llm, transport, bot, delays, msg, me, say };
}

const image = async (): Promise<MediaRef> => {
  const buf = await sharp({ create: { width: 400, height: 300, channels: 3, background: '#09f' } }).jpeg().toBuffer();
  return { kind: 'image', mimeType: 'image/jpeg', size: buf.length, download: async () => buf };
};

describe('definition of done', () => {
  it('"!בוט מה קורה" → funny reply starting with 🤖, quoted, after typing + 1–4 s delay', async () => {
    const h = harness();
    const m = await h.say(h.msg('!בוט מה קורה'));
    const r = h.transport.sent;
    expect(r).toHaveLength(1);
    expect(r[0]!.text!.startsWith('🤖 ')).toBe(true);
    expect(r[0]!.quotedId).toBe(m.id);
    expect(h.transport.typing).toEqual([{ chatId: G, on: true }, { chatId: G, on: false }]);
    expect(h.delays.some((d) => d >= 1000 && d <= 4000)).toBe(true);
    expect(h.provider.calls[0]!.task).toBe('chat');
  });

  it('"!טריוויה כדורגל" runs a round; first correct answer wins and shows in "!טבלה"', async () => {
    const h = harness();
    await h.say(h.msg('!טריוויה כדורגל'));
    const q = h.transport.lastSent()!.text!;
    expect(q).toContain('טריוויה');
    const lines = q.split('\n').filter((l) => /^\d\. /.test(l));
    const correct = lines.findIndex((l) => l.includes('ארגנטינה')) + 1;
    const wrong = correct === 1 ? 2 : 1;
    await h.say(h.msg(String(wrong), { senderId: AVI, senderName: 'אבי' }));
    await h.say(h.msg(String(correct), { senderId: AVI, senderName: 'אבי' })); // 2nd guess ignored
    await h.say(h.msg('בלה בלה ארגנטינה זה לא')); // chit-chat, not an answer
    await h.say(h.msg(String(correct)));
    expect(h.transport.lastSent()!.text).toContain('דנה צדק');
    await h.say(h.msg('!טבלה', { senderId: AVI, senderName: 'אבי' }));
    expect(h.transport.lastSent()!.text).toMatch(/🥇 דנה — 1/);
    expect(h.store.leaderboard(G)).toEqual([{ name: 'דנה', points: 1 }]);
  });

  it('reply "!סטיקר" to a photo → sticker (webp 512x512)', async () => {
    const h = harness();
    const photo = h.msg('', { media: await image() });
    await h.say(photo);
    await h.say(h.msg('!סטיקר יאללה', { quoted: { id: photo.id, senderId: DANA, text: '', fromSelf: false, media: photo.media } }));
    const s = h.transport.lastSent()!;
    expect(s.kind).toBe('sticker');
    const meta = await sharp(s.sticker!).metadata();
    expect([meta.format, meta.width]).toEqual(['webp', 512]);
  });

  it("the owner's normal messages never trigger the bot (personal mode)", async () => {
    const h = harness();
    for (const t of ['מה קורה חברים', 'בוט', 'אני הבוט של הקבוצה', 'ג\'רבי', 'לול !', 'נדבר אח"כ', '🤖 בדיחה', '!', 'מי בא?']) {
      await h.say(h.me(t));
    }
    // even when friends @-tag the owner's number
    await h.say(h.msg(`@${ADMIN} בוא לים`, { mentions: [SELF] }));
    // and the owner's private chats with friends — even with an explicit trigger
    await h.say(h.me('!בוט תצלה את אבי', { chatId: '972501111111@s.whatsapp.net', isGroup: false }));
    expect(h.transport.sent).toHaveLength(0);
    expect(h.provider.calls).toHaveLength(0);
    // ...but an explicit trigger from the owner in the group works
    await h.say(h.me('!בוט יו'));
    expect(h.transport.sent).toHaveLength(1);
  });

  it('hitting the group daily cap → tired message once, then silence', async () => {
    const h = harness({ GROUP_DAILY_CAP: '2' });
    await h.say(h.msg('!בוט 1'));
    await h.say(h.msg('!בוט 2', { senderId: AVI }));
    await h.say(h.msg('!בוט 3', { senderId: '333@lid' }));
    await h.say(h.msg('!בוט 4', { senderId: '444@lid' }));
    const texts = h.transport.sent.map((s) => s.text!);
    expect(texts).toHaveLength(3);
    expect(TIRED.some((t) => texts[2]!.includes(t))).toBe(true);
  });

  it('LLM daily budget gone → tired message instead of crashing', async () => {
    const h = harness({}, [{ model: 'flash', rpm: 100, rpd: 1 }]);
    await h.say(h.msg('!בוט 1'));
    await h.say(h.msg('!בוט 2', { senderId: AVI }));
    expect(TIRED.some((t) => h.transport.lastSent()!.text!.includes(t))).toBe(true);
  });

  it('429 → backoff + retry once → tired message', async () => {
    const h = harness();
    h.provider.failWith = [new RateLimitError('429'), new RateLimitError('429')];
    await h.say(h.msg('!בוט שלום'));
    expect(h.provider.calls).toHaveLength(2);
    expect(TIRED.some((t) => h.transport.lastSent()!.text!.includes(t))).toBe(true);
  });
});

describe('safety & privacy', () => {
  it('ignores bot-prefixed messages (anti-loop) and its own sent ids', async () => {
    const h = harness();
    await h.say(h.msg('🤖 !בוט מה קורה'));
    await h.say(h.me('🤖 בוט אחר שאומר !bot'));
    expect(h.transport.sent).toHaveLength(0);
  });

  it('ignores groups not in ALLOWED_GROUPS and private messages from non-admins', async () => {
    const h = harness();
    await h.say(h.msg('!בוט היי', { chatId: 'other@g.us' }));
    await h.say(h.msg('!בוט היי', { chatId: DANA, isGroup: false }));
    expect(h.transport.sent).toHaveLength(0);
    expect(h.store.messagesSince('other@g.us', 0)).toHaveLength(0); // not stored either
  });

  it('quote-reply to a bot message triggers; reply to a human does not', async () => {
    const h = harness();
    await h.say(h.msg('!בוט היי'));
    const botMsg = h.transport.lastSent()!;
    await h.say(h.msg('חחח', { senderId: AVI, quoted: { id: botMsg.id, senderId: SELF, text: botMsg.text!, fromSelf: true } }));
    expect(h.transport.sent).toHaveLength(2);
    // owner's own normal message (fromSelf, no 🤖) quoted by a friend → not a trigger
    await h.say(h.msg('נכון', { senderId: AVI, quoted: { id: 'x1', senderId: SELF, text: 'נלך לים', fromSelf: true } }));
    expect(h.transport.sent).toHaveLength(2);
  });

  it('roast opt-out is respected forever (mention, reply and by name)', async () => {
    const h = harness();
    await h.say(h.msg('היי', { senderId: AVI, senderName: 'אבי' }));
    await h.say(h.msg('!אל תצלה אותי', { senderId: AVI, senderName: 'אבי' }));
    await h.say(h.msg('!צלה @222', { mentions: [AVI] }));
    expect(h.transport.lastSent()!.text).toContain('ביקש/ה לא לצלות');
    await h.say(h.msg('!צלה אבי', { senderId: '333@lid' }));
    expect(h.transport.lastSent()!.text).toContain('ביקש/ה לא לצלות');
    expect(h.provider.calls.filter((c) => c.task === 'roast')).toHaveLength(0);
    // and the system prompt tells the LLM to leave them alone in normal chat too
    await h.say(h.msg('!בוט תרד על אבי', { senderId: '444@lid' }));
    expect(h.provider.calls.at(-1)!.system).toContain('opted out of roasts');
    expect(h.provider.calls.at(-1)!.system).toContain('אבי');
  });

  it('roast of someone else works and @-mentions them', async () => {
    const h = harness();
    await h.say(h.msg('!צלה @222', { mentions: [AVI] }));
    const s = h.transport.lastSent()!;
    expect(s.mentions).toEqual([AVI]);
    expect(s.text).toMatch(/^🤖 @222 /);
  });

  it('admin commands: only the admin; /forget wipes group memory', async () => {
    const h = harness();
    await h.say(h.msg('בלה'));
    await h.say(h.msg('/forget'));
    expect(h.transport.sent).toHaveLength(0);
    expect(h.store.messagesSince(G, 0)).toHaveLength(2);
    await h.say(h.me('/forget'));
    expect(h.store.messagesSince(G, 0)).toHaveLength(0);
    await h.say(h.me('/vibe wise-old-man'));
    expect(h.store.group(G).vibe).toBe('wise-old-man');
  });

  it('admin private chat ("Message yourself") supports /groups and /status', async () => {
    const h = harness();
    await h.say(h.me('/groups', { chatId: SELF, isGroup: false }));
    expect(h.transport.lastSent()!.text).toContain(G);
    await h.say(h.me('/status', { chatId: SELF, isGroup: false }));
    expect(h.transport.lastSent()!.text).toContain('סטטוס');
  });

  it('second-number mode: owner is admin by phone number, @-mentioning the bot number triggers', async () => {
    const h = harness({ WA_PHONE_NUMBER: '972599999999' });
    expect(h.cfg.personalMode).toBe(false);
    await h.say(h.msg('/vibe chill', { senderId: '555@lid', senderAltId: `${ADMIN}@s.whatsapp.net` }));
    expect(h.store.group(G).vibe).toBe('chill');
    await h.say(h.msg('@972500000000 היי', { mentions: [SELF] }));
    expect(h.transport.sent.length).toBe(2);
  });

  it('per-user cooldown: 5 triggers/min, one warning, then silence', async () => {
    const h = harness();
    for (let i = 0; i < 8; i++) await h.say(h.msg(`!בוט ${i}`));
    expect(h.transport.sent).toHaveLength(6);
  });

  it('!סכם summarizes only stored messages since the last trigger', async () => {
    const h = harness();
    await h.say(h.msg('!בוט היי'));
    for (const t of ['נפגשים ב-8', 'אני מביא בירות', 'אני מאחר']) await h.say(h.msg(t, { senderId: AVI, senderName: 'אבי' }));
    await h.say(h.msg('!סכם', { senderId: '333@lid' }));
    const call = h.provider.calls.at(-1)!;
    expect(call.task).toBe('summary');
    const prompt = JSON.stringify(call.turns);
    expect(prompt).toContain('אני מביא בירות');
    expect(prompt).not.toContain('!בוט היי');
    expect(h.transport.lastSent()!.text).toContain('3 הודעות');
  });

  it('!מה הייתם מעדיפים sends a native poll; !החלט picks one of the options', async () => {
    const h = harness();
    await h.say(h.msg('!מה הייתם מעדיפים'));
    const p = h.transport.lastSent()!;
    expect(p.kind).toBe('poll');
    expect(p.poll!.name.startsWith('🤖')).toBe(true);
    expect(p.poll!.options).toHaveLength(2);
    await h.say(h.msg('!החלט פיצה או סושי', { senderId: AVI }));
    expect(h.transport.lastSent()!.text).toMatch(/ההחלטה: \*(פיצה|סושי)\*/);
  });

  it('photo with "!בוט" caption and a replied-to voice note go to the LLM as media', async () => {
    const h = harness();
    await h.say(h.msg('!בוט תצלה את התמונה', { media: await image() }));
    expect(h.provider.calls.at(-1)!.turns.at(-1)!.parts.some((p) => 'media' in p && p.media.mimeType === 'image/jpeg')).toBe(true);
    const voice: MediaRef = { kind: 'audio', mimeType: 'audio/ogg; codecs=opus', seconds: 5, download: async () => Buffer.from('OggS') };
    const vn = await h.say(h.msg('', { media: voice, senderId: AVI }));
    expect(h.transport.sent).toHaveLength(1); // a voice note alone is not a trigger
    await h.say(h.msg('!בוט', { senderId: '333@lid', quoted: { id: vn.id, senderId: AVI, text: '', fromSelf: false, media: voice } }));
    expect(h.provider.calls.at(-1)!.turns.at(-1)!.parts.some((p) => 'media' in p && p.media.mimeType === 'audio/ogg')).toBe(true);
  });
});
