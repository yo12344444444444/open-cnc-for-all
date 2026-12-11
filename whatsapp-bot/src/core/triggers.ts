import { cleanText, normalize, normalizeWithMap } from './text.js';

/** Words that wake the bot for free-form chat. */
export const WAKE_WORDS = ['בוט', 'bot'];

export interface Matchable {
  /** names without the "!" / "/" prefix, e.g. ["צלה", "roast"]. Multi-word allowed. */
  aliases: string[];
  /** "!" for everyone, "/" for admin commands */
  prefix: '!' | '/';
}

export type Trigger<C extends Matchable = Matchable> =
  | { kind: 'command'; command: C; args: string }
  | { kind: 'chat'; prompt: string; via: 'keyword' | 'mention' | 'reply' };

export interface TriggerInput {
  text: string;
  /** JIDs mentioned with WhatsApp's @-picker */
  mentions: string[];
  /** the message quote-replies to a message the bot sent */
  repliesToBot: boolean;
}

export interface TriggerOptions<C extends Matchable> {
  botNames: string[];
  commands: C[];
  /**
   * JIDs that count as "mentioning the bot". Leave EMPTY in personal-number mode:
   * there an @-mention of the number means friends are tagging *you*, not the bot.
   */
  botJids: string[];
}

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
/**
 * After a name/command the next char must not continue the word — "!בוטים" is not "!בוט",
 * "!botox" is not "!bot" — but anything else (end, space, punctuation, emoji) is fine.
 */
const BOUNDARY = `(?![\\p{L}\\p{N}\\p{M}_'"])`;

/** Match a command at the start of `text`. Longest alias wins ("!מה הייתם מעדיפים" before "!מה"). */
export function matchCommand<C extends Matchable>(text: string, commands: C[]): { command: C; args: string } | null {
  const t = cleanText(text);
  const { n, map } = normalizeWithMap(t);
  const prefix = n[0];
  if (prefix !== '!' && prefix !== '/') return null;
  const nbody = n.slice(1);
  let best: { command: C; len: number } | null = null;
  for (const c of commands) {
    if (c.prefix !== prefix) continue;
    for (const alias of c.aliases) {
      const a = normalize(alias);
      if (!a) continue;
      if (new RegExp(`^${escapeRe(a)}${BOUNDARY}`, 'u').test(nbody) && (!best || a.length > best.len)) {
        best = { command: c, len: a.length };
      }
    }
  }
  if (!best) return null;
  // cut the ORIGINAL text right after the alias (newlines and niqqud in the args are kept)
  const args = t.slice(map[1 + best.len]);
  return { command: best.command, args: args.replace(/^[,:\s]+/, '').trim() };
}

/** "!בוט ..." / "!bot ..." */
function matchWakeWord(text: string): string | null {
  const t = cleanText(text);
  const { n, map } = normalizeWithMap(t);
  for (const w of WAKE_WORDS) {
    if (new RegExp(`^!${escapeRe(w)}${BOUNDARY}`, 'u').test(n)) {
      return t.slice(map[1 + w.length]).replace(/^[\s,:]+/, '').trim();
    }
  }
  return null;
}

/** "@ג'רבי ..." anywhere in the text (typed, not picked from the @ menu) */
function matchNameMention(text: string, names: string[]): string | null {
  const t = cleanText(text);
  const { n, map } = normalizeWithMap(t);
  for (const name of names) {
    const nn = normalize(name);
    if (!nn) continue;
    const re = new RegExp(`(^|\\s)@${escapeRe(nn)}${BOUNDARY}`, 'u');
    const m = re.exec(n);
    if (m) {
      // map the match back to the original text — normalize() may have changed lengths (niqqud, spaces)
      const startN = m.index + m[1]!.length;
      const from = map[startN]!;
      const to = map[startN + 1 + nn.length]!;
      const removed = (t.slice(0, from) + ' ' + t.slice(to)).replace(/\s+/g, ' ').trim();
      return removed.replace(/^[,:\s]+/, '');
    }
  }
  return null;
}

/**
 * Decide if a message wakes the bot. Returns null for everything else — including
 * all of the owner's normal messages. Only explicit triggers count.
 */
export function detectTrigger<C extends Matchable>(input: TriggerInput, opts: TriggerOptions<C>): Trigger<C> | null {
  const text = cleanText(input.text);

  const wake = matchWakeWord(text);
  if (wake !== null) {
    // "!בוט צלה את דנה" is still just chat; "!בוט" + a real command name isn't a thing
    return { kind: 'chat', prompt: wake, via: 'keyword' };
  }

  const cmd = matchCommand(text, opts.commands);
  if (cmd) return { kind: 'command', command: cmd.command, args: cmd.args };

  const named = matchNameMention(text, opts.botNames);
  if (named !== null) return { kind: 'chat', prompt: named, via: 'mention' };

  if (opts.botJids.length && input.mentions.some((m) => opts.botJids.some((b) => sameKey(b, m)))) {
    return { kind: 'chat', prompt: text.replace(/@\d+/g, '').trim(), via: 'mention' };
  }

  if (input.repliesToBot) return { kind: 'chat', prompt: text, via: 'reply' };

  return null;
}

function sameKey(a: string, b: string) {
  const k = (j: string) => j.split('@')[0]!.split(':')[0] + '@' + (j.split('@')[1] ?? '');
  return k(a) === k(b);
}
