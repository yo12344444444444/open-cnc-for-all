import { defineCommand } from './types.js';
import { normalize } from '../core/text.js';
import { sameUser } from '../core/ids.js';

export default defineCommand({
  name: 'roast',
  aliases: ['צלה', 'roast'],
  prefix: '!',
  description: 'צלייה חברית למישהו (בלי מראה, משקל, דת, מוצא וכו׳)',
  usage: '!צלה @מישהו',
  usesLLM: true,
  async run(ctx) {
    const { msg, store } = ctx;
    // target: @-mention > the person you replied to > a typed name
    const repliedToBot = !!msg.quoted && store.isBotMessage(msg.quoted.id);
    const jid = msg.mentions[0] ?? (msg.quoted && !repliedToBot ? msg.quoted.senderId : undefined);
    const typed = ctx.args.replace(/@\S+/g, '').trim();

    if (!jid && !typed) {
      await ctx.reply(repliedToBot ? 'לצלות את עצמי? אני מושלם, אין על מה 😎' : 'את מי לצלות? תתייגו מישהו: !צלה @מישהו 🔥');
      return;
    }

    const name = jid ? ctx.nameOf(jid) : typed;
    const optedOutByName = store.optedOutNames().some((n) => normalize(n) === normalize(name));
    if ((jid && store.isOptedOut(jid)) || optedOutByName) {
      await ctx.reply(`${name} ביקש/ה לא לצלות אותו/ה, ואני בוט של כבוד 😇 תבחרו קורבן אחר`);
      return;
    }

    // a bit of material: their recent messages in this group
    const material = jid
      ? store
          .messagesSince(msg.chatId, 0, 200)
          .filter((m) => sameUser(m.sender_id, jid))
          .slice(-8)
          .map((m) => `- ${m.text}`)
          .join('\n')
      : '';

    const roast = await ctx.ask('roast', `תצלה את ${name}`, {
      instructions:
        `Write ONE short playful roast (1–2 sentences) of "${name}". Punch at habits, choices, things they said — ` +
        'never looks, body, weight, religion, ethnicity, disability, sexuality or family. Friendly burn, end with a wink.' +
        (material ? `\nThings ${name} said recently (use if funny):\n${material}` : ''),
      temperature: 1.1,
    });
    const handle = jid ? `@${jid.split('@')[0]!.split(':')[0]} ` : '';
    await ctx.reply(`${handle}${roast}`, { mentions: jid ? [jid] : undefined });
  },
});
