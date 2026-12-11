import { describe, expect, it } from 'vitest';
import { ignoreReason } from '../src/core/antiLoop.js';
import type { IncomingMessage } from '../src/transport/Transport.js';

const NOW = 1_800_000_000_000;
const m = (p: Partial<IncomingMessage>): IncomingMessage => ({
  id: 'x', chatId: 'g@g.us', isGroup: true, senderId: 'a@s.whatsapp.net', senderName: 'A', fromMe: false,
  text: 'hi', timestamp: NOW, mentions: [], ...p,
});
const none = () => false;

describe('anti-loop guard', () => {
  it('drops anything starting with 🤖 (ours or another bot)', () => {
    expect(ignoreReason(m({ text: '🤖 שלום' }), none, NOW)).toBe('bot-prefix');
    expect(ignoreReason(m({ text: '  🤖 !בוט hi' }), none, NOW)).toBe('bot-prefix');
    expect(ignoreReason(m({ text: '‏🤖 hi' }), none, NOW)).toBe('bot-prefix');
  });
  it('drops our own sent message ids (stickers/polls have no 🤖 text)', () => {
    expect(ignoreReason(m({ id: 'sent1', text: '' , media: { kind: 'sticker', mimeType: 'image/webp', download: async () => Buffer.alloc(0) } }), (id) => id === 'sent1', NOW)).toBe('own-bot-message');
  });
  it('drops status broadcasts and channels', () => {
    expect(ignoreReason(m({ chatId: 'status@broadcast' }), none, NOW)).toBe('status-broadcast');
    expect(ignoreReason(m({ chatId: '123@newsletter' }), none, NOW)).toBe('status-broadcast');
  });
  it('drops stale backlog after reconnect', () => {
    expect(ignoreReason(m({ timestamp: NOW - 10 * 60_000 }), none, NOW)).toBe('stale');
  });
  it('lets normal messages through', () => {
    expect(ignoreReason(m({ text: '!בוט מה קורה' }), none, NOW)).toBeNull();
    expect(ignoreReason(m({ text: 'יש לי 🤖 בבית' }), none, NOW)).toBeNull();
  });
});
