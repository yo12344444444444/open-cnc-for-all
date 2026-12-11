import type { Logger } from 'pino';
import type { Config } from '../config.js';
import type { Store } from '../db/store.js';
import type { ManagedLLM } from '../llm/managed.js';
import type { Part } from '../llm/LLMProvider.js';
import type { IncomingMessage, SentRef } from '../transport/Transport.js';

export interface ReplyOptions {
  mentions?: string[];
  /** quote the triggering message (default true) */
  quote?: boolean;
  /** skip the human-like typing delay (e.g. follow-up messages) */
  fast?: boolean;
  /** count toward the group's daily cap (default true) */
  countTowardCap?: boolean;
}

export interface AskOptions {
  /** extra task instructions appended to the system prompt */
  instructions?: string;
  json?: boolean;
  temperature?: number;
  /** include the group's recent conversation as context (default false) */
  withHistory?: boolean;
  media?: Part[];
}

export interface CommandContext {
  msg: IncomingMessage;
  /** text after the command name */
  args: string;
  isAdmin: boolean;
  cfg: Config;
  store: Store;
  llm: ManagedLLM;
  log: Logger;
  vibe: string;
  /** timestamp of the trigger before this one in this chat (for !סכם) */
  previousTriggerTs: number;
  commands: Command[];
  reply(text: string, opts?: ReplyOptions): Promise<SentRef | undefined>;
  sendPoll(name: string, options: string[]): Promise<SentRef | undefined>;
  sendSticker(webp: Buffer): Promise<SentRef | undefined>;
  /** call the LLM with the persona as system prompt. Throws TiredError when the budget is gone. */
  ask(task: string, userText: string, opts?: AskOptions): Promise<string>;
  /** groups the bot's account is in (admin /groups) */
  listGroups(): Promise<{ id: string; name: string }[]>;
  /** display name for a JID (from people we've seen), or a fallback */
  nameOf(jid: string): string;
}

/** Context for passive listeners (e.g. trivia answers) — every stored group message, no trigger. */
export interface ListenContext {
  msg: IncomingMessage;
  store: Store;
  log: Logger;
  reply(text: string, opts?: ReplyOptions): Promise<SentRef | undefined>;
}

/**
 * One file in src/commands/ = one command. Export it as default and it's live:
 *
 *   export default defineCommand({ name: 'ping', aliases: ['פינג', 'ping'], prefix: '!',
 *     description: 'בודק שאני ער', run: (ctx) => ctx.reply('פונג 🏓') });
 */
export interface Command {
  /** internal id */
  name: string;
  /** what users type after the prefix (Hebrew + English). Empty for the default chat handler. */
  aliases: string[];
  /** "!" for everyone, "/" for admin commands */
  prefix: '!' | '/';
  description: string;
  /** shown in !עזרה, e.g. "!צלה @מישהו" */
  usage?: string;
  adminOnly?: boolean;
  /** needs the LLM → checked against the free-tier budget first */
  usesLLM?: boolean;
  /** expensive (media / long context) → per-group cooldown */
  heavy?: boolean;
  /** where it works. default: 'group' (admin can also use any command in the private admin chat) */
  where?: 'group' | 'private' | 'both';
  hidden?: boolean;
  run(ctx: CommandContext): Promise<void>;
  /**
   * Optional passive listener: sees every non-trigger message in allowed groups.
   * Return true if it consumed the message. Used by trivia for answers.
   */
  listen?(ctx: ListenContext): Promise<boolean>;
}

export const defineCommand = (c: Command): Command => c;
