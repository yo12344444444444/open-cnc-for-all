import { defineCommand } from './types.js';
import { TiredError } from '../llm/LLMProvider.js';
import { pick } from '../util/time.js';

/** "פיצה או סושי או שווארמה" -> ["פיצה","סושי","שווארמה"] */
export function parseOptions(args: string): string[] {
  return args
    .split(/\s+או\s+|\s+or\s+|\n|\s*\|\s*|\s*\/\s*|\s+vs\.?\s+/i)
    .map((s) => s.replace(/[?؟]+$/, '').trim().slice(0, 60))
    .filter(Boolean)
    .filter((s, i, all) => all.indexOf(s) === i) // "פיצה או פיצה" is not a choice
    .slice(0, 6);
}

export default defineCommand({
  name: 'decide',
  aliases: ['החלט', 'תחליט', 'decide'],
  prefix: '!',
  description: 'מחליט בשבילכם, בדרמטיות',
  usage: '!החלט <אופציה> או <אופציה>',
  // works even when the LLM budget is gone (falls back to canned drama)
  usesLLM: false,
  async run(ctx) {
    const options = parseOptions(ctx.args);
    if (options.length < 2) {
      await ctx.reply('תנו לי לפחות שתי אפשרויות: !החלט פיצה או סושי 🍕🍣');
      return;
    }
    // the dice are local — the LLM only adds the drama (so it can't cheat or refuse)
    const winner = pick(options);
    const losers = options.filter((o) => o !== winner);
    let drama: string;
    try {
      // the options are user text: they go in the user turn, never into the system prompt
      drama = await ctx.ask(
        'decide',
        `האפשרויות: ${options.map((o) => `"${o}"`).join(' / ')}\nההחלטה הסופית (הוגרלה, לא ניתנת לשינוי): "${winner}"\nהמפסידים: ${losers.map((l) => `"${l}"`).join(', ')}`,
        {
          temperature: 1.2,
          instructions:
            'Announce, extremely dramatically and over-the-top (like a reality-show finale), the final decision given in the user message ' +
            'and that the other options lost. Never change the verdict. 2–3 sentences, end with the verdict.',
        },
      );
    } catch (e) {
      if (!(e instanceof TiredError)) throw e;
      drama = 'אחרי לילה ללא שינה ודיון סוער בקבינט... 🥁';
    }
    await ctx.reply(`${drama}\n\n⚖️ ההחלטה: *${winner}*`);
  },
});
