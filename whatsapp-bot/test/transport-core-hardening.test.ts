/** Regression tests for the transport/core hardening pass (Baileys transport, triggers, anti-loop, limits, logger). */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import Long from 'long';
import { describe, expect, it, vi } from 'vitest';

// Partial mock: only socket creation / auth / version lookup are faked, so connect() can run offline.
const fakeSockets: FakeSock[] = [];
type Listener = (arg: unknown) => void;
interface FakeSock {
  listeners: Map<string, Listener[]>;
  ev: { on(name: string, fn: Listener): void };
  emit(name: string, arg: unknown): void;
  authState: { creds: { registered: boolean; me?: { lid?: string } } };
  user: { id: string; lid?: string };
  end(): void;
}
vi.mock('@whiskeysockets/baileys', async (orig) => {
  const real = await orig<typeof import('@whiskeysockets/baileys')>();
  const make = () => {
    const listeners = new Map<string, Listener[]>();
    const sock: FakeSock = {
      listeners,
      ev: { on: (name, fn) => void listeners.set(name, [...(listeners.get(name) ?? []), fn]) },
      emit: (name, arg) => listeners.get(name)?.forEach((fn) => fn(arg)),
      authState: { creds: { registered: true } },
      user: { id: '972500000000:5@s.whatsapp.net', lid: '999:5@lid' },
      end: () => undefined,
    };
    fakeSockets.push(sock);
    return sock;
  };
  return {
    ...real,
    default: make,
    useMultiFileAuthState: async () => ({ state: { creds: {}, keys: {} }, saveCreds: async () => {} }),
    makeCacheableSignalKeyStore: (k: unknown) => k,
    fetchLatestBaileysVersion: async () => ({ version: [2, 3000, 1] }),
  };
});

const { BaileysTransport } = await import('../src/transport/baileys.js');
const { loadConfig } = await import('../src/config.js');
const { quietLogger } = await import('../src/util/logger.js');
const { detectTrigger, matchCommand } = await import('../src/core/triggers.js');
const { normalize, normalizeWithMap, withPrefix } = await import('../src/core/text.js');
const { ignoreReason } = await import('../src/core/antiLoop.js');
const { ChatQueue, Limits, SlidingWindow } = await import('../src/core/limits.js');
const { Store } = await import('../src/db/store.js');
const { Bot } = await import('../src/bot.js');
const { ManagedLLM } = await import('../src/llm/managed.js');
const { MockProvider } = await import('../src/llm/mock.js');
const { FakeTransport } = await import('../src/transport/fake.js');
const { loadCommands } = await import('../src/commands/index.js');
import type { IncomingMessage } from '../src/transport/Transport.js';
import type { Matchable } from '../src/core/triggers.js';

// ---------------------------------------------------------------- triggers / text

const cmd = (name: string, aliases: string[], prefix: '!' | '/' = '!') => ({ name, aliases, prefix }) as Matchable & { name: string };
const commands = [cmd('wyr', ['מה הייתם מעדיפים']), cmd('roast', ['צלה'])];
const opts = { botNames: ["ג'רבי", 'jarvi'], commands, botJids: [] as string[] };
const t = (text: string) => detectTrigger({ text, mentions: [], repliesToBot: false }, opts);

describe('normalizeWithMap keeps an index map back to the original', () => {
  it('maps every normalized char to its source char', () => {
    const src = 'שָׁלוֹם   עולם';
    const { n, map } = normalizeWithMap(src);
    expect(n).toBe('שלום עולם');
    expect(map).toHaveLength(n.length + 1);
    expect(src[map[n.indexOf('ע')]!]).toBe('ע');
    expect(map[n.length]).toBe(src.length);
  });
  it('keeps the maqaf (punctuation, not niqqud)', () => {
    expect(normalize('תל־אביב')).toBe('תל־אביב');
  });
  it('folds case and geresh variants consistently', () => {
    expect(normalize('Jarvi')).toBe(normalize('JARVI'));
    expect(normalize('ג׳רבי')).toBe(normalize("ג'רבי"));
    expect(normalize('גʼרבי')).toBe(normalize("ג'רבי"));
  });
});

describe('trigger text extraction with niqqud / extra spaces (index mismatch)', () => {
  it('@name after niqqud and double spaces removes exactly the mention', () => {
    expect(t("שָׁלוֹם  לְכֻלָּם @ג'רבי מה קורה")).toMatchObject({ kind: 'chat', prompt: 'שָׁלוֹם לְכֻלָּם מה קורה' });
  });
  it('@name written with niqqud / geresh variant inside the name', () => {
    expect(t('@גֶ׳רְבִּי תגיד משהו')).toMatchObject({ kind: 'chat', prompt: 'תגיד משהו' });
  });
  it('wake word with niqqud keeps the full prompt', () => {
    expect(t('!בּוֹט מה קורה')).toMatchObject({ kind: 'chat', prompt: 'מה קורה' });
  });
  it('emoji right after the name is a boundary; word continuations are not', () => {
    expect(t("@ג'רבי😂 מה קורה")).toMatchObject({ kind: 'chat' });
    expect(t('!בוט😂')).toMatchObject({ kind: 'chat' });
    expect(t('!בוטים')).toBeNull();
    expect(t("!bot's")).toBeNull();
  });
  it('multi-word alias split by a newline still yields the right args', () => {
    expect(matchCommand('!מה\nהייתם מעדיפים פיצה', commands)).toMatchObject({ command: { name: 'wyr' }, args: 'פיצה' });
    expect(matchCommand('!צְלֵה @דנה', commands)).toMatchObject({ command: { name: 'roast' }, args: '@דנה' });
  });
});

describe('withPrefix: always exactly "🤖 "', () => {
  it.each([
    ['hi', '🤖 hi'],
    ['🤖hi', '🤖 hi'],
    ['🤖 🤖 hi', '🤖 hi'],
    ['‏🤖 hi', '🤖 hi'],
    ['  hi  ', '🤖 hi'],
  ])('%j', (input, out) => {
    expect(withPrefix(input)).toBe(out);
  });
});

// ---------------------------------------------------------------- anti-loop

const NOW = 1_800_000_000_000;
const m = (p: Partial<IncomingMessage>): IncomingMessage => ({
  id: 'x', chatId: 'g@g.us', isGroup: true, senderId: 'a@s.whatsapp.net', senderName: 'A', fromMe: false,
  text: 'hi', timestamp: NOW, mentions: [], ...p,
});

describe('anti-loop: more invisible prefixes, invalid timestamps', () => {
  it.each(['؜🤖 x', '⁠🤖 x', '­🤖 x', 'ㅤ🤖 x', '‫‏ 🤖 x'])('%j is dropped', (text) => {
    expect(ignoreReason(m({ text }), () => false, NOW)).toBe('bot-prefix');
  });
  it('NaN / 0 timestamps are treated as stale backlog', () => {
    expect(ignoreReason(m({ timestamp: NaN }), () => false, NOW)).toBe('stale');
    expect(ignoreReason(m({ timestamp: 0 }), () => false, NOW)).toBe('stale');
  });
});

// ---------------------------------------------------------------- memory pruning

const clock = (start = NOW) => {
  let c = start;
  return { now: () => c, advance: (ms: number) => (c += ms) };
};

describe('in-memory maps are pruned', () => {
  it('SlidingWindow drops expired keys without losing live hits', () => {
    const c = clock();
    const w = new SlidingWindow(2, 60_000, c.now);
    for (let i = 0; i < 100; i++) w.tryHit(`u${i}`);
    expect(w.size).toBe(100);
    c.advance(61_000);
    w.canHit('someone');
    expect(w.size).toBe(0);
    expect(w.tryHit('u')).toBe(true);
    expect(w.tryHit('u')).toBe(true);
    expect(w.tryHit('u')).toBe(false);
  });
  it('Limits drops old warn / heavy-cooldown entries', () => {
    const c = clock();
    const store = new Store(':memory:', { retentionDays: 7, maxPerGroup: 200 });
    const l = new Limits({ userPerMin: 1, groupDailyCap: 100, heavyCooldownSec: 30 }, store, c.now);
    for (let i = 0; i < 50; i++) {
      l.check(`g${i}`, `u${i}`, 'sticker');
      l.check(`g${i}`, `u${i}`, 'sticker'); // → warn entry
    }
    expect(l.trackedKeys).toBeGreaterThan(100);
    c.advance(2 * 86_400_000);
    l.check('g', 'u');
    expect(l.trackedKeys).toBe(1);
  });
  it('ChatQueue forgets settled tails', async () => {
    const q = new ChatQueue(0, async () => {}, clock().now);
    await q.run('a', async () => 1);
    await new Promise((r) => setTimeout(r, 0));
    expect((q as unknown as { tails: Map<string, unknown> }).tails.size).toBe(0);
  });
  it('Bot.activeChats forgets chats that went quiet', async () => {
    const c = clock(Date.now());
    const G1 = 'a@g.us';
    const G2 = 'b@g.us';
    const cfg = loadConfig({ ADMIN_NUMBER: '972500000000', ALLOWED_GROUPS: `${G1},${G2}`, LLM_PROVIDER: 'mock' });
    const store = new Store(':memory:', { retentionDays: 7, maxPerGroup: 200 });
    const llm = new ManagedLLM(new MockProvider(), [{ model: 'mock', rpm: 100, rpd: 100 }], store, quietLogger(), c.now, async () => {});
    const transport = new FakeTransport();
    const bot = new Bot({ cfg, store, llm, transport, log: quietLogger(), commands: await loadCommands(), now: c.now, sleep: async () => {} });
    await transport.start((x) => bot.handle(x));
    const say = (chatId: string, id: string) =>
      transport.inject(m({ id, chatId, senderId: '111@lid', text: '!בוט היי', timestamp: c.now() }));
    await say(G1, 'a1');
    c.advance(16 * 60_000);
    await say(G2, 'b1');
    const active = (bot as unknown as { activeChats: Map<string, number> }).activeChats;
    expect([...active.keys()]).toEqual([G2]);
  });
});

// ---------------------------------------------------------------- Baileys transport

const G = '120363000000000001@g.us';
type Internals = {
  self: string[];
  sock: unknown;
  status: string;
  attempt: number;
  openedAt: number;
  handler?: (m: IncomingMessage) => void;
  deliver(m: unknown): Promise<void>;
  onClose(code?: number): Promise<void>;
  connect(): Promise<void>;
  requestPairing(sock: unknown): Promise<void>;
  reconnectTimer?: NodeJS.Timeout;
};
type Events = ConstructorParameters<typeof BaileysTransport>[2];
const mk = (events: Partial<Events> = {}, env: Record<string, string> = {}) => {
  const tr = new BaileysTransport(loadConfig({ ADMIN_NUMBER: '972500000000', ...env }), quietLogger(), { alert: async () => {}, ...events });
  const i = tr as unknown as Internals;
  i.self = ['972500000000@s.whatsapp.net', '999@lid'];
  const got: IncomingMessage[] = [];
  i.handler = (msg) => void got.push(msg);
  return { tr, i, got };
};
const nowSec = () => Math.floor(Date.now() / 1000);

describe('Baileys: own echo race, duplicates, timestamps, LID→PN', () => {
  it('our sticker echo is dropped even when it arrives BEFORE sendMessage resolves', async () => {
    const { tr, i, got } = mk();
    i.status = 'open';
    let usedId = '';
    i.sock = {
      user: { id: '972500000000:5@s.whatsapp.net' },
      sendMessage: async (jid: string, _c: unknown, o: { messageId: string }) => {
        usedId = o.messageId;
        // Baileys emits our own message through messages.upsert — simulate it arriving first
        await i.deliver({ key: { remoteJid: jid, id: o.messageId, fromMe: true }, message: { stickerMessage: { mimetype: 'image/webp' } }, messageTimestamp: nowSec() });
        return { key: { id: o.messageId }, message: { stickerMessage: {} } };
      },
    };
    const sent = await tr.sendSticker(G, Buffer.from('x'));
    expect(sent.id).toBe(usedId);
    expect(got).toHaveLength(0);
  });

  it('the same message delivered twice reaches the bot once', async () => {
    const { i, got } = mk();
    const raw = { key: { remoteJid: G, id: 'DUP', participant: '111@lid', fromMe: false }, message: { conversation: '!בוט' }, messageTimestamp: nowSec() };
    await i.deliver(raw);
    await i.deliver(raw);
    expect(got).toHaveLength(1);
  });

  it('protobuf Long timestamps are converted (Number(Long) is NaN)', async () => {
    const { i, got } = mk();
    await i.deliver({ key: { remoteJid: G, id: 'L', participant: '111@lid' }, message: { conversation: 'x' }, messageTimestamp: Long.fromNumber(1_800_000_000) });
    expect(got[0]!.timestamp).toBe(1_800_000_000_000);
  });

  it('resolves the phone number of a LID sender from the local mapping store', async () => {
    const { i, got } = mk();
    i.sock = { signalRepository: { lidMapping: { getPNForLID: async () => '972501111111:3@s.whatsapp.net' } } };
    await i.deliver({ key: { remoteJid: G, id: 'P', participant: '111@lid' }, message: { conversation: 'x' }, messageTimestamp: nowSec() });
    expect(got[0]!.senderAltId).toBe('972501111111@s.whatsapp.net');
  });

  it('a throwing handler never escapes as an unhandled rejection', async () => {
    const { i } = mk();
    i.handler = () => {
      throw new Error('boom');
    };
    await expect(
      i.deliver({ key: { remoteJid: G, id: 'E', participant: '1@lid' }, message: { conversation: 'x' }, messageTimestamp: nowSec() }),
    ).resolves.toBeUndefined();
  });
});

describe('Baileys: stale-socket events', () => {
  it('a late close / message from a replaced socket is ignored', async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wa-'));
    const { tr, i, got } = mk({}, { DATA_DIR: dir });
    fakeSockets.length = 0;
    await i.connect();
    const old = fakeSockets[0]!;
    old.emit('connection.update', { connection: 'open' });
    expect(tr.getStatus()).toBe('open');
    // reconnect: a new socket replaces the old one
    await i.connect();
    const cur = fakeSockets[1]!;
    cur.emit('connection.update', { connection: 'open' });
    // the OLD socket now reports a close and a message — both must be ignored
    old.emit('connection.update', { connection: 'close', lastDisconnect: { error: { output: { statusCode: 428 } } } });
    old.emit('messages.upsert', { type: 'notify', messages: [{ key: { remoteJid: G, id: 'OLD', participant: '1@lid' }, message: { conversation: 'x' }, messageTimestamp: nowSec() }] });
    await new Promise((r) => setTimeout(r, 0));
    expect(i.sock).toBe(cur);
    expect(tr.getStatus()).toBe('open');
    expect(i.reconnectTimer).toBeUndefined();
    expect(got).toHaveLength(0);
    // the current socket still delivers
    cur.emit('messages.upsert', { type: 'notify', messages: [{ key: { remoteJid: G, id: 'NEW', participant: '1@lid' }, message: { conversation: 'x' }, messageTimestamp: nowSec() }] });
    await new Promise((r) => setTimeout(r, 0));
    expect(got.map((g) => g.id)).toEqual(['NEW']);
    await tr.stop();
  });
});

describe('Baileys: disconnects', () => {
  it('403 forbidden: alert, no reconnect loop, terminal', async () => {
    const terminal: string[] = [];
    const alerts: string[] = [];
    const { tr, i } = mk({ alert: async (s) => void alerts.push(s), onTerminal: (s) => void terminal.push(s) });
    await i.onClose(403);
    expect(tr.getStatus()).toBe('banned');
    expect(alerts).toHaveLength(1);
    expect(terminal).toEqual(['banned']);
    expect(i.reconnectTimer).toBeUndefined();
    await i.onClose(428); // a later close must not revive it
    expect(tr.getStatus()).toBe('banned');
  });

  it('440 replaced notifies onTerminal', async () => {
    const terminal: string[] = [];
    const { tr, i } = mk({ onTerminal: (s) => void terminal.push(s) });
    await i.onClose(440);
    expect(tr.getStatus()).toBe('replaced');
    expect(terminal).toEqual(['replaced']);
  });

  it('a flapping connection keeps backing off; a stable one resets', async () => {
    const { tr, i } = mk();
    i.attempt = 3;
    i.openedAt = Date.now() - 5_000; // was up only 5 s
    await i.onClose(428);
    expect(i.attempt).toBe(4);
    i.status = 'open';
    i.openedAt = Date.now() - 120_000; // was up 2 min
    await i.onClose(428);
    expect(i.attempt).toBe(1);
    await tr.stop();
  });

  it('gives up after a few pairing codes instead of asking WhatsApp forever', async () => {
    const terminal: string[] = [];
    const { tr, i } = mk({ onTerminal: (s) => void terminal.push(s) });
    let asked = 0;
    const sock = { requestPairingCode: async () => { asked++; return 'ABCDEFGH'; } };
    const spy = vi.spyOn(console, 'log').mockImplementation(() => {});
    try {
      for (let k = 0; k < 5; k++) await i.requestPairing(sock);
    } finally {
      spy.mockRestore();
    }
    expect(asked).toBe(3);
    expect(tr.getStatus()).toBe('stopped');
    expect(terminal).toEqual(['stopped']);
  });
});

// ---------------------------------------------------------------- logger

describe('logger redaction', () => {
  it('redacts API keys and auth material, also nested', () => {
    const lines: string[] = [];
    const log = quietLogger('info', { write: (s: string) => void lines.push(s) });
    log.info({ apiKey: 'K1', cfg: { GEMINI_API_KEY: 'K2' }, err: { config: { headers: { authorization: 'Bearer K3' } } }, creds: { noiseKey: 'K4' } }, 'x');
    const out = lines.join('');
    for (const k of ['K1', 'K2', 'K3', 'K4']) expect(out).not.toContain(k);
    expect(out).toContain('[secret]');
  });
});
