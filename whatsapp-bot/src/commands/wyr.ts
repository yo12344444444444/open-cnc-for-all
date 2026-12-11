import { defineCommand } from './types.js';
import { parseJsonObject } from '../llm/json.js';

export default defineCommand({
  name: 'wyr',
  aliases: ['מה הייתם מעדיפים', 'מה היית מעדיף', 'wyr', 'would you rather'],
  prefix: '!',
  description: 'סקר "מה הייתם מעדיפים"',
  usage: '!מה הייתם מעדיפים [נושא]',
  usesLLM: true,
  async run(ctx) {
    const raw = await ctx.ask('wyr', ctx.args ? `נושא: ${ctx.args.slice(0, 100)}` : 'משהו מצחיק', {
      json: true,
      temperature: 1.2,
      instructions:
        'Invent ONE funny, absurd "would you rather" dilemma for Israeli friends (Hebrew unless asked in English). Both options equally tempting/awful, max 8 words each. ' +
        'Keep it clean. Return JSON only: {"question": "short intro, e.g. מה הייתם מעדיפים?", "a": string, "b": string}',
    });
    const q = parseJsonObject<{ question: unknown; a: unknown; b: unknown }>(raw);
    const str = (v: unknown, max: number) => (typeof v === 'string' || typeof v === 'number' ? String(v).trim().slice(0, max) : '');
    const a = str(q.a, 100);
    const b = str(q.b, 100);
    // WhatsApp polls need two distinct, non-empty options
    if (!a || !b || a === b) throw new Error('wyr: invalid shape');
    await ctx.sendPoll(str(q.question, 200) || 'מה הייתם מעדיפים?', [a, b]);
  },
});
