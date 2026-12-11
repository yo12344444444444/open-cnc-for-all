import fs from 'node:fs';
import type { Logger } from 'pino';
import makeWASocket, {
  Browsers,
  DisconnectReason,
  downloadMediaMessage,
  fetchLatestBaileysVersion,
  generateMessageIDV2,
  getContentType,
  isJidBroadcast,
  isJidNewsletter,
  jidNormalizedUser,
  makeCacheableSignalKeyStore,
  normalizeMessageContent,
  toNumber,
  useMultiFileAuthState,
  type GroupMetadata,
  type proto,
  type WAMessage,
  type WASocket,
} from '@whiskeysockets/baileys';
import type { Config } from '../config.js';
import type { IncomingMessage, MediaRef, MessageHandler, QuotedRef, SendOptions, SentRef, Transport } from './Transport.js';
import { sameUser } from '../core/ids.js';

type Status = 'idle' | 'connecting' | 'open' | 'reconnecting' | 'logged-out' | 'replaced' | 'banned' | 'stopped';

/** Statuses after which the transport never reconnects by itself. */
export const TERMINAL: readonly Status[] = ['logged-out', 'replaced', 'banned', 'stopped'];

export interface BaileysEvents {
  /** something the owner must know (logout, session replaced). Called with plain text. */
  alert(text: string): Promise<void>;
  /** connected and logged in */
  onOpen?(): Promise<void> | void;
  /**
   * The transport gave up for good (logged out, replaced, banned, pairing never completed).
   * The process should stay idle instead of exiting — a PM2/Docker restart would just
   * reconnect / ask for a new pairing code in a loop.
   */
  onTerminal?(status: Status): void;
}

/** a connection must stay up this long before the reconnect backoff resets (stops fast flapping) */
const STABLE_MS = 60_000;
/** pairing codes requested per process before giving up (each one is a request to WhatsApp) */
const MAX_PAIRING_CODES = 3;

/** Small LRU for messages we sent (Baileys asks for them to answer retry receipts). */
class Lru<V> {
  private m = new Map<string, V>();
  constructor(private readonly max: number) {}
  get(k: string) {
    return this.m.get(k);
  }
  has(k: string) {
    return this.m.has(k);
  }
  get size() {
    return this.m.size;
  }
  set(k: string, v: V) {
    this.m.delete(k);
    this.m.set(k, v);
    if (this.m.size > this.max) this.m.delete(this.m.keys().next().value!);
  }
}

const textOf = (c: proto.IMessage | null | undefined): string =>
  c?.conversation ??
  c?.extendedTextMessage?.text ??
  c?.imageMessage?.caption ??
  c?.videoMessage?.caption ??
  c?.documentMessage?.caption ??
  '';

/**
 * WhatsApp via Baileys (unofficial WhatsApp Web protocol), logged in as a linked device
 * with a pairing code — no QR needed, works on a headless server.
 */
export class BaileysTransport implements Transport {
  readonly name = 'baileys';
  private sock?: WASocket;
  private handler?: MessageHandler;
  private status: Status = 'idle';
  private attempt = 0;
  private reconnectTimer?: NodeJS.Timeout;
  private pairingRequested = false;
  private self: string[] = [];
  private groupCache = new Map<string, { meta: GroupMetadata; at: number }>();
  private groupsListedAt = 0;
  private sentCache = new Lru<proto.IMessage>(300);
  /** ids of messages WE sent — registered BEFORE sending, so their echo can never be mistaken for input */
  private ownIds = new Lru<true>(1000);
  /** recently delivered message keys — Baileys can deliver the same message twice (offline + live, retries) */
  private seen = new Lru<true>(2000);
  private openedAt = 0;
  private pairingCodes = 0;
  private waVersion?: [number, number, number];
  private readonly wlog: Logger;

  constructor(
    private readonly cfg: Config,
    private readonly log: Logger,
    private readonly events: BaileysEvents,
  ) {
    // Baileys is extremely chatty; keep its own logs at warn
    this.wlog = log.child({ mod: 'baileys' }, { level: log.level === 'debug' || log.level === 'trace' ? 'info' : 'warn' });
  }

  getStatus() {
    return this.status;
  }

  async start(onMessage: MessageHandler) {
    this.handler = onMessage;
    if (!this.cfg.WA_PHONE_NUMBER) throw new Error('Set ADMIN_NUMBER (and optionally WA_PHONE_NUMBER) in .env');
    await this.connect();
  }

  async stop() {
    this.status = 'stopped';
    this.handler = undefined;
    clearTimeout(this.reconnectTimer);
    // end() closes the socket WITHOUT logging out — the session stays paired
    this.sock?.end(undefined);
    this.sock = undefined;
  }

  selfIds() {
    return this.self;
  }

  // -------------------------------------------------------------- connection

  private async connect() {
    if (TERMINAL.includes(this.status)) return;
    this.status = 'connecting';
    fs.mkdirSync(this.cfg.authDir, { recursive: true });
    const { state, saveCreds } = await useMultiFileAuthState(this.cfg.authDir);
    // one lookup per process, not one per reconnect
    this.waVersion ??= await fetchLatestBaileysVersion({ signal: AbortSignal.timeout(5000) })
      .then((v) => v.version as [number, number, number])
      .catch(() => undefined);
    const version = this.waVersion;
    // stop() may have been called while we were awaiting — don't open a socket after shutdown
    if (this.status !== 'connecting') return;

    const sock = makeWASocket({
      auth: { creds: state.creds, keys: makeCacheableSignalKeyStore(state.keys, this.wlog) },
      ...(version ? { version } : {}),
      logger: this.wlog,
      browser: Browsers.ubuntu('Chrome'),
      // don't show as "online" — in personal mode your phone keeps getting notifications
      markOnlineOnConnect: false,
      syncFullHistory: false,
      generateHighQualityLinkPreview: false,
      shouldIgnoreJid: (jid) => !!isJidBroadcast(jid) || !!isJidNewsletter(jid),
      // fetch each group's metadata at most once an hour instead of on every send
      cachedGroupMetadata: async (jid) => this.groupMeta(jid),
      getMessage: async (key) => (key.id ? this.sentCache.get(key.id) : undefined),
    });
    this.sock = sock;
    this.pairingRequested = false;

    sock.ev.on('creds.update', saveCreds);

    // events from a socket we already replaced must be ignored — a late "close" from the old
    // socket would otherwise tear down the new one and open a THIRD connection
    const current = () => this.sock === sock;

    sock.ev.on('connection.update', (u) => {
      if (!current()) return;
      // fresh install: ask for a pairing code as soon as the server is ready for login
      if (u.qr && !sock.authState.creds.registered && !this.pairingRequested) {
        this.pairingRequested = true;
        void this.requestPairing(sock);
      }
      if (u.connection === 'open') {
        this.status = 'open';
        this.openedAt = Date.now();
        const me = sock.user;
        this.self = [me?.id, me?.lid ?? sock.authState.creds.me?.lid]
          .filter((j): j is string => !!j)
          .map((j) => jidNormalizedUser(j));
        this.log.info({ self: this.self.map((s) => s.replace(/^\d{6}/, '******')) }, '✅ connected to WhatsApp');
        void Promise.resolve()
          .then(() => this.events.onOpen?.())
          .catch((e) => this.log.warn({ err: e }, 'onOpen failed'));
      }
      if (u.connection === 'close') {
        const code = (u.lastDisconnect?.error as { output?: { statusCode?: number } } | undefined)?.output?.statusCode;
        void this.onClose(code, u.lastDisconnect?.error?.message).catch((e) => this.log.error({ err: e }, 'close handling failed'));
      }
    });

    sock.ev.on('messages.upsert', ({ messages, type }) => {
      // 'notify' = live, 'append' = delivered while we were offline / our own sends (stale + own-id filters handle those)
      if (!current() || (type !== 'notify' && type !== 'append')) return;
      for (const m of messages) void this.deliver(m);
    });

    sock.ev.on('groups.update', (updates) => {
      for (const g of updates) if (g.id) this.groupCache.delete(g.id);
    });
    sock.ev.on('group-participants.update', (u) => this.groupCache.delete(u.id));
  }

  private async requestPairing(sock: WASocket) {
    if (TERMINAL.includes(this.status)) return;
    if (++this.pairingCodes > MAX_PAIRING_CODES) {
      // don't keep asking WhatsApp for codes forever on an unattended server
      this.log.error(`no device linked after ${MAX_PAIRING_CODES} pairing codes — giving up. Restart the bot to try again.`);
      await this.stop();
      this.events.onTerminal?.('stopped');
      return;
    }
    try {
      const code = await sock.requestPairingCode(this.cfg.WA_PHONE_NUMBER);
      const pretty = code.match(/.{1,4}/g)?.join('-') ?? code;
      // printed plainly on purpose so you can read it in `docker logs` / `pm2 logs`
      console.log(
        `\n==============================================\n` +
          `  📱 PAIRING CODE:  ${pretty}\n\n` +
          `  On the phone of +${this.cfg.WA_PHONE_NUMBER}:\n` +
          `  WhatsApp → Settings → Linked devices → Link a device\n` +
          `  → "Link with phone number instead" → enter the code.\n` +
          `  (The code expires in ~1 minute; restart to get a new one.)\n` +
          `==============================================\n`,
      );
      this.log.info('pairing code issued (see console)');
    } catch (e) {
      this.log.error({ err: e }, 'could not get a pairing code — check WA_PHONE_NUMBER / ADMIN_NUMBER format (digits, country code)');
    }
  }

  private async onClose(code: number | undefined, reason?: string) {
    if (this.status === 'stopped' || TERMINAL.includes(this.status)) return;
    this.sock = undefined;
    // only a connection that stayed up for a while resets the backoff — a flapping one keeps backing off
    if (this.openedAt && Date.now() - this.openedAt >= STABLE_MS) this.attempt = 0;
    this.openedAt = 0;

    if (code === DisconnectReason.loggedOut || code === DisconnectReason.multideviceMismatch) {
      this.status = 'logged-out';
      // creds are dead — move them aside so a restart starts a clean pairing
      const parked = `${this.cfg.authDir}-loggedout-${Date.now()}`;
      try {
        fs.renameSync(this.cfg.authDir, parked);
      } catch {
        /* already gone */
      }
      this.log.fatal({ code }, '🚪 LOGGED OUT by WhatsApp. Restart the bot to get a new pairing code.');
      await this.events.alert(
        `🤖 The WhatsApp bot was LOGGED OUT (${new Date().toISOString()}). Restart it and enter the new pairing code. ` +
          'If this keeps happening, WhatsApp may be flagging the number — pause the bot for a few days.',
      );
      this.events.onTerminal?.(this.status);
      return;
    }
    if (code === DisconnectReason.connectionReplaced) {
      this.status = 'replaced';
      this.log.error('another session replaced this one (is the bot running twice?) — not reconnecting');
      await this.events.alert('🤖 Bot stopped: another instance took over the WhatsApp session. Make sure it runs only once.');
      this.events.onTerminal?.(this.status);
      return;
    }
    if (code === DisconnectReason.forbidden) {
      // 403: the account is blocked/banned — hammering reconnects makes it worse
      this.status = 'banned';
      this.log.fatal({ code }, '⛔ WhatsApp refused the connection (403 forbidden) — the number may be banned. Not reconnecting.');
      await this.events.alert(
        '🤖 WhatsApp refused the bot (403 forbidden) — the number may be restricted or banned. The bot stopped; check the phone before restarting.',
      );
      this.events.onTerminal?.(this.status);
      return;
    }

    this.status = 'reconnecting';
    const restart = code === DisconnectReason.restartRequired;
    const delay = restart ? 500 : Math.min(60_000, 2000 * 2 ** this.attempt) + Math.floor(Math.random() * 1000);
    this.attempt++;
    this.log.warn({ code, reason, attempt: this.attempt, delayMs: delay }, 'connection closed — reconnecting');
    clearTimeout(this.reconnectTimer);
    // deliberately NOT unref'd: while reconnecting, this timer is what keeps the process alive
    this.reconnectTimer = setTimeout(() => {
      this.connect().catch((e) => {
        this.log.error({ err: e }, 'reconnect failed');
        void this.onClose(undefined, 'connect threw');
      });
    }, delay);
  }

  private async groupMeta(jid: string): Promise<GroupMetadata | undefined> {
    const hit = this.groupCache.get(jid);
    if (hit && Date.now() - hit.at < 3_600_000) return hit.meta;
    if (!this.sock) return hit?.meta;
    try {
      const meta = await this.sock.groupMetadata(jid);
      this.groupCache.set(jid, { meta, at: Date.now() });
      return meta;
    } catch (e) {
      this.log.warn({ err: e }, 'group metadata fetch failed');
      return hit?.meta;
    }
  }

  // -------------------------------------------------------------- incoming

  private isSelf(jid: string | null | undefined) {
    return !!jid && this.self.some((s) => sameUser(s, jid));
  }

  /** one raw Baileys message → (filters) → the bot. Never throws. */
  private async deliver(m: WAMessage) {
    try {
      const chat = m.key.remoteJid ?? '';
      const id = m.key.id ?? '';
      // our own send echoing back (stickers/polls have no 🤖 text to catch them)
      if (m.key.fromMe && id && this.ownIds.has(id)) return;
      if (id) {
        const k = `${chat}|${id}`;
        if (this.seen.has(k)) return;
        this.seen.set(k, true);
      }
      const msg = this.toIncoming(m);
      if (!msg || !this.handler) return;
      await this.resolveAltId(msg);
      await this.handler(msg);
    } catch (e) {
      this.log.error({ err: e }, 'incoming message handling failed');
    }
  }

  /**
   * Baileys 7 addresses people by LID in groups. When the message didn't carry the phone-number
   * alternative, look it up in the local LID↔PN mapping store (no network request) so admin
   * detection by phone number still works.
   */
  private async resolveAltId(msg: IncomingMessage) {
    if (msg.fromMe || msg.senderAltId || !msg.senderId.endsWith('@lid')) return;
    try {
      const pn = await this.sock?.signalRepository?.lidMapping?.getPNForLID(msg.senderId);
      if (pn) msg.senderAltId = jidNormalizedUser(pn);
    } catch {
      /* unknown mapping — fine, the LID still works for everything but admin-by-number */
    }
  }

  private mediaOf(content: proto.IMessage | null | undefined, wamsg: WAMessage): MediaRef | undefined {
    if (!content) return undefined;
    const dl = () => {
      const sock = this.sock;
      if (!sock) return Promise.reject(new Error('WhatsApp not connected'));
      return downloadMediaMessage(wamsg, 'buffer', {}, { logger: this.wlog, reuploadRequest: sock.updateMediaMessage }) as Promise<Buffer>;
    };
    const n = (x: unknown) => (x == null ? undefined : Number(x));
    if (content.imageMessage)
      return { kind: 'image', mimeType: content.imageMessage.mimetype ?? 'image/jpeg', size: n(content.imageMessage.fileLength), download: dl };
    if (content.stickerMessage)
      return { kind: 'sticker', mimeType: content.stickerMessage.mimetype ?? 'image/webp', size: n(content.stickerMessage.fileLength), download: dl };
    if (content.audioMessage)
      return {
        kind: 'audio',
        mimeType: content.audioMessage.mimetype ?? 'audio/ogg',
        seconds: n(content.audioMessage.seconds),
        size: n(content.audioMessage.fileLength),
        download: dl,
      };
    if (content.videoMessage)
      return {
        kind: 'video',
        mimeType: content.videoMessage.mimetype ?? 'video/mp4',
        seconds: n(content.videoMessage.seconds),
        size: n(content.videoMessage.fileLength),
        download: dl,
      };
    if (content.documentMessage) {
      const mt = content.documentMessage.mimetype ?? 'application/octet-stream';
      return { kind: mt.startsWith('image/') ? 'image' : 'document', mimeType: mt, size: n(content.documentMessage.fileLength), download: dl };
    }
    return undefined;
  }

  private toIncoming(m: WAMessage): IncomingMessage | null {
    const chatId = m.key.remoteJid;
    if (!chatId || !m.message) return null;
    const content = normalizeMessageContent(m.message);
    if (!content) return null;
    // reactions, poll votes, edits, deletes, receipts… are not messages to answer
    if (content.protocolMessage || content.reactionMessage || content.pollUpdateMessage || content.pollCreationMessage) return null;

    const type = getContentType(content);
    const isGroup = chatId.endsWith('@g.us');
    const fromMe = !!m.key.fromMe;
    const senderId = fromMe
      ? (this.self[0] ?? 'me')
      : jidNormalizedUser(isGroup ? (m.key.participant ?? '') : chatId);
    const senderAltId = isGroup ? m.key.participantAlt : m.key.remoteJidAlt;
    const ctxInfo = type ? ((content[type] as { contextInfo?: proto.IContextInfo } | undefined)?.contextInfo ?? undefined) : undefined;

    let quoted: QuotedRef | undefined;
    if (ctxInfo?.quotedMessage && ctxInfo.stanzaId) {
      const qc = normalizeMessageContent(ctxInfo.quotedMessage);
      const qSender = ctxInfo.participant ?? chatId;
      const qMsg: WAMessage = {
        key: { remoteJid: chatId, id: ctxInfo.stanzaId, participant: ctxInfo.participant, fromMe: this.isSelf(qSender) },
        message: qc,
      };
      quoted = {
        id: ctxInfo.stanzaId,
        senderId: jidNormalizedUser(qSender),
        text: textOf(qc),
        fromSelf: this.isSelf(qSender),
        media: this.mediaOf(qc, qMsg),
      };
    }

    return {
      id: m.key.id ?? '',
      chatId,
      isGroup,
      senderId,
      senderAltId: senderAltId ? jidNormalizedUser(senderAltId) : undefined,
      senderName: m.pushName ?? '',
      fromMe,
      text: textOf(content),
      // messageTimestamp can be a protobuf Long — Number(Long) is NaN, which used to slip past the stale filter
      timestamp: toNumber(m.messageTimestamp as Parameters<typeof toNumber>[0]) * 1000 || 0,
      mentions: ctxInfo?.mentionedJid ?? [],
      quoted,
      media: this.mediaOf(content, m),
      raw: { msg: m, expiration: ctxInfo?.expiration ?? undefined },
    };
  }

  // -------------------------------------------------------------- outgoing

  private requireSock(): WASocket {
    if (!this.sock || this.status !== 'open') throw new Error(`WhatsApp not connected (${this.status})`);
    return this.sock;
  }

  private sendOpts(opts?: SendOptions) {
    const raw = opts?.quoted?.raw as { msg?: WAMessage; expiration?: number } | undefined;
    return {
      quoted: raw?.msg,
      // keep disappearing-message chats disappearing
      ...(raw?.expiration ? { ephemeralExpiration: raw.expiration } : {}),
    };
  }

  private remember(res: WAMessage | undefined, fallbackId: string): SentRef {
    const id = res?.key.id ?? fallbackId;
    this.ownIds.set(id, true);
    if (res?.message) this.sentCache.set(id, res.message);
    return { id };
  }

  /**
   * Send with an id we choose and register BEFORE sending: Baileys emits our own message back
   * through messages.upsert, possibly before sendMessage() resolves and before the bot could
   * record the id. Pre-registering closes that race.
   */
  private async sendContent(chatId: string, content: Parameters<WASocket['sendMessage']>[1], opts?: SendOptions): Promise<SentRef> {
    const sock = this.requireSock();
    const messageId = generateMessageIDV2(sock.user?.id);
    this.ownIds.set(messageId, true);
    const res = await sock.sendMessage(chatId, content, { ...this.sendOpts(opts), messageId });
    return this.remember(res, messageId);
  }

  async sendText(chatId: string, text: string, opts?: SendOptions) {
    return this.sendContent(chatId, { text, mentions: opts?.mentions }, opts);
  }

  async sendPoll(chatId: string, name: string, options: string[], opts?: SendOptions) {
    return this.sendContent(chatId, { poll: { name, values: options, selectableCount: 1 } }, opts);
  }

  async sendSticker(chatId: string, webp: Buffer, opts?: SendOptions) {
    return this.sendContent(chatId, { sticker: webp }, opts);
  }

  async setTyping(chatId: string, typing: boolean) {
    // only on a live connection; a failed chat-state is never worth an error
    if (!this.sock || this.status !== 'open') return;
    await this.sock.sendPresenceUpdate(typing ? 'composing' : 'paused', chatId).catch(() => undefined);
  }

  async listGroups() {
    const sock = this.requireSock();
    // one request, cached for 10 min (also fills the metadata cache used for sending)
    if (Date.now() - this.groupsListedAt > 10 * 60_000) {
      const all = await sock.groupFetchAllParticipating();
      for (const [id, meta] of Object.entries(all)) this.groupCache.set(id, { meta, at: Date.now() });
      this.groupsListedAt = Date.now();
    }
    return [...this.groupCache.entries()]
      .map(([id, g]) => ({ id, name: g.meta.subject ?? id }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }
}
