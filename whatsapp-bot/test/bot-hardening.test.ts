import { describe, expect, it } from 'vitest';
import { Bot } from '../src/bot.js';
import { loadCommands } from '../src/commands/index.js';
import { loadConfig } from '../src/config.js';
import { Store } from '../src/db/store.js';
import { ManagedLLM } from '../src/llm/managed.js';
import { MockProvider } from '../src/llm/mock.js';
import { FakeTransport } from '../src/transport/fake.js';
import type { IncomingMessage } from '../src/transport/Transport.js';
import { quietLogger } from '../src/util/logger.js';

const ADMIN = '972500000000';
const SELF = `${ADMIN}@s.whatsapp.net`;
const SELF_LID = '999@lid';
const G = 'friends@g.us';
const commands = await loadCommands();

function harness(sleep: (ms: number) => Promise<void> = async () => {}) {
  const cfg = loadConfig({ ADMIN_NUMBER: ADMIN, ALLOWED_GROUPS: G, LLM_PROVIDER: 'mock' });
  const store = new Store(':memory:', { retentionDays: 7, maxPerGroup: 200 });
  const llm = new ManagedLLM(new MockProvider(), [{ model: 'mock', rpm: 100, rpd: 100 }], store, quietLogger(), Date.now, async () => {});
  const transport = new FakeTransport([SELF, SELF_LID], [{ id: G, name: 'g' }]);
  const bot = new Bot({ cfg, store, llm, transport, log: quietLogger(), commands, sleep });
  void transport.start((m) => bot.handle(m));
  let n = 0;
  const msg = (text: string, p: Partial<IncomingMessage> = {}): IncomingMessage => ({
    id: `m${++n}`, chatId: G, isGroup: true, senderId: '111@lid', senderName: 'דנה', fromMe: false, text,
    timestamp: Date.now(), mentions: [], ...p,
  });
  const me = (text: string, p: Partial<IncomingMessage> = {}) => msg(text, { senderId: SELF, senderName: 'Me', fromMe: true, ...p });
  return { bot, transport, store, msg, me };
}

describe('personal mode: LID-addressed chats', () => {
  it("owner's messages in a LID-addressed DM with a friend never trigger, even explicit ones", async () => {
    const h = harness();
    await h.transport.inject(h.me('!בוט יו', { chatId: '111@lid', isGroup: false }));
    await h.transport.inject(h.me('/groups', { chatId: '111@lid', isGroup: false }));
    expect(h.transport.sent).toHaveLength(0);
  });
  it('the "Message yourself" chat addressed by our own LID works', async () => {
    const h = harness();
    await h.transport.inject(h.me('/groups', { chatId: SELF_LID, isGroup: false }));
    expect(h.transport.sent).toHaveLength(1);
  });
  it('quoted bot message with an invisible mark before 🤖 still counts as a reply to the bot', async () => {
    const h = harness();
    await h.transport.inject(h.msg('חחח', { quoted: { id: 'old', senderId: SELF_LID, text: '‏🤖 ישן', fromSelf: true } }));
    expect(h.transport.sent).toHaveLength(1);
  });
});

describe('graceful stop', () => {
  it('stop() waits for in-flight handling, then ignores new messages and never posts', async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const h = harness(async () => gate); // typing delay blocks until released
    const inflight = h.transport.inject(h.msg('!בוט היי'));
    await new Promise((r) => setTimeout(r, 10));
    const stopping = h.bot.stop(1000);
    release();
    await stopping;
    await inflight;
    // the reply that was mid-typing is dropped instead of being sent during shutdown
    expect(h.transport.sent).toHaveLength(0);
    await h.transport.inject(h.msg('!בוט עוד'));
    expect(h.transport.sent).toHaveLength(0);
  });
});
