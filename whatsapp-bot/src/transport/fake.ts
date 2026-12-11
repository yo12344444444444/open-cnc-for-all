import type { IncomingMessage, MessageHandler, SendOptions, SentRef, Transport } from './Transport.js';

export interface SentItem {
  id: string;
  chatId: string;
  kind: 'text' | 'poll' | 'sticker';
  text?: string;
  poll?: { name: string; options: string[] };
  sticker?: Buffer;
  quotedId?: string;
  mentions?: string[];
  at: number;
}

/**
 * In-memory transport: used by `npm run cli` and the end-to-end tests.
 * Records everything the bot sends and lets you inject incoming messages.
 */
export class FakeTransport implements Transport {
  readonly name = 'fake';
  sent: SentItem[] = [];
  typing: { chatId: string; on: boolean }[] = [];
  onSend?: (item: SentItem) => void;
  onTyping?: (chatId: string, on: boolean) => void;
  private handler?: MessageHandler;
  private seq = 0;

  constructor(
    private readonly self: string[] = ['972500000000@s.whatsapp.net'],
    private readonly groups: { id: string; name: string }[] = [{ id: 'test-group@g.us', name: 'קבוצת בדיקה' }],
  ) {}

  async start(onMessage: MessageHandler) {
    this.handler = onMessage;
  }
  async stop() {}
  selfIds() {
    return this.self;
  }

  /** deliver a message to the bot and wait until it's fully handled */
  async inject(msg: IncomingMessage) {
    if (!this.handler) throw new Error('not started');
    await this.handler(msg);
  }

  private record(chatId: string, item: Omit<SentItem, 'id' | 'chatId' | 'at'>, opts?: SendOptions): SentRef {
    const s: SentItem = { id: `BOT${++this.seq}`, chatId, at: Date.now(), quotedId: opts?.quoted?.id, mentions: opts?.mentions, ...item };
    this.sent.push(s);
    this.onSend?.(s);
    return { id: s.id };
  }

  async sendText(chatId: string, text: string, opts?: SendOptions) {
    return this.record(chatId, { kind: 'text', text }, opts);
  }
  async sendPoll(chatId: string, name: string, options: string[], opts?: SendOptions) {
    return this.record(chatId, { kind: 'poll', poll: { name, options } }, opts);
  }
  async sendSticker(chatId: string, webp: Buffer, opts?: SendOptions) {
    return this.record(chatId, { kind: 'sticker', sticker: webp }, opts);
  }
  async setTyping(chatId: string, on: boolean) {
    this.typing.push({ chatId, on });
    this.onTyping?.(chatId, on);
  }
  async listGroups() {
    return this.groups;
  }

  lastSent(): SentItem | undefined {
    return this.sent.at(-1);
  }
}
