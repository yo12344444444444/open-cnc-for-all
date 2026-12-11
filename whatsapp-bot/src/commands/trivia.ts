import { defineCommand, type CommandContext } from './types.js';
import { normalize } from '../core/text.js';
import { userKey } from '../core/ids.js';
import { parseJsonObject } from '../llm/json.js';

interface Round {
  question: string;
  options: string[];
  answer: number;
  fact: string;
  guessed: Set<string>;
  timer: NodeJS.Timeout;
  ctx: CommandContext;
}

/** active round per group (in memory — a restart just cancels the round) */
const rounds = new Map<string, Round>();
/** groups whose question is still being generated (so two "!טריוויה" can't start two rounds) */
const starting = new Set<string>();
const LETTERS = ['א', 'ב', 'ג', 'ד'];
const LATIN = ['a', 'b', 'c', 'd'];

function shuffle<T>(arr: T[]): T[] {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j]!, a[i]!];
  }
  return a;
}

/** Which option does this message pick? undefined = not an answer attempt (ignored, no guess used). */
export function parseGuess(text: string, options: string[]): number | undefined {
  const t = normalize(text).replace(/[.!?)\s]+$/, '').replace(/^[(\s]+/, '');
  if (!t || t.length > 60) return undefined;
  // "לא ארגנטינה" / "not 2" is chit-chat (or a hint), not a guess
  if (/(^|\s)(לא|אין|בטוח לא|not|no)(\s|$)/.test(t) && !options.some((o) => normalize(o) === t)) return undefined;
  if (/^[1-4]$/.test(t)) return Number(t) - 1;
  if (LETTERS.includes(t)) return LETTERS.indexOf(t);
  if (LATIN.includes(t)) return LATIN.indexOf(t);
  const exact = options.findIndex((o) => normalize(o) === t);
  if (exact >= 0) return exact;
  // "ארגנטינה!!" / "זה ארגנטינה" — short message that contains exactly one option
  const hits = options.map((o, i) => [normalize(o), i] as const).filter(([o]) => o.length >= 3 && t.includes(o));
  if (hits.length === 1 && t.length <= hits[0]![0].length + 8) return hits[0]![1];
  return undefined;
}

export function activeRound(chatId: string) {
  return rounds.get(chatId);
}

function format(r: Pick<Round, 'question' | 'options'>, seconds: number) {
  const opts = r.options.map((o, i) => `${i + 1}. ${o}`).join('\n');
  return `🧠 טריוויה!\n${r.question}\n\n${opts}\n\nענו עם מספר (1-4) או התשובה. יש לכם ${seconds} שניות ⏱️`;
}

export default defineCommand({
  name: 'trivia',
  aliases: ['טריוויה', 'trivia'],
  prefix: '!',
  description: 'שאלת טריוויה — הראשון שעונה נכון מקבל נקודה',
  usage: '!טריוויה [נושא]',
  usesLLM: true,
  async run(ctx) {
    const chatId = ctx.msg.chatId;
    if (!ctx.msg.isGroup) {
      // answers are only read in groups (passive listener), so a private round could never be won
      await ctx.reply('טריוויה זה ספורט קבוצתי 🧠 תפעילו אותי בקבוצה');
      return;
    }
    if (rounds.has(chatId) || starting.has(chatId)) {
      await ctx.reply('יש כבר שאלה באוויר! תענו עליה קודם 🙄');
      return;
    }
    starting.add(chatId);
    try {
      await startRound(ctx, chatId);
    } finally {
      starting.delete(chatId);
    }
  },

  async listen({ msg, store, reply }) {
    const round = rounds.get(msg.chatId);
    if (!round) return false;
    const guess = parseGuess(msg.text, round.options);
    if (guess === undefined) return false;
    const who = userKey(msg.senderId);
    if (round.guessed.has(who)) return true; // one guess per person — no spamming 1,2,3,4
    round.guessed.add(who);
    if (guess !== round.answer) return true;

    rounds.delete(msg.chatId);
    clearTimeout(round.timer);
    const name = msg.senderName || store.personName(msg.senderId) || 'מישהו';
    const total = store.addPoint(msg.chatId, msg.senderId, name);
    await reply(`🎉 ${name} צדק/ה! ${round.answer + 1}. ${round.options[round.answer]}\n+1 נקודה (סה״כ ${total})\n${round.fact}`);
    return true;
  },
});

async function startRound(ctx: CommandContext, chatId: string) {
  // the topic is user text: it goes in the user turn, never into the system prompt
  const topic = ctx.args.trim().slice(0, 80) || 'ידע כללי';
  const raw = await ctx.ask('trivia', `נושא: ${topic}`, {
    json: true,
    temperature: 1.0,
    instructions:
      'Create ONE fun multiple-choice trivia question about the topic in the user message (Hebrew if the topic is Hebrew). ' +
      'Medium difficulty, a FACT you are sure about (no recent/changing facts). 4 short, different options (max 6 words; ' +
      'not bare numbers 1-4), exactly one correct. If the topic is inappropriate, pick a fun general-knowledge topic instead. ' +
      'Return JSON only: {"question": string, "options": [4 strings], "answerIndex": 0-3, "fact": "one funny sentence revealing the answer"}',
  });
  const q = parseJsonObject<{ question: unknown; options: unknown; answerIndex: unknown; fact: unknown }>(raw);
  const options = Array.isArray(q.options)
    ? q.options.filter((o) => typeof o === 'string' || typeof o === 'number').map((o) => String(o).trim().slice(0, 80)).slice(0, 4)
    : [];
  const ai = Number(q.answerIndex);
  const question = typeof q.question === 'string' ? q.question.trim().slice(0, 300) : '';
  if (
    !question ||
    options.length !== 4 ||
    options.some((o) => !o) ||
    !Number.isInteger(ai) ||
    ai < 0 ||
    ai > 3 ||
    new Set(options.map(normalize)).size !== 4
  ) {
    throw new Error('trivia: invalid question shape');
  }
  // LLMs love putting the answer first — shuffle
  const correct = options[ai]!;
  const shuffled = shuffle(options);
  const seconds = ctx.cfg.TRIVIA_SECONDS;

  const round: Round = {
    question,
    options: shuffled,
    answer: shuffled.indexOf(correct),
    fact: typeof q.fact === 'string' ? q.fact.slice(0, 300) : '',
    guessed: new Set(),
    ctx,
    timer: setTimeout(() => {
      if (rounds.get(chatId) !== round) return;
      rounds.delete(chatId);
      void ctx
        .reply(`⏰ נגמר הזמן! התשובה: ${round.answer + 1}. ${correct}\n${round.fact}`, { quote: false })
        .catch(() => undefined);
    }, seconds * 1000),
  };
  round.timer.unref?.();
  rounds.set(chatId, round);
  await ctx.reply(format(round, seconds), { quote: false });
}
