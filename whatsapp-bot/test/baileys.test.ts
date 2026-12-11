import { describe, expect, it } from 'vitest';
import { BaileysTransport } from '../src/transport/baileys.js';
import { loadConfig } from '../src/config.js';
import { quietLogger } from '../src/util/logger.js';
import type { IncomingMessage } from '../src/transport/Transport.js';

// exercise the WAMessage → IncomingMessage mapping without a WhatsApp connection
const t = new BaileysTransport(loadConfig({ ADMIN_NUMBER: '972500000000' }), quietLogger(), { alert: async () => {} });
(t as unknown as { self: string[] }).self = ['972500000000@s.whatsapp.net', '999@lid'];
const conv = (m: unknown) => (t as unknown as { toIncoming(m: unknown): IncomingMessage | null }).toIncoming(m);
const G = '120363000000000001@g.us';
const base = (message: unknown, key: Record<string, unknown> = {}) => ({
  key: { remoteJid: G, id: 'ABC', participant: '111@lid', participantAlt: '972501111111@s.whatsapp.net', fromMe: false, ...key },
  message,
  messageTimestamp: 1_800_000_000,
  pushName: 'דנה',
});

describe('Baileys message mapping', () => {
  it('plain group text', () => {
    const m = conv(base({ conversation: '!בוט מה קורה' }))!;
    expect(m).toMatchObject({
      id: 'ABC', chatId: G, isGroup: true, senderId: '111@lid', senderAltId: '972501111111@s.whatsapp.net',
      senderName: 'דנה', fromMe: false, text: '!בוט מה קורה', timestamp: 1_800_000_000_000, mentions: [],
    });
  });

  it('extended text with mentions and a quoted bot message', () => {
    const m = conv(
      base({
        extendedTextMessage: {
          text: 'חחח @222',
          contextInfo: {
            mentionedJid: ['222@lid'],
            stanzaId: 'BOTMSG',
            participant: '999@lid',
            quotedMessage: { conversation: '🤖 יו' },
            expiration: 86400,
          },
        },
      }),
    )!;
    expect(m.mentions).toEqual(['222@lid']);
    expect(m.quoted).toMatchObject({ id: 'BOTMSG', senderId: '999@lid', text: '🤖 יו', fromSelf: true });
    expect((m.raw as { expiration: number }).expiration).toBe(86400);
  });

  it('image with caption, and reply to an image exposes quoted media', () => {
    const img = conv(base({ imageMessage: { caption: '!סטיקר', mimetype: 'image/jpeg', fileLength: 1234 } }))!;
    expect(img.text).toBe('!סטיקר');
    expect(img.media).toMatchObject({ kind: 'image', mimeType: 'image/jpeg', size: 1234 });
    const reply = conv(
      base({
        extendedTextMessage: {
          text: '!סטיקר',
          contextInfo: { stanzaId: 'IMG', participant: '222@lid', quotedMessage: { imageMessage: { mimetype: 'image/png' } } },
        },
      }),
    )!;
    expect(reply.quoted?.media).toMatchObject({ kind: 'image', mimeType: 'image/png' });
    expect(reply.quoted?.fromSelf).toBe(false);
  });

  it('voice note keeps duration', () => {
    const m = conv(base({ audioMessage: { mimetype: 'audio/ogg; codecs=opus', seconds: 7, ptt: true } }))!;
    expect(m.media).toMatchObject({ kind: 'audio', seconds: 7 });
    expect(m.text).toBe('');
  });

  it('unwraps disappearing-message and view-once wrappers', () => {
    const m = conv(base({ ephemeralMessage: { message: { extendedTextMessage: { text: '!bot hi' } } } }))!;
    expect(m.text).toBe('!bot hi');
  });

  it('ignores reactions, edits/deletes, polls', () => {
    expect(conv(base({ reactionMessage: { text: '😂' } }))).toBeNull();
    expect(conv(base({ protocolMessage: { type: 0 } }))).toBeNull();
    expect(conv(base({ pollCreationMessage: { name: '🤖 poll' } }))).toBeNull();
    expect(conv({ key: { remoteJid: G, id: 'x' } })).toBeNull();
  });

  it('own messages are fromMe with our id; private chats use the chat as sender', () => {
    const mine = conv(base({ conversation: 'hi' }, { fromMe: true, participant: undefined }))!;
    expect(mine).toMatchObject({ fromMe: true, senderId: '972500000000@s.whatsapp.net' });
    const dm = conv({ key: { remoteJid: '972501111111@s.whatsapp.net', id: 'D', fromMe: false }, message: { conversation: 'yo' }, messageTimestamp: 1 })!;
    expect(dm).toMatchObject({ isGroup: false, senderId: '972501111111@s.whatsapp.net' });
  });
});

describe('disconnect handling', () => {
  it('logged out (401): parks the dead creds, alerts the owner, does NOT reconnect', async () => {
    const fs = await import('node:fs');
    const os = await import('node:os');
    const path = await import('node:path');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wa-'));
    const alerts: string[] = [];
    const tr = new BaileysTransport(loadConfig({ ADMIN_NUMBER: '972500000000', DATA_DIR: dir }), quietLogger(), {
      alert: async (s) => { alerts.push(s); },
    });
    const auth = path.join(dir, 'auth');
    fs.mkdirSync(auth);
    fs.writeFileSync(path.join(auth, 'creds.json'), '{}');
    await (tr as unknown as { onClose(c?: number): Promise<void> }).onClose(401);
    expect(tr.getStatus()).toBe('logged-out');
    expect(alerts[0]).toContain('LOGGED OUT');
    expect(fs.existsSync(auth)).toBe(false);
    expect(fs.readdirSync(dir).some((f) => f.startsWith('auth-loggedout-'))).toBe(true);
  });

  it('replaced (440): alerts and stops; other errors: reconnect with backoff', async () => {
    const alerts: string[] = [];
    const tr = new BaileysTransport(loadConfig({ ADMIN_NUMBER: '972500000000' }), quietLogger(), { alert: async (s) => { alerts.push(s); } });
    await (tr as unknown as { onClose(c?: number): Promise<void> }).onClose(440);
    expect(tr.getStatus()).toBe('replaced');
    expect(alerts).toHaveLength(1);
    const tr2 = new BaileysTransport(loadConfig({ ADMIN_NUMBER: '972500000000' }), quietLogger(), { alert: async () => {} });
    await (tr2 as unknown as { onClose(c?: number): Promise<void> }).onClose(408);
    expect(tr2.getStatus()).toBe('reconnecting');
    await tr2.stop();
    expect(tr2.getStatus()).toBe('stopped');
  });
});
