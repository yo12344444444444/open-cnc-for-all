import { defineCommand } from './types.js';

export default defineCommand({
  name: 'wyr',
  aliases: ['מה הייתם מעדיפים', 'מה היית מעדיף', 'wyr', 'would you rather'],
  prefix: '!',
  description: 'סקר "מה הייתם מעדיפים"',
  usage: '!מה הייתם מעדיפים [נושא]',
  usesLLM: true,
  async run(ctx) {
    const raw = await ctx.ask('wyr', ctx.args ? `נושא: ${ctx.args}` : 'משהו מצחיק', {
      json: true,
      temperature: 1.2,
      instructions:
        'Invent ONE funny, absurd "would you rather" dilemma for Israeli friends (Hebrew unless asked in English). Both options equally tempting/awful, max 8 words each. ' +
        'Keep it clean. Return JSON only: {"question": "short intro, e.g. מה הייתם מעדיפים?", "a": string, "b": string}',
    });
    const q = JSON.parse(raw.replace(/^```(?:json)?|```$/g, '').trim()) as { question?: string; a?: string; b?: string };
    const a = String(q.a ?? '').slice(0, 100);
    const b = String(q.b ?? '').slice(0, 100);
    if (!a || !b || a === b) throw new Error('wyr: invalid shape');
    await ctx.sendPoll(String(q.question || 'מה הייתם מעדיפים?').slice(0, 200), [a, b]);
  },
});
