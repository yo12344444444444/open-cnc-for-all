import type { Logger } from 'pino';
import type { Config } from './config.js';
import type { Store } from './db/store.js';
import type { ManagedLLM } from './llm/managed.js';
import { TiredError, type Part, type Turn } from './llm/LLMProvider.js';
import type { Command, CommandContext, ListenContext, ReplyOptions } from './commands/types.js';
import type { IncomingMessage, SentRef, Transport } from './transport/Transport.js';
import { ignoreReason, startsWithBotPrefix } from './core/antiLoop.js';
import { detectTrigger, type Trigger } from './core/triggers.js';
import { ChatQueue, Limits } from './core/limits.js';
import { buildSystemPrompt } from './core/persona.js';
import { COOLDOWN, oops, slowDown, tired } from './core/messages.js';
import { clamp, withPrefix } from './core/text.js';
import { phoneOf, sameUser, userKey } from './core/ids.js';
import { randInt, sleep as realSleep } from './util/time.js';

export interface BotDeps {
  cfg: Config;
  store: Store;
  llm: ManagedLLM;
  transport: Transport;
  log: Logger;
  commands: Command[];
  now?: () => number;
  sleep?: (ms: number) => Promise<void>;
}

/** How long after a trigger the bot may still post in that chat (trivia timeouts etc.). */
const ACTIVE_CHAT_MS = 15 * 60_000;
const MEMORY_EVERY = 30;

export class Bot {
  readonly cfg: Config;
  readonly store: Store;
  readonly llm: ManagedLLM;
  readonly transport: Transport;
  readonly log: Logger;
  readonly commands: Command[];
  readonly limits: Limits;
  private queue: ChatQueue;
  private now: () => number;
  private sleep: (ms: number) => Promise<void>;
  /** chats that recently woke the bot — the ONLY chats it may post to */
  private activeChats = new Map<string, number>();
  private summarizing = new Set<string>();
  /** messages being handled right now (so shutdown can wait for them) */
  private inflight = new Set<Promise<void>>();
  private stopped = false;

  constructor(d: BotDeps) {
    this.cfg = d.cfg;
    this.store = d.store;
    this.llm = d.llm;
    this.transport = d.transport;
    this.log = d.log;
    this.commands = d.commands;
    this.now = d.now ?? Date.now;
    this.sleep = d.sleep ?? realSleep;
    this.limits = new Limits(
      { userPerMin: d.cfg.USER_TRIGGERS_PER_MIN, groupDailyCap: d.cfg.GROUP_DAILY_CAP, heavyCooldownSec: d.cfg.HEAVY_COOLDOWN_SEC },
      d.store,
      this.now,
    );
    this.queue = new ChatQueue(d.cfg.GROUP_MIN_GAP_MS, this.sleep, this.now);
  }

  // ------------------------------------------------------------------ identity

  botNames(): string[] {
    return [this.cfg.BOT_NAME, ...this.cfg.BOT_ALIASES];
  }

  isAdmin(msg: IncomingMessage): boolean {
    if (this.cfg.personalMode && msg.fromMe) return true;
    if (!this.cfg.ADMIN_NUMBER) return false;
    return [msg.senderId, msg.senderAltId].some((id) => phoneOf(id) === this.cfg.ADMIN_NUMBER);
  }

  /** the admin's private chat with the bot ("Message yourself" in personal mode) */
  private isAdminPrivateChat(msg: IncomingMessage): boolean {
    if (msg.isGroup || !this.isAdmin(msg)) return false;
    if (this.cfg.personalMode) return this.transport.selfIds().some((id) => sameUser(id, msg.chatId));
    return true;
  }

  private isAllowedGroup(chatId: string) {
    return this.cfg.ALLOWED_GROUPS.includes(chatId);
  }

  private repliesToBot(msg: IncomingMessage): boolean {
    const q = msg.quoted;
    if (!q) return false;
    if (this.store.isBotMessage(q.id)) return true;
    // fallback for messages sent before the DB existed: from our account AND marked as bot
    return q.fromSelf && startsWithBotPrefix(q.text);
  }

  // ------------------------------------------------------------------ pipeline

  async handle(msg: IncomingMessage): Promise<void> {
    if (this.stopped) return;
    const p = this.process(msg).catch((e) => {
      this.log.error({ err: e, chat: msg.chatId }, 'handler crashed');
    });
    this.inflight.add(p);
    try {
      await p;
    } finally {
      this.inflight.delete(p);
    }
  }

  /**
   * Stop taking new messages and stop posting, then wait (at most `timeoutMs`) for the
   * messages already being handled, so the DB isn't closed under their feet.
   */
  async stop(timeoutMs = 5000): Promise<void> {
    this.stopped = true;
    if (!this.inflight.size) return;
    let timer: NodeJS.Timeout | undefined;
    const timeout = new Promise<void>((r) => {
      timer = setTimeout(r, timeoutMs);
      timer.unref?.();
    });
    await Promise.race([Promise.allSettled([...this.inflight]), timeout]);
    clearTimeout(timer);
  }

  private async process(msg: IncomingMessage): Promise<void> {
    // 1. anti-loop & junk filter
    const why = ignoreReason(msg, (id) => this.store.isBotMessage(id), this.now());
    if (why) {
      this.log.trace({ why, id: msg.id }, 'ignored');
      return;
    }

    // 2. where are we? allowed group, the admin's private chat, or nowhere
    const inGroup = msg.isGroup && this.isAllowedGroup(msg.chatId);
    const inAdminChat = !msg.isGroup && this.isAdminPrivateChat(msg);
    if (!inGroup && !inAdminChat) return;

    const admin = this.isAdmin(msg);
    if (msg.senderName) this.store.rememberPerson(msg.senderId, msg.senderName);

    // 3. privacy: store text from allowed groups only (capped + expiring in Store)
    if (inGroup && msg.text) {
      this.store.saveMessage({
        id: msg.id,
        chat_id: msg.chatId,
        sender_id: msg.senderId,
        sender_name: msg.senderName || this.nameOf(msg.senderId),
        text: msg.text,
        ts: msg.timestamp || this.now(),
      });
    }

    // 4. trigger?
    const trigger = detectTrigger(
      { text: msg.text, mentions: msg.mentions, repliesToBot: this.repliesToBot(msg) },
      {
        botNames: this.botNames(),
        commands: this.commands,
        // personal mode: @-tagging the number tags YOU, so it must not wake the bot
        botJids: this.cfg.personalMode ? [] : this.transport.selfIds(),
      },
    );

    if (!trigger) {
      if (inGroup) await this.runListeners(msg);
      return;
    }

    const command = this.resolve(trigger);
    if (!command) return;
    if (command.adminOnly && !admin) return; // silently: don't advertise admin commands
    const where = command.where ?? 'group';
    if (inGroup && where === 'private') return;

    const args = trigger.kind === 'command' ? trigger.args : trigger.prompt;
    this.log.info({ chat: msg.chatId, cmd: command.name, admin }, 'trigger');
    this.markActive(msg.chatId);

    const ctx = this.makeContext(msg, command, args, admin);

    // 5. limits (admin commands are exempt so you can always /forget or /vibe)
    if (!command.adminOnly) {
      const v = this.limits.check(msg.chatId, userKey(msg.senderId), command.heavy ? command.name : undefined);
      if (!v.ok) {
        this.log.info({ chat: msg.chatId, reason: v.reason }, 'limited');
        if (v.warn) {
          const text = v.reason === 'group-cap' ? tired() : v.reason === 'cooldown' ? COOLDOWN(v.waitSec) : slowDown();
          await ctx.reply(text, { countTowardCap: false });
        }
        return;
      }
      if (command.usesLLM && !this.llm.hasBudget()) {
        await ctx.reply(tired());
        return;
      }
    }

    if (inGroup) {
      this.store.markTriggered(msg.chatId, msg.id);
      this.store.setLastTrigger(msg.chatId, msg.timestamp || this.now());
    }

    // 6. run it
    try {
      await command.run(ctx);
    } catch (e) {
      if (e instanceof TiredError) {
        await ctx.reply(tired());
      } else {
        this.log.error({ err: e, cmd: command.name }, 'command failed');
        await ctx.reply(oops());
      }
    }

    if (inGroup && command.name === 'chat' && !this.stopped) {
      void this.maybeUpdateMemory(msg.chatId).catch((e) => this.log.warn({ err: e }, 'memory update failed'));
    }
  }

  private resolve(t: Trigger<Command>): Command | undefined {
    if (t.kind === 'command') return t.command;
    return this.commands.find((c) => c.name === 'chat');
  }

  private async runListeners(msg: IncomingMessage) {
    const lctx: ListenContext = {
      msg,
      store: this.store,
      log: this.log,
      reply: (text, opts) => this.send(msg, withPrefix(text), opts),
    };
    for (const c of this.commands) {
      if (!c.listen) continue;
      try {
        if (await c.listen(lctx)) return;
      } catch (e) {
        this.log.error({ err: e, cmd: c.name }, 'listener failed');
      }
    }
  }

  // ------------------------------------------------------------------ sending

  private markActive(chatId: string) {
    const t = this.now();
    // prune expired entries so the map stays small
    for (const [k, at] of this.activeChats) if (t - at >= ACTIVE_CHAT_MS) this.activeChats.delete(k);
    this.activeChats.set(chatId, t);
  }

  /** posting is only allowed into a chat that woke the bot recently — no unsolicited messages, ever */
  private mayPost(chatId: string): boolean {
    if (this.stopped) return false;
    const t = this.activeChats.get(chatId);
    return t !== undefined && this.now() - t < ACTIVE_CHAT_MS;
  }

  private async send(
    msg: IncomingMessage,
    text: string | null,
    opts: ReplyOptions = {},
    kind: { poll?: { name: string; options: string[] }; sticker?: Buffer } = {},
  ): Promise<SentRef | undefined> {
    const chatId = msg.chatId;
    if (!this.mayPost(chatId)) {
      this.log.warn({ chat: chatId }, 'blocked send to a chat that did not trigger the bot');
      return undefined;
    }
    return this.queue.run(chatId, async () => {
      if (this.stopped) return undefined;
      // human-like: typing… then send (1–4 s by default)
      if (!opts.fast) {
        await this.transport.setTyping(chatId, true).catch(() => undefined);
        await this.sleep(randInt(this.cfg.REPLY_DELAY_MIN_MS, this.cfg.REPLY_DELAY_MAX_MS));
        await this.transport.setTyping(chatId, false).catch(() => undefined);
      }
      if (this.stopped) return undefined;
      const sendOpts = { quoted: opts.quote === false ? undefined : msg, mentions: opts.mentions };
      let sent: SentRef;
      if (kind.poll) sent = await this.transport.sendPoll(chatId, withPrefix(kind.poll.name), kind.poll.options, sendOpts);
      else if (kind.sticker) sent = await this.transport.sendSticker(chatId, kind.sticker, sendOpts);
      else sent = await this.transport.sendText(chatId, withPrefix(clamp(text ?? '')), sendOpts);

      this.store.rememberBotMessage(sent.id, chatId, this.now());
      if (msg.isGroup && text) {
        this.store.saveMessage({
          id: sent.id,
          chat_id: chatId,
          sender_id: 'bot',
          sender_name: this.cfg.BOT_NAME,
          text: withPrefix(clamp(text)),
          ts: this.now(),
          fromBot: true,
        });
      }
      if (opts.countTowardCap !== false) this.limits.countReply(chatId);
      return sent;
    });
  }

  // ------------------------------------------------------------------ context

  nameOf(jid: string): string {
    return this.store.personName(jid) ?? `@${jid.split('@')[0]!.split(':')[0]}`;
  }

  private makeContext(msg: IncomingMessage, command: Command, args: string, admin: boolean): CommandContext {
    const group = msg.isGroup ? this.store.group(msg.chatId) : undefined;
    const vibe = group?.vibe ?? this.store.getKv('default_vibe') ?? this.cfg.DEFAULT_VIBE;
    const ctx: CommandContext = {
      msg,
      args,
      isAdmin: admin,
      cfg: this.cfg,
      store: this.store,
      llm: this.llm,
      log: this.log.child({ cmd: command.name }),
      vibe,
      previousTriggerTs: group?.last_trigger_ts ?? 0,
      commands: this.commands,
      reply: (text, opts) => this.send(msg, text, opts),
      sendPoll: (name, options) => this.send(msg, null, {}, { poll: { name, options } }),
      sendSticker: (webp) => this.send(msg, null, {}, { sticker: webp }),
      nameOf: (jid) => this.nameOf(jid),
      listGroups: () => this.transport.listGroups(),
      ask: async (task, userText, o = {}) => {
        const system = buildSystemPrompt({
          botName: this.cfg.BOT_NAME,
          vibe,
          slangLevel: this.cfg.SLANG_LEVEL,
          memorySummary: group?.summary,
          optedOut: this.store.optedOutNames(),
          task: o.instructions,
        });
        const turns: Turn[] = [];
        if (o.withHistory && msg.isGroup) {
          const history = this.store.recentConversation(msg.chatId, 30).filter((m) => m.id !== msg.id);
          if (history.length) {
            const transcript = history.map((m) => `${m.from_bot ? this.cfg.BOT_NAME : m.sender_name}: ${m.text}`).join('\n');
            turns.push({ role: 'user', parts: [{ text: `(recent group chat for context)\n${transcript}` }] });
            turns.push({ role: 'model', parts: [{ text: 'קיבלתי 👍' }] });
          }
        }
        const parts: Part[] = [{ text: `${msg.senderName || 'someone'}: ${userText}` }, ...(o.media ?? [])];
        turns.push({ role: 'user', parts });
        const res = await this.llm.generate({ task, system, turns, json: o.json, temperature: o.temperature });
        return res.text.replace(/^🤖\s*/, '').trim();
      },
    };
    return ctx;
  }

  // ------------------------------------------------------------------ rolling memory

  /**
   * Every ~30 triggered messages, fold the conversation into a short "group memory"
   * so running jokes survive. Skipped when the daily budget is getting low.
   */
  private async maybeUpdateMemory(chatId: string) {
    const g = this.store.group(chatId);
    if (this.summarizing.has(chatId)) return;
    if (this.store.countConversation(chatId, g.summary_ts) < MEMORY_EVERY) return;
    if (this.llm.remainingToday() < 10) return;
    this.summarizing.add(chatId);
    try {
      const convo = this.store.recentConversation(chatId, 40);
      const transcript = convo.map((m) => `${m.from_bot ? this.cfg.BOT_NAME : m.sender_name}: ${m.text}`).join('\n');
      const res = await this.llm.generate({
        task: 'memory',
        system:
          'You maintain a tiny memory file for a WhatsApp group bot. Output max 8 short bullet lines in Hebrew: running jokes, nicknames, ongoing stories, who likes what. No private/sensitive info (health, addresses, phone numbers). Merge with the old memory, drop stale stuff.',
        turns: [{ role: 'user', parts: [{ text: `OLD MEMORY:\n${g.summary || '(empty)'}\n\nNEW CHAT:\n${transcript}` }] }],
        temperature: 0.4,
      });
      this.store.setSummary(chatId, res.text.slice(0, 1500), this.now());
      this.log.info({ chat: chatId }, 'group memory updated');
    } catch (e) {
      this.log.warn({ err: e }, 'memory update skipped');
    } finally {
      this.summarizing.delete(chatId);
    }
  }
}
